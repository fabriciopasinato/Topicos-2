"""Revocacion de sesiones con un login o un refresh en curso.

Un login o un refresh que corre en paralelo con un restablecimiento o un cambio
de contrasenia no puede dejar una sesion viva despues de la revocacion.
"""

import threading
import time

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import revocacion, seguridad, servicio, tokens_cuenta
from app.config import get_settings
from tests.conftest import DATOS_REGISTRO, token_del_email

NUEVA = "frase-nueva-segura-9"
ESPERA = 10


def _cliente_activo(engine) -> int:
    datos = dict(DATOS_REGISTRO)
    email, password = datos.pop("email"), datos.pop("password")
    with Session(engine) as s:
        usuario = servicio.registrar_cliente(s, get_settings(), servicio.Efectos(), email, password, **datos)
        s.execute(text("UPDATE users SET estado = 'activa'"))
        s.commit()
        return usuario.id


def _token_de_restablecimiento(engine) -> str:
    efectos = servicio.Efectos()
    with Session(engine) as s:
        servicio.solicitar_restablecimiento(s, get_settings(), efectos, DATOS_REGISTRO["email"])
    return token_del_email(efectos.emails[0])


def _refresh_tokens_vigentes(engine) -> int:
    with engine.connect() as c:
        return c.scalar(text("SELECT count(*) FROM refresh_tokens WHERE used_at IS NULL"))


def _esperar_bloqueo(engine, terminado: threading.Event) -> bool:
    """Espera a que alguna transaccion quede esperando un lock de fila (True), o a
    que `terminado` se marque (False). Asi el test no depende de tiempos fijos."""
    limite = time.monotonic() + ESPERA
    with engine.connect() as c:
        while time.monotonic() < limite and not terminado.is_set():
            esperando = c.scalar(text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND wait_event_type = 'Lock'"
            ))
            if esperando:
                return True
            time.sleep(0.01)
    return False


def _en_hilo(nombre: str, funcion) -> tuple[threading.Thread, dict]:
    resultado = {}

    def correr():
        try:
            resultado["ok"] = funcion()
        except Exception as error:  # noqa: BLE001
            resultado["error"] = error

    hilo = threading.Thread(target=correr, name=nombre)
    hilo.start()
    return hilo, resultado


def _pausar_tras_verificar(monkeypatch, verificado: threading.Event, seguir: threading.Event,
                           hilo: str = "login") -> None:
    original = seguridad.verificar_password

    def verificar(password_hash, password):
        correcta = original(password_hash, password)
        if threading.current_thread().name == hilo:
            verificado.set()
            assert seguir.wait(ESPERA)
        return correcta

    monkeypatch.setattr(seguridad, "verificar_password", verificar)


@pytest.mark.concurrencia
def test_login_en_curso_no_sobrevive_al_restablecimiento(db_concurrente, monkeypatch):
    settings = get_settings()
    _cliente_activo(db_concurrente)
    token = _token_de_restablecimiento(db_concurrente)
    verificado, seguir = threading.Event(), threading.Event()
    _pausar_tras_verificar(monkeypatch, verificado, seguir)

    def loguear():
        with Session(db_concurrente) as s:
            return servicio.login(s, settings, servicio.Efectos(), DATOS_REGISTRO["email"], DATOS_REGISTRO["password"])

    hilo, resultado = _en_hilo("login", loguear)
    assert verificado.wait(ESPERA)  # el login ya valido la contrasenia vieja
    with Session(db_concurrente) as s:
        servicio.restablecer_contrasenia(s, servicio.Efectos(), token, NUEVA)
    seguir.set()
    hilo.join(ESPERA)

    assert isinstance(resultado.get("error"), servicio.CredencialesInvalidas), resultado
    assert _refresh_tokens_vigentes(db_concurrente) == 0


@pytest.mark.concurrencia
def test_login_en_curso_no_sobrevive_al_bloqueo_por_admin(db_concurrente, monkeypatch):
    """El restablecimiento por admin bloquea la cuenta sin tocar la contrasenia:
    lo que frena al login es el estado."""
    settings = get_settings()
    user_id = _cliente_activo(db_concurrente)
    verificado, seguir = threading.Event(), threading.Event()
    _pausar_tras_verificar(monkeypatch, verificado, seguir)

    def loguear():
        with Session(db_concurrente) as s:
            return servicio.login(s, settings, servicio.Efectos(), DATOS_REGISTRO["email"], DATOS_REGISTRO["password"])

    hilo, resultado = _en_hilo("login", loguear)
    assert verificado.wait(ESPERA)
    with Session(db_concurrente) as s:
        servicio.admin_restablecer(s, settings, servicio.Efectos(), user_id)
    seguir.set()
    hilo.join(ESPERA)

    assert isinstance(resultado.get("error"), servicio.CredencialesInvalidas), resultado
    assert _refresh_tokens_vigentes(db_concurrente) == 0


def _cambiar(engine, settings, user_id: int):
    with Session(engine) as s:
        return servicio.cambiar_contrasenia(s, settings, servicio.Efectos(), user_id, DATOS_REGISTRO["password"],
                                            "frase-del-cambio-7")


@pytest.mark.concurrencia
def test_cambio_en_curso_no_pisa_el_restablecimiento(db_concurrente, monkeypatch):
    settings = get_settings()
    user_id = _cliente_activo(db_concurrente)
    token = _token_de_restablecimiento(db_concurrente)
    verificado, seguir = threading.Event(), threading.Event()
    _pausar_tras_verificar(monkeypatch, verificado, seguir, hilo="cambio")

    hilo, resultado = _en_hilo("cambio", lambda: _cambiar(db_concurrente, settings, user_id))
    assert verificado.wait(ESPERA)  # el cambio ya valido la contrasenia actual
    with Session(db_concurrente) as s:
        servicio.restablecer_contrasenia(s, servicio.Efectos(), token, NUEVA)
    seguir.set()
    hilo.join(ESPERA)

    assert isinstance(resultado.get("error"), servicio.CredencialesInvalidas), resultado
    with db_concurrente.connect() as c:
        password_hash = c.scalar(text("SELECT password_hash FROM users"))
    assert seguridad.verificar_password(password_hash, NUEVA)
    assert _refresh_tokens_vigentes(db_concurrente) == 0


@pytest.mark.concurrencia
def test_cambio_en_curso_no_sobrevive_al_bloqueo_por_admin(db_concurrente, monkeypatch):
    settings = get_settings()
    user_id = _cliente_activo(db_concurrente)
    verificado, seguir = threading.Event(), threading.Event()
    _pausar_tras_verificar(monkeypatch, verificado, seguir, hilo="cambio")

    hilo, resultado = _en_hilo("cambio", lambda: _cambiar(db_concurrente, settings, user_id))
    assert verificado.wait(ESPERA)
    with Session(db_concurrente) as s:
        servicio.admin_restablecer(s, settings, servicio.Efectos(), user_id)
    seguir.set()
    hilo.join(ESPERA)

    assert isinstance(resultado.get("error"), servicio.CredencialesInvalidas), resultado
    assert _refresh_tokens_vigentes(db_concurrente) == 0
    with db_concurrente.connect() as c:
        assert c.scalar(text("SELECT estado FROM users")) == "bloqueada"


@pytest.mark.concurrencia
def test_login_en_curso_no_sobrevive_al_cambio_de_contrasenia(db_concurrente, monkeypatch):
    """El login retoma justo despues de que el cambio revoco los refresh tokens
    y antes de su commit: el cambio ya tiene que haber tomado la fila del usuario."""
    settings = get_settings()
    user_id = _cliente_activo(db_concurrente)
    verificado, seguir, login_terminado = threading.Event(), threading.Event(), threading.Event()
    _pausar_tras_verificar(monkeypatch, verificado, seguir)

    revocar_original = revocacion.revocar_refresh_tokens

    def revocar(session, uid):
        revocar_original(session, uid)
        seguir.set()
        _esperar_bloqueo(db_concurrente, login_terminado)

    monkeypatch.setattr(revocacion, "revocar_refresh_tokens", revocar)

    def loguear():
        try:
            with Session(db_concurrente) as s:
                return servicio.login(
                    s, settings, servicio.Efectos(), DATOS_REGISTRO["email"], DATOS_REGISTRO["password"]
                )
        finally:
            login_terminado.set()

    hilo, resultado = _en_hilo("login", loguear)
    assert verificado.wait(ESPERA)
    with Session(db_concurrente) as s:
        tokens_del_cambio = servicio.cambiar_contrasenia(
            s, settings, servicio.Efectos(), user_id, DATOS_REGISTRO["password"], NUEVA
        )
    hilo.join(ESPERA)

    assert isinstance(resultado.get("error"), servicio.CredencialesInvalidas), resultado
    with db_concurrente.connect() as c:
        vigentes = c.scalars(text("SELECT token_hash FROM refresh_tokens WHERE used_at IS NULL")).all()
    assert vigentes == [seguridad.hash_refresh_token(tokens_del_cambio.refresh_token)]


@pytest.mark.concurrencia
def test_refresh_en_curso_no_sobrevive_al_restablecimiento(db_concurrente, monkeypatch):
    """El refresh se pausa al emitir el par nuevo y el restablecimiento corre
    mientras tanto: el refresh token que emite no puede quedar vigente."""
    settings = get_settings()
    _cliente_activo(db_concurrente)
    with Session(db_concurrente) as s:
        refresh = servicio.login(
            s, settings, servicio.Efectos(), DATOS_REGISTRO["email"], DATOS_REGISTRO["password"]
        ).refresh_token
    token = _token_de_restablecimiento(db_concurrente)

    emitiendo, seguir, restablecido = threading.Event(), threading.Event(), threading.Event()
    nuevo_original = seguridad.nuevo_refresh_token

    def nuevo_refresh_token():
        if threading.current_thread().name == "refresh":
            emitiendo.set()
            assert seguir.wait(ESPERA)
        return nuevo_original()

    monkeypatch.setattr(seguridad, "nuevo_refresh_token", nuevo_refresh_token)

    def renovar():
        with Session(db_concurrente) as s:
            return servicio.refrescar(s, settings, refresh)

    def restablecer():
        try:
            with Session(db_concurrente) as s:
                servicio.restablecer_contrasenia(s, servicio.Efectos(), token, NUEVA)
        finally:
            restablecido.set()

    hilo_refresh, _ = _en_hilo("refresh", renovar)
    assert emitiendo.wait(ESPERA)
    hilo_reset, resultado_reset = _en_hilo("restablecimiento", restablecer)
    _esperar_bloqueo(db_concurrente, restablecido)
    seguir.set()
    hilo_refresh.join(ESPERA)
    hilo_reset.join(ESPERA)

    assert "error" not in resultado_reset, resultado_reset
    assert _refresh_tokens_vigentes(db_concurrente) == 0


@pytest.mark.concurrencia
def test_restablecimiento_y_restablecimiento_por_admin_simultaneos_no_se_bloquean_mutuamente(
    db_concurrente, monkeypatch
):
    """El restablecimiento se pausa con la fila del usuario y la del token ya
    tomadas, y el admin queda esperando la del usuario: se serializan sin deadlock."""
    settings = get_settings()
    user_id = _cliente_activo(db_concurrente)
    token = _token_de_restablecimiento(db_concurrente)

    consumido, seguir, admin_terminado = threading.Event(), threading.Event(), threading.Event()
    consumir_original = tokens_cuenta.consumir

    def consumir(session, token, tipo):
        resultado = consumir_original(session, token, tipo)
        if threading.current_thread().name == "restablecimiento":
            consumido.set()
            assert seguir.wait(ESPERA)
        return resultado

    monkeypatch.setattr(tokens_cuenta, "consumir", consumir)

    def restablecer():
        with Session(db_concurrente) as s:
            servicio.restablecer_contrasenia(s, servicio.Efectos(), token, NUEVA)

    def restablecer_por_admin():
        try:
            with Session(db_concurrente) as s:
                servicio.admin_restablecer(s, settings, servicio.Efectos(), user_id)
        finally:
            admin_terminado.set()

    hilo_reset, resultado_reset = _en_hilo("restablecimiento", restablecer)
    assert consumido.wait(ESPERA)
    hilo_admin, resultado_admin = _en_hilo("admin", restablecer_por_admin)
    esperando = _esperar_bloqueo(db_concurrente, admin_terminado)
    seguir.set()
    hilo_reset.join(ESPERA)
    hilo_admin.join(ESPERA)

    assert esperando, "el admin no quedo esperando el lock del restablecimiento"
    assert "error" not in resultado_reset, resultado_reset
    assert "error" not in resultado_admin, resultado_admin
    # El admin corre despues: la cuenta queda bloqueada, sin sesiones y con su link vigente.
    with db_concurrente.connect() as c:
        assert c.scalar(text("SELECT estado FROM users")) == "bloqueada"
        assert c.scalar(text(
            "SELECT count(*) FROM tokens_cuenta WHERE tipo = 'restablecimiento' AND used_at IS NULL"
        )) == 1
    assert _refresh_tokens_vigentes(db_concurrente) == 0
