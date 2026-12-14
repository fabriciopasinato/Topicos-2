"""GET /ventas/compras/qr: codigos de acceso de las entradas vigentes del cliente.

No levanta ni simula eventos: cubre tambien "eventos caido".
"""

import pytest
from sqlalchemy import text

from app import codigo_acceso, servicio
from app.config import get_settings
from tests.helpers import ADMIN, CLIENTE, OTRO_CLIENTE, OWNER, ZONA_GENERAL, inventario, reservar

URL = "/ventas/compras/qr"
# Inicio exacto de una ventana de 300 s (2026-12-20 21:00:00 UTC).
INICIO = 1_797_800_400.0


@pytest.fixture
def c(client):
    client.post("/internal/inventario", json={**inventario(), "fecha_inicio": "2099-12-20T21:00:00+00:00"})
    return client


def _comprar(c, asientos=(), generales=(), headers=CLIENTE):
    reserva = reservar(c, asientos=asientos, generales=generales, headers=headers).json()
    assert c.post(f"/ventas/reservas/{reserva['id']}/pago", headers=headers).status_code == 201
    return c.get("/ventas/compras", headers=headers).json()[-1]


def _items(orden):
    return [t["orden_item_id"] for t in orden["tickets"]]


def _codigos(c, headers=CLIENTE):
    r = c.get(URL, headers=headers)
    assert r.status_code == 200
    return r.json()


def _por_item(respuesta):
    return {x["orden_item_id"]: x["contenido"] for x in respuesta["codigos"]}


def _devolver(c, item_id, aprobar=True, headers=CLIENTE):
    dev = c.post("/ventas/devoluciones", json={"orden_item_id": item_id}, headers=headers).json()
    if aprobar:
        assert c.post(f"/ventas/devoluciones/{dev['id']}/aprobar", headers=ADMIN).status_code == 200
    return dev


@pytest.fixture
def reloj(monkeypatch):
    """Fija el instante que usa el servicio para calcular la ventana."""
    instante = {"t": INICIO}
    monkeypatch.setattr(servicio, "_ahora", lambda: instante["t"])
    return instante


# --- Codigos de la ventana actual -------------------------------------------------

def test_codigos_de_entradas_vigentes_con_vencimiento_comun(c, reloj):
    reloj["t"] = INICIO + 117
    orden = _comprar(c, asientos=["A-1", "A-2"])
    r = _codigos(c)
    assert set(_por_item(r)) == set(_items(orden))
    assert r["ventana_segundos"] == 300
    assert r["segundos_restantes"] == 183
    assert r["vence_at"].startswith("2026-12-20T21:05:00")
    for item_id, contenido in _por_item(r).items():
        assert contenido.startswith(f"TQ1.{item_id}.")


def test_mismo_contenido_dentro_de_la_ventana(c, reloj):
    _comprar(c, asientos=["A-1"])
    primera = _codigos(c)
    reloj["t"] = INICIO + 299
    segunda = _codigos(c)
    assert _por_item(primera) == _por_item(segunda)
    assert primera["vence_at"] == segunda["vence_at"]


def test_contenido_distinto_al_cambiar_de_ventana(c, reloj):
    _comprar(c, asientos=["A-1"])
    primera = _codigos(c)
    reloj["t"] = INICIO + 300
    segunda = _codigos(c)
    (item_id,) = _por_item(primera)
    assert _por_item(primera)[item_id] != _por_item(segunda)[item_id]
    assert segunda["vence_at"] > primera["vence_at"]


def test_duracion_de_ventana_configurada(c, reloj, monkeypatch):
    monkeypatch.setattr(get_settings(), "qr_ventana_segundos", 60)
    _comprar(c, asientos=["A-1"])
    reloj["t"] = INICIO + 30
    primera = _codigos(c)
    assert primera["ventana_segundos"] == 60 and primera["segundos_restantes"] == 30
    reloj["t"] = INICIO + 60
    assert _por_item(_codigos(c)) != _por_item(primera)


def test_el_contenido_se_verifica_con_el_secreto_del_item(c, db_session, reloj):
    orden = _comprar(c, asientos=["A-1"])
    (item_id,) = _items(orden)
    secreto = db_session.scalar(text("SELECT secreto FROM orden_items WHERE id = :i"), {"i": item_id})
    _, item, ventana, firma = _por_item(_codigos(c))[item_id].split(".")
    assert codigo_acceso.firma(secreto, int(item), int(ventana)) == firma


def test_respuesta_no_cacheable(c):
    _comprar(c, asientos=["A-1"])
    assert c.get(URL, headers=CLIENTE).headers["cache-control"] == "no-store"


def test_cliente_sin_compras_recibe_lista_vacia(c):
    assert _codigos(c)["codigos"] == []


def test_el_secreto_no_sale_en_la_respuesta(c, db_session):
    orden = _comprar(c, asientos=["A-1"])
    secreto = db_session.scalar(text("SELECT secreto FROM orden_items WHERE id = :i"), {"i": _items(orden)[0]})
    r = c.get(URL, headers=CLIENTE)
    assert "secreto" not in r.text and secreto not in r.text.lower()


# --- Solo el duenio de la compra --------------------------------------------------

def test_no_incluye_items_de_otro_cliente(c):
    propia = _comprar(c, asientos=["A-1"])
    ajena = _comprar(c, asientos=["A-2"], headers=OTRO_CLIENTE)
    assert set(_por_item(_codigos(c))) == set(_items(propia))
    assert set(_por_item(_codigos(c, OTRO_CLIENTE))) == set(_items(ajena))


@pytest.mark.parametrize("headers", [ADMIN, OWNER])
def test_rol_no_autorizado_responde_403(c, headers):
    assert c.get(URL, headers=headers).status_code == 403


def test_sin_identidad_responde_401(c):
    assert c.get(URL).status_code == 401


# --- Solo las entradas vigentes ---------------------------------------------------

def test_devolucion_aprobada_no_tiene_codigo(c):
    orden = _comprar(c, asientos=["A-1", "A-2"])
    devuelto, conservado = _items(orden)
    _devolver(c, devuelto)
    assert set(_por_item(_codigos(c))) == {conservado}


def test_devolucion_pendiente_conserva_el_codigo(c):
    orden = _comprar(c, asientos=["A-1"])
    _devolver(c, _items(orden)[0], aprobar=False)
    assert set(_por_item(_codigos(c))) == set(_items(orden))


def test_devolucion_rechazada_conserva_el_codigo(c):
    orden = _comprar(c, asientos=["A-1"])
    dev = _devolver(c, _items(orden)[0], aprobar=False)
    assert c.post(f"/ventas/devoluciones/{dev['id']}/rechazar", headers=ADMIN).status_code == 200
    assert set(_por_item(_codigos(c))) == set(_items(orden))


def test_evento_cancelado_no_tiene_codigo(c, db_session):
    _comprar(c, asientos=["A-1"])
    db_session.execute(text("UPDATE inventario_eventos SET cancelado = true"))
    assert _codigos(c)["codigos"] == []


def test_evento_iniciado_dentro_del_plazo_conserva_el_codigo(c, db_session):
    orden = _comprar(c, asientos=["A-1"])
    db_session.execute(text("UPDATE inventario_eventos SET fecha_inicio = now() - interval '2 hours'"))
    assert set(_por_item(_codigos(c))) == set(_items(orden))


def test_plazo_de_acceso_vencido_no_tiene_codigo(c, db_session):
    _comprar(c, asientos=["A-1"])
    db_session.execute(text("UPDATE inventario_eventos SET fecha_inicio = now() - interval '7 hours'"))
    assert _codigos(c)["codigos"] == []


def test_plazo_de_acceso_configurado(c, db_session, monkeypatch):
    _comprar(c, asientos=["A-1"])
    db_session.execute(text("UPDATE inventario_eventos SET fecha_inicio = now() - interval '2 hours'"))
    monkeypatch.setattr(get_settings(), "qr_horas_tras_inicio", 1)
    assert _codigos(c)["codigos"] == []


def test_evento_sin_fecha_registrada_tiene_codigo(client):
    client.post("/internal/inventario", json=inventario())
    orden = _comprar(client, generales=[(ZONA_GENERAL, 1)])
    assert set(_por_item(_codigos(client))) == set(_items(orden))


def test_reventa_de_un_ticket_devuelto(c, reloj):
    original = _comprar(c, asientos=["A-1"])
    (item_a,) = _items(original)
    codigo_anterior = _por_item(_codigos(c))[item_a]
    _devolver(c, item_a)

    reventa = _comprar(c, asientos=["A-1"], headers=OTRO_CLIENTE)
    (item_b,) = _items(reventa)
    assert _codigos(c)["codigos"] == []
    codigos_b = _por_item(_codigos(c, OTRO_CLIENTE))
    assert set(codigos_b) == {item_b} and codigos_b[item_b] != codigo_anterior
