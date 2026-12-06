"""Feed interno de cambios para el indice de busqueda: GET /internal/indice."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app import cron, servicio
from tests.helpers import VentasFalsa, datos_evento, datos_recinto

OWNER = {"X-User-Id": "10", "X-User-Role": "event_owner"}


@pytest.fixture
def recinto(client):
    return client.post("/eventos/recintos", json=datos_recinto(), headers=OWNER).json()


def _crear(client, recinto_id: int, **cambios) -> int:
    return client.post("/eventos", json=datos_evento(recinto_id, **cambios), headers=OWNER).json()["id"]


def _fijar(db_session, evento_id: int, actualizado: datetime, **columnas) -> None:
    """Fija `actualizado_at` (con el trigger apagado dentro de la transaccion del test)."""
    db_session.execute(text("ALTER TABLE eventos DISABLE TRIGGER tr_eventos_actualizado_at"))
    asignaciones = ", ".join(["actualizado_at = :a", *(f"{c} = :{c}" for c in columnas)])
    db_session.execute(text(f"UPDATE eventos SET {asignaciones} WHERE id = :e"),
                       {"a": actualizado, "e": evento_id, **columnas})
    db_session.execute(text("ALTER TABLE eventos ENABLE TRIGGER tr_eventos_actualizado_at"))
    db_session.expire_all()


def _indice(client, **params):
    r = client.get("/internal/indice", params=params)
    assert r.status_code == 200
    return r.json()


# En el pasado y relativo: now() dentro del test tiene que quedar despues.
BASE = (datetime.now(UTC) - timedelta(days=30)).replace(microsecond=0)


def test_cambios_desde_un_instante(client, recinto, db_session):
    e3 = _crear(client, recinto["id"], nombre="Tres")
    e5 = _crear(client, recinto["id"], nombre="Cinco", generos=["cumbia"], participantes=["Ciro"],
                descripcion="Una noche de cumbia")
    _fijar(db_session, e3, BASE, estado="publicado")
    _fijar(db_session, e5, BASE + timedelta(minutes=5))

    items = _indice(client, desde=(BASE + timedelta(minutes=2)).isoformat())
    assert [i["id"] for i in items] == [e5]
    item = items[0]
    assert item["estado"] == "borrador"
    assert item["tipo"] == "recital"
    assert item["generos"] == ["cumbia"]
    assert item["participantes"] == ["Ciro"]
    assert item["organizador"] == "DF Entertainment"
    assert item["descripcion"] == "Una noche de cumbia"
    assert item["recinto"] == {"nombre": "Estadio", "localidad": "La Plata", "provincia": "Buenos Aires"}
    assert item["fecha"] and item["actualizado_at"]


def test_sin_desde_devuelve_todo_en_orden(client, recinto, db_session):
    ids = [_crear(client, recinto["id"], nombre=f"E{n}") for n in range(3)]
    for n, evento_id in enumerate(reversed(ids)):
        _fijar(db_session, evento_id, BASE + timedelta(minutes=n))
    assert [i["id"] for i in _indice(client)] == list(reversed(ids))


def test_paginado_con_el_mismo_instante(client, recinto, db_session):
    """Varios eventos con el mismo actualizado_at: la pagina siguiente avanza por id."""
    ids = [_crear(client, recinto["id"], nombre=f"E{n}") for n in range(5)]
    for evento_id in ids:
        _fijar(db_session, evento_id, BASE)

    primera = _indice(client, desde=BASE.isoformat(), limite=2)
    assert [i["id"] for i in primera] == ids[:2]
    segunda = _indice(client, desde=primera[-1]["actualizado_at"], despues_id=primera[-1]["id"], limite=2)
    assert [i["id"] for i in segunda] == ids[2:4]
    tercera = _indice(client, desde=segunda[-1]["actualizado_at"], despues_id=segunda[-1]["id"], limite=2)
    assert [i["id"] for i in tercera] == ids[4:]


def test_limite_invalido(client):
    assert client.get("/internal/indice", params={"limite": 0}).status_code == 422
    assert client.get("/internal/indice", params={"desde": "2026-12-06T10:00:00"}).status_code == 422


def test_publicar_mueve_actualizado_at(client, recinto, db_session):
    evento_id = _crear(client, recinto["id"])
    _fijar(db_session, evento_id, BASE)
    db_session.execute(text("UPDATE eventos SET estado = 'publicado' WHERE id = :e"), {"e": evento_id})
    items = _indice(client, desde=(BASE + timedelta(minutes=1)).isoformat())
    assert [(i["id"], i["estado"]) for i in items] == [(evento_id, "publicado")]


@pytest.mark.concurrencia
def test_cancelacion_confirmada_por_el_cron_aparece_en_el_feed(db_concurrente, monkeypatch):
    """El cron confirma la cancelacion en una transaccion propia: el trigger mueve actualizado_at."""
    from sqlalchemy.orm import Session

    from app.identidad import Identidad
    from app.schemas import EventoIn

    ventas = VentasFalsa()
    owner = Identidad(user_id=10, rol="event_owner")
    with Session(db_concurrente) as s:
        recinto = servicio.crear_recinto(s, "Estadio", "", "La Plata", "Buenos Aires")
        evento = servicio.crear_evento(s, EventoIn(**datos_evento(recinto.id)), owner)
        evento_id = evento.id
        s.execute(text("UPDATE eventos SET estado = 'publicado', publicado_at = now() WHERE id = :e"), {"e": evento_id})
        s.commit()
        ventas.eventos[evento_id] = {"version": 0, "fecha_inicio": None, "cancelado": False}

        ventas.caida = True
        assert servicio.cancelar(s, evento_id, owner, ventas) == servicio.Resultado.PENDIENTE
        desde = s.scalar(text("SELECT clock_timestamp()"))

    ventas.caida = False
    with Session(db_concurrente) as s:
        s.execute(text("UPDATE operaciones_ventas SET proximo_intento_at = now()"))
        s.commit()
    cron.ciclo(lambda: Session(db_concurrente), ventas, lote=10)

    with Session(db_concurrente) as s:
        cambios = servicio.cambios_para_indice(s, desde, 100)
        assert [(e.id, e.estado) for e in cambios] == [(evento_id, "cancelado")]
