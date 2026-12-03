"""7.2 Recepcion del inventario y 7.3 disponibilidad efectiva."""

import pytest
from sqlalchemy import text

from tests.helpers import CLIENTE, EVENTO, ZONA_GENERAL, ZONA_NUMERADA, asiento, disponibilidad, inventario, reservar


@pytest.fixture
def con_inventario(client):
    client.post("/internal/inventario", json=inventario())
    return client


def test_inventario_nuevo_crea_un_ticket_por_entrada(client, db_session):
    r = client.post("/internal/inventario", json=inventario(filas=("A", "B", "C"), por_fila=10, capacidad_general=500))
    assert r.status_code == 200 and r.json()["creado"] is True
    conteo = dict(db_session.execute(text(
        "SELECT tipo_zona, count(*) FROM tickets WHERE estado = 'disponible' GROUP BY tipo_zona"
    )).all())
    assert conteo == {"numerada": 30, "general": 500}


def test_inventario_reenviado_no_duplica(client, db_session):
    client.post("/internal/inventario", json=inventario())
    r = client.post("/internal/inventario", json=inventario())
    assert r.status_code == 200 and r.json()["creado"] is False
    assert db_session.scalar(text("SELECT count(*) FROM tickets")) == 40


def _fecha_guardada(db_session, evento_id: int = 1):
    return db_session.scalar(text("SELECT fecha_inicio FROM inventario_eventos WHERE evento_id = :e"), {"e": evento_id})


def test_inventario_con_fecha_de_inicio_la_guarda(client, db_session):
    r = client.post("/internal/inventario", json={**inventario(), "fecha_inicio": "2026-12-20T21:00:00-03:00"})
    assert r.status_code == 200
    assert _fecha_guardada(db_session).isoformat() == "2026-12-21T00:00:00+00:00"


def test_inventario_sin_fecha_se_recibe_como_antes(client, db_session):
    r = client.post("/internal/inventario", json=inventario())
    assert r.status_code == 200 and r.json()["creado"] is True
    assert _fecha_guardada(db_session) is None


def test_inventario_reenviado_con_otra_fecha_sin_reservas_actualiza_la_fecha(client, db_session):
    client.post("/internal/inventario", json={**inventario(), "fecha_inicio": "2026-12-20T21:00:00+00:00"})
    r = client.post("/internal/inventario", json={**inventario(), "fecha_inicio": "2027-01-03T21:00:00+00:00"})
    assert r.status_code == 200
    assert _fecha_guardada(db_session).isoformat() == "2027-01-03T21:00:00+00:00"
    assert db_session.scalar(text("SELECT count(*) FROM tickets")) == 40


def test_los_tickets_guardan_copia_del_precio(con_inventario, db_session):
    precios = dict(db_session.execute(text("SELECT DISTINCT tipo_zona, precio FROM tickets")).all())
    assert float(precios["numerada"]) == 1500.0 and float(precios["general"]) == 800.0


def test_disponibilidad_de_evento_inexistente_responde_404(client):
    assert client.get("/ventas/eventos/999/disponibilidad").status_code == 404


def test_disponibilidad_tras_una_venta(con_inventario, db_session):
    db_session.execute(text("UPDATE tickets SET estado = 'vendido' WHERE fila = 'A' AND numero = 5"))
    assert asiento(con_inventario, "A-5")["disponible"] is False
    assert all(asiento(con_inventario, f"A-{n}")["disponible"] for n in (1, 2, 3, 4, 6, 7, 8, 9, 10))


def test_asiento_con_reserva_vigente_no_esta_disponible(con_inventario):
    reservar(con_inventario, asientos=["A-6"])
    assert asiento(con_inventario, "A-6")["disponible"] is False


def test_asiento_con_reserva_vencida_esta_disponible(con_inventario, db_session):
    reservar(con_inventario, asientos=["A-6"])
    db_session.execute(text("UPDATE tickets SET reservado_hasta = now() - interval '1 minute' WHERE reserva_id IS NOT NULL"))
    assert asiento(con_inventario, "A-6")["disponible"] is True


def test_cantidad_restante_por_zona_general(con_inventario):
    reservar(con_inventario, generales=[(ZONA_GENERAL, 3)])
    zonas = disponibilidad(con_inventario)
    assert zonas[ZONA_GENERAL]["disponibles"] == 7 and zonas[ZONA_GENERAL]["total"] == 10
    assert zonas[ZONA_NUMERADA]["disponibles"] == 30


def test_la_ruta_interna_no_esta_bajo_el_prefijo_publico(client):
    # El gateway solo reenvia /api/ventas/* -> /ventas/*; el inventario vive en
    # /internal/*, fuera de ese prefijo (ver gateway/tests/test_proxy.py).
    assert client.post("/ventas/internal/inventario", json=inventario()).status_code in (404, 405)


def test_inventario_reenviado_con_otro_contenido_no_se_ignora_en_silencio(client, db_session):
    client.post("/internal/inventario", json=inventario())
    corregido = inventario()
    corregido["zonas"][1]["precio"] = "1200.00"

    r = client.post("/internal/inventario", json=corregido)

    precio_guardado = db_session.scalar(text("SELECT DISTINCT precio FROM tickets WHERE tipo_zona = 'general'"))
    assert r.status_code == 200 and float(precio_guardado) == 1200.0


def test_inventario_distinto_con_reservas_responde_409_y_no_toca_los_tickets(con_inventario, db_session):
    assert reservar(con_inventario, asientos=["A-1"]).status_code == 201
    corregido = inventario()
    corregido["zonas"][1]["precio"] = "1200.00"

    r = con_inventario.post("/internal/inventario", json=corregido)

    assert r.status_code == 409
    precios = dict(db_session.execute(text("SELECT DISTINCT tipo_zona, precio FROM tickets")).all())
    assert float(precios["general"]) == 800.0
    assert db_session.scalar(text("SELECT count(*) FROM tickets WHERE estado = 'reservado'")) == 1


def test_inventario_con_otras_zonas_sin_reservas_reemplaza_los_tickets(client, db_session):
    client.post("/internal/inventario", json=inventario())

    r = client.post("/internal/inventario", json=inventario(filas=("A",), por_fila=5, capacidad_general=7))

    assert r.status_code == 200
    conteo = dict(db_session.execute(text("SELECT tipo_zona, count(*) FROM tickets GROUP BY tipo_zona")).all())
    assert conteo == {"numerada": 5, "general": 7}


def test_mismo_inventario_con_reservas_sigue_siendo_idempotente(con_inventario, db_session):
    assert reservar(con_inventario, asientos=["A-1"]).status_code == 201
    mismo = inventario()
    mismo["zonas"][0]["precio"] = "1500.0"

    r = con_inventario.post("/internal/inventario", json=mismo)

    assert r.status_code == 200 and r.json()["creado"] is False
    assert db_session.scalar(text("SELECT count(*) FROM tickets WHERE estado = 'reservado'")) == 1


def test_una_reserva_cancelada_tambien_impide_reemplazar(con_inventario, db_session):
    reserva = reservar(con_inventario, asientos=["A-1"]).json()
    assert con_inventario.delete(f"/ventas/reservas/{reserva['id']}", headers=CLIENTE).status_code == 204
    corregido = inventario()
    corregido["zonas"][1]["precio"] = "1200.00"

    assert con_inventario.post("/internal/inventario", json=corregido).status_code == 409


@pytest.mark.parametrize("precio", ["1200.001", "gratis", "-1", "123456789.00"])
def test_inventario_con_precio_invalido_responde_422(client, precio):
    cuerpo = inventario()
    cuerpo["zonas"][1]["precio"] = precio
    assert client.post("/internal/inventario", json=cuerpo).status_code == 422


def test_inventario_con_fecha_sin_zona_horaria_responde_422(client):
    r = client.post("/internal/inventario", json={**inventario(), "fecha_inicio": "2026-12-20T21:00:00"})
    assert r.status_code == 422


def test_el_rechazo_de_un_inventario_distinto_queda_en_el_log(con_inventario, caplog):
    reservar(con_inventario, asientos=["A-1"])
    corregido = inventario()
    corregido["zonas"][1]["precio"] = "1200.00"

    with caplog.at_level("WARNING"):
        con_inventario.post("/internal/inventario", json=corregido)

    assert any("inventario" in m.getMessage() and str(EVENTO) in m.getMessage() for m in caplog.records)
