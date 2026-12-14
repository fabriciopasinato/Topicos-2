"""Estado de venta del evento (disponible / ultimas / agotado) y su feed interno."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app import servicio
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import ADMIN, CLIENTE, EVENTO, OTRO_CLIENTE, ZONA_GENERAL, reservar

FUTURO = "2099-12-20T21:00:00+00:00"


def inventario_general(evento_id: int = EVENTO, capacidad: int = 100) -> dict:
    return {
        "evento_id": evento_id,
        "fecha_inicio": FUTURO,
        "zonas": [{"zona_id": ZONA_GENERAL, "tipo": "general", "precio": "100.00", "capacidad": capacidad}],
    }


@pytest.fixture
def c(client):
    assert client.post("/internal/inventario", json=inventario_general()).status_code == 200
    return client


def _vender_directo(db_session, cantidad: int, evento_id: int = EVENTO) -> None:
    """Prepara el escenario marcando tickets como vendidos sin pasar por el pago."""
    db_session.execute(
        text("UPDATE tickets SET estado = 'vendido' WHERE id IN "
             "(SELECT id FROM tickets WHERE evento_id = :e AND estado = 'disponible' ORDER BY id LIMIT :n)"),
        {"e": evento_id, "n": cantidad},
    )


def _estado(db_session, evento_id: int = EVENTO) -> tuple[str, datetime]:
    db_session.expire_all()
    return db_session.execute(
        text("SELECT estado_venta, estado_venta_at FROM inventario_eventos WHERE evento_id = :e"), {"e": evento_id}
    ).one()


def _comprar(c, cantidad: int = 1, headers=CLIENTE):
    reserva = reservar(c, generales=[(ZONA_GENERAL, cantidad)], headers=headers)
    assert reserva.status_code == 201, reserva.text
    pago = c.post(f"/ventas/reservas/{reserva.json()['id']}/pago", headers=headers)
    assert pago.status_code == 201, pago.text
    return pago.json()


# --- Calculo ----------------------------------------------------------------------

@pytest.mark.parametrize(("total", "vendidos", "esperado"), [
    (100, 0, "disponible"), (100, 89, "disponible"), (100, 90, "ultimas"), (100, 99, "ultimas"),
    (100, 100, "agotado"), (0, 0, "disponible"),
])
def test_calculo_del_estado(total, vendidos, esperado):
    assert servicio.calcular_estado_venta(total, vendidos, 0.9) == esperado


def test_umbral_configurable():
    assert servicio.calcular_estado_venta(100, 50, 0.5) == "ultimas"


def test_inventario_nuevo_esta_disponible(c, db_session):
    assert _estado(db_session)[0] == "disponible"


# --- Recalculo despues del pago y de la devolucion --------------------------------------

def test_se_paga_la_ultima_entrada(c, db_session):
    _vender_directo(db_session, 99)
    servicio.recalcular_estado_venta(db_session, EVENTO)
    estado, instante = _estado(db_session)
    assert estado == "ultimas"

    _comprar(c)
    estado_final, instante_final = _estado(db_session)
    assert estado_final == "agotado"
    assert instante_final > instante


def test_reservas_sin_pagar_no_cuentan(c, db_session):
    _vender_directo(db_session, 50)
    reservar(c, generales=[(ZONA_GENERAL, 10)])  # 10 reservadas sin pagar
    db_session.execute(
        text("UPDATE tickets SET estado = 'reservado', reservado_hasta = now() + interval '5 minutes' "
             "WHERE evento_id = :e AND estado = 'disponible'"), {"e": EVENTO},
    )
    servicio.recalcular_estado_venta(db_session, EVENTO)
    assert _estado(db_session)[0] == "disponible"


def test_devolucion_de_un_evento_agotado(c, db_session):
    _vender_directo(db_session, 99)
    _comprar(c)
    assert _estado(db_session)[0] == "agotado"

    item_id = c.get("/ventas/compras", headers=CLIENTE).json()[-1]["tickets"][0]["orden_item_id"]
    devolucion = c.post("/ventas/devoluciones", json={"orden_item_id": item_id}, headers=CLIENTE).json()
    assert _estado(db_session)[0] == "agotado"  # la solicitud sola no libera nada
    assert c.post(f"/ventas/devoluciones/{devolucion['id']}/aprobar", headers=ADMIN).status_code == 200
    assert _estado(db_session)[0] == "ultimas"


def test_venta_que_no_cambia_el_estado(c, db_session):
    _vender_directo(db_session, 10)
    antes = _estado(db_session)
    _comprar(c)
    assert _estado(db_session) == antes


def test_si_el_recalculo_falla_el_pago_igual_se_confirma(c, db_session, monkeypatch, caplog):
    def falla(*_args, **_kwargs):
        raise RuntimeError("se cayo la base")

    monkeypatch.setattr(servicio, "recalcular_estado_venta", falla)
    _comprar(c)
    assert "no se pudo recalcular el estado de venta" in caplog.text
    assert db_session.scalar(text("SELECT count(*) FROM tickets WHERE estado = 'vendido'")) == 1


def test_evento_sin_inventario_no_falla(db_session):
    assert servicio.recalcular_estado_venta(db_session, 999) is None


@pytest.mark.concurrencia
def test_pagos_simultaneos_de_las_ultimas_entradas(db_concurrente):
    """Dos clientes pagan a la vez las dos entradas que quedan: el ultimo recalculo
    ve las dos ventas y el estado final es agotado."""
    eng = create_engine(TEST_DATABASE_URL, pool_size=5, max_overflow=0)
    try:
        with Session(eng) as s:
            servicio.recibir_inventario(s, {**inventario_general(), "fecha_inicio": datetime(2099, 12, 20, tzinfo=UTC)})
            s.execute(text("UPDATE tickets SET estado = 'vendido' WHERE id IN "
                           "(SELECT id FROM tickets ORDER BY id LIMIT 98)"))
            s.commit()
            pedido = servicio.PedidoReserva(evento_id=EVENTO, asientos=(), generales=((ZONA_GENERAL, 1),))
            reservas = [servicio.reservar(s, user_id, f"clave-{user_id}", pedido, 5, 10).id for user_id in (20, 21)]

        barrera = threading.Barrier(2)
        errores = []

        def pagar(reserva_id: int, user_id: int):
            with Session(eng) as session:
                barrera.wait()
                try:
                    servicio.pagar(session, reserva_id, user_id)
                except Exception as error:  # noqa: BLE001
                    errores.append(error)

        hilos = [threading.Thread(target=pagar, args=(r, u)) for r, u in zip(reservas, (20, 21))]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=30)
        assert not errores
        with eng.connect() as conexion:
            assert conexion.scalar(text("SELECT estado_venta FROM inventario_eventos")) == "agotado"
    finally:
        eng.dispose()


# --- Feed interno -------------------------------------------------------------------

BASE = (datetime.now(UTC) - timedelta(days=1)).replace(microsecond=0)


def _fijar(db_session, evento_id: int, estado: str, instante: datetime) -> None:
    db_session.execute(
        text("UPDATE inventario_eventos SET estado_venta = :s, estado_venta_at = :a WHERE evento_id = :e"),
        {"s": estado, "a": instante, "e": evento_id},
    )


def _feed(client, **params):
    r = client.get("/internal/estado-venta", params=params)
    assert r.status_code == 200
    return r.json()


def test_feed_cambios_desde_un_instante(client, db_session):
    for evento_id in (3, 5):
        client.post("/internal/inventario", json=inventario_general(evento_id, capacidad=10))
    _fijar(db_session, 3, "agotado", BASE)
    _fijar(db_session, 5, "ultimas", BASE + timedelta(minutes=5))

    cambios = _feed(client, desde=(BASE + timedelta(minutes=2)).isoformat())
    assert [(x["evento_id"], x["estado_venta"]) for x in cambios] == [(5, "ultimas")]


def test_feed_muchas_ventas_sin_cambio_de_estado(c, db_session):
    _fijar(db_session, EVENTO, "disponible", BASE)
    desde = datetime.now(UTC) - timedelta(minutes=1)
    for _ in range(3):
        _comprar(c, cantidad=10)  # 30 de 100: sigue disponible
    assert _feed(c, desde=desde.isoformat()) == []


def test_feed_paginado_con_el_mismo_instante(client, db_session):
    for evento_id in (1, 2, 3):
        client.post("/internal/inventario", json=inventario_general(evento_id, capacidad=10))
        _fijar(db_session, evento_id, "agotado", BASE)
    primera = _feed(client, desde=BASE.isoformat(), limite=2)
    assert [x["evento_id"] for x in primera] == [1, 2]
    segunda = _feed(client, desde=primera[-1]["estado_venta_at"], despues_id=2, limite=2)
    assert [x["evento_id"] for x in segunda] == [3]


def test_feed_parametros_invalidos(client):
    assert client.get("/internal/estado-venta", params={"limite": 0}).status_code == 422
    assert client.get("/internal/estado-venta", params={"desde": "2026-12-06T10:00:00"}).status_code == 422


def test_otro_cliente_no_cambia_nada_del_feed(c, db_session):
    """Sanity: el feed no expone datos de compradores, solo el estado por evento."""
    _comprar(c, headers=OTRO_CLIENTE)
    [item] = _feed(c)
    assert set(item) == {"evento_id", "estado_venta", "estado_venta_at"}
