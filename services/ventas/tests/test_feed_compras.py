"""Feed interno de compras y devoluciones para las recomendaciones de descubrimiento."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from tests.helpers import ADMIN, CLIENTE, OTRO_CLIENTE, ZONA_GENERAL, reservar

FUTURO = "2099-12-20T21:00:00+00:00"
DIEZ = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def _inventario(evento_id: int, capacidad: int = 20) -> dict:
    return {"evento_id": evento_id, "fecha_inicio": FUTURO,
            "zonas": [{"zona_id": ZONA_GENERAL, "tipo": "general", "precio": "100.00", "capacidad": capacidad}]}


@pytest.fixture
def c(client):
    for evento_id in (7, 8):
        assert client.post("/internal/inventario", json=_inventario(evento_id)).status_code == 200
    return client


def _comprar(c, evento_id: int, cantidad: int, headers=CLIENTE, instante: datetime | None = None, db=None) -> int:
    reserva = reservar(c, generales=[(ZONA_GENERAL, cantidad)], headers=headers, evento_id=evento_id)
    assert reserva.status_code == 201, reserva.text
    pago = c.post(f"/ventas/reservas/{reserva.json()['id']}/pago", headers=headers)
    assert pago.status_code == 201, pago.text
    orden_id = pago.json()["id"]
    if instante is not None:
        db.execute(text("UPDATE ordenes SET created_at = :a WHERE id = :o"), {"a": instante, "o": orden_id})
    return orden_id


def _items(db, orden_id: int) -> list[int]:
    return list(db.scalars(text("SELECT id FROM orden_items WHERE orden_id = :o ORDER BY id"), {"o": orden_id}))


def _devolver(c, db, orden_item_id: int, aprobar: bool = True, instante: datetime | None = None) -> int:
    r = c.post("/ventas/devoluciones", json={"orden_item_id": orden_item_id}, headers=CLIENTE)
    assert r.status_code == 201, r.text
    devolucion_id = r.json()["id"]
    if aprobar:
        assert c.post(f"/ventas/devoluciones/{devolucion_id}/aprobar", headers=ADMIN).status_code == 200
        if instante is not None:
            db.execute(text("UPDATE devoluciones SET resuelto_at = :a WHERE id = :d"), {"a": instante, "d": devolucion_id})
    return devolucion_id


def _feed(c, **params) -> list[dict]:
    r = c.get("/internal/compras", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _resumen(movimientos) -> list[tuple]:
    return [(m["movimiento_id"], m["user_id"], m["evento_id"], m["tickets"]) for m in movimientos]


def test_compras_y_devoluciones_desde_un_instante(c, db_session):
    _comprar(c, 8, 1, instante=DIEZ - timedelta(hours=2), db=db_session)  # antes de las 09:00
    orden = _comprar(c, 7, 3, instante=DIEZ, db=db_session)
    devolucion = _devolver(c, db_session, _items(db_session, orden)[0], instante=DIEZ + timedelta(minutes=20))

    movimientos = _feed(c, desde=(DIEZ - timedelta(hours=1)).isoformat())
    assert _resumen(movimientos) == [(f"o:{orden}:7", 20, 7, 3), (f"d:{devolucion}", 20, 7, -1)]
    assert [datetime.fromisoformat(m["instante"]) for m in movimientos] == [DIEZ, DIEZ + timedelta(minutes=20)]


def test_reservas_sin_pagar_y_devoluciones_pendientes_o_rechazadas_no_se_informan(c, db_session):
    assert reservar(c, generales=[(ZONA_GENERAL, 2)], evento_id=8).status_code == 201  # sin pagar
    orden = _comprar(c, 7, 2)
    pendiente, rechazada = _items(db_session, orden)
    _devolver(c, db_session, pendiente, aprobar=False)
    id_rechazada = _devolver(c, db_session, rechazada, aprobar=False)
    assert c.post(f"/ventas/devoluciones/{id_rechazada}/rechazar", json={"nota": "no"}, headers=ADMIN).status_code == 200

    assert _resumen(_feed(c)) == [(f"o:{orden}:7", 20, 7, 2)]


def test_una_compra_con_entradas_ya_devueltas_informa_la_cantidad_original(c, db_session):
    """El ticket devuelto vuelve al stock y pierde su orden, pero el item de la orden queda:
    releer la compra da siempre lo mismo y la devolucion se resta una sola vez."""
    orden = _comprar(c, 7, 3)
    devolucion = _devolver(c, db_session, _items(db_session, orden)[0])
    # En la transaccion del test, compra y devolucion tienen el mismo now(): el orden no importa.
    assert set(_resumen(_feed(c))) == {(f"o:{orden}:7", 20, 7, 3), (f"d:{devolucion}", 20, 7, -1)}
    assert db_session.scalar(text("SELECT count(*) FROM tickets WHERE orden_id = :o"), {"o": orden}) == 2


def test_cinco_movimientos_con_el_mismo_instante_en_paginas_de_dos(c, db_session):
    ordenes = [_comprar(c, 7 + i % 2, 1, headers=CLIENTE if i % 2 else OTRO_CLIENTE, instante=DIEZ, db=db_session)
               for i in range(5)]
    vistos, desde, despues_id = [], DIEZ.isoformat(), None
    while True:
        pagina = _feed(c, desde=desde, limite=2, **({"despues_id": despues_id} if despues_id else {}))
        vistos += [m["movimiento_id"] for m in pagina]
        if len(pagina) < 2:
            break
        desde, despues_id = pagina[-1]["instante"], pagina[-1]["movimiento_id"]
    assert sorted(vistos) == sorted(f"o:{o}:{7 + i % 2}" for i, o in enumerate(ordenes))
    assert len(vistos) == len(set(vistos)) == 5


def test_parametros_invalidos(client):
    assert client.get("/internal/compras", params={"limite": 0}).status_code == 422
    assert client.get("/internal/compras", params={"desde": "2026-12-06T10:00:00"}).status_code == 422
