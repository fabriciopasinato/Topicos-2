"""Generos por categoria y localidad de los recintos."""

import pytest
from sqlalchemy import text

from tests.helpers import datos_evento, datos_recinto

OWNER = {"X-User-Id": "10", "X-User-Role": "event_owner"}


@pytest.fixture
def recinto(client):
    return client.post("/eventos/recintos", json=datos_recinto(), headers=OWNER).json()


def _crear(client, recinto_id: int, **cambios):
    return client.post("/eventos", json=datos_evento(recinto_id, **cambios), headers=OWNER)


# --- Catalogo ---------------------------------------------------------------------

def test_catalogo_de_generos_con_sus_categorias(client):
    r = client.get("/eventos/generos")
    assert r.status_code == 200
    generos = {g["codigo"]: g for g in r.json()}
    for codigo in ("cumbia", "rock", "pop"):
        assert set(generos[codigo]["tipos"]) == {"recital", "festival"}
    for codigo in ("drama", "comedia", "stand-up"):
        assert generos[codigo]["tipos"] == ["teatro"]
    assert generos["futbol"] == {"codigo": "futbol", "nombre": "Fútbol", "tipos": ["deporte"]}


def test_generos_de_una_categoria(client):
    r = client.get("/eventos/generos", params={"tipo": "teatro"})
    assert r.status_code == 200
    assert {g["codigo"] for g in r.json()} == {"drama", "comedia", "musical", "infantil", "stand-up", "danza"}


def test_la_categoria_otro_admite_todos_los_generos(client):
    todos = client.get("/eventos/generos").json()
    assert len(client.get("/eventos/generos", params={"tipo": "otro"}).json()) == len(todos)


def test_generos_de_una_categoria_inexistente(client):
    assert client.get("/eventos/generos", params={"tipo": "circo"}).status_code == 422


# --- Alta y edicion con generos -------------------------------------------------------

def test_alta_con_generos(client, recinto):
    r = _crear(client, recinto["id"], tipo="recital", generos=["rock", "pop"])
    assert r.status_code == 201
    assert {g["codigo"] for g in r.json()["generos"]} == {"rock", "pop"}

    detalle = client.get(f"/eventos/{r.json()['id']}", headers=OWNER).json()
    assert {g["nombre"] for g in detalle["generos"]} == {"Rock", "Pop"}


def test_cartelera_muestra_generos_y_localidad(client, recinto, db_session):
    evento = _crear(client, recinto["id"], generos=["cumbia"]).json()
    db_session.execute(text("UPDATE eventos SET estado = 'publicado' WHERE id = :e"), {"e": evento["id"]})
    db_session.expire_all()
    [item] = [e for e in client.get("/eventos").json() if e["id"] == evento["id"]]
    assert [g["codigo"] for g in item["generos"]] == ["cumbia"]
    assert (item["recinto"]["localidad"], item["recinto"]["provincia"]) == ("La Plata", "Buenos Aires")


def test_genero_inexistente(client, recinto):
    r = _crear(client, recinto["id"], generos=["reggaeton-andino"])
    assert r.status_code == 422
    assert "no existe" in r.json()["detail"]


def test_genero_que_no_corresponde_a_la_categoria(client, recinto, db_session):
    antes = db_session.scalar(text("SELECT count(*) FROM eventos"))
    r = _crear(client, recinto["id"], tipo="recital", generos=["futbol"])
    assert r.status_code == 422
    assert "no corresponde a la categoria" in r.json()["detail"]
    assert db_session.scalar(text("SELECT count(*) FROM eventos")) == antes


def test_la_categoria_otro_acepta_cualquier_genero(client, recinto):
    r = _crear(client, recinto["id"], tipo="otro", generos=["futbol", "rock"])
    assert r.status_code == 201


def test_mas_de_5_generos(client, recinto):
    r = _crear(client, recinto["id"], tipo="otro", generos=["rock", "pop", "jazz", "tango", "trap", "cumbia"])
    assert r.status_code == 422


def test_generos_repetidos(client, recinto):
    assert _crear(client, recinto["id"], generos=["rock", "rock"]).status_code == 422


def test_cambio_de_categoria_con_generos_incompatibles(client, recinto):
    evento = _crear(client, recinto["id"], tipo="recital", generos=["rock"]).json()
    r = client.patch(f"/eventos/{evento['id']}", json={"tipo": "teatro"}, headers=OWNER)
    assert r.status_code == 422
    detalle = client.get(f"/eventos/{evento['id']}", headers=OWNER).json()
    assert detalle["tipo"] == "recital"
    assert [g["codigo"] for g in detalle["generos"]] == ["rock"]


def test_cambio_de_categoria_y_generos_juntos(client, recinto):
    evento = _crear(client, recinto["id"], tipo="recital", generos=["rock"]).json()
    r = client.patch(f"/eventos/{evento['id']}", json={"tipo": "teatro", "generos": ["comedia"]}, headers=OWNER)
    assert r.status_code == 200
    assert (r.json()["tipo"], [g["codigo"] for g in r.json()["generos"]]) == ("teatro", ["comedia"])


def test_cambio_de_generos_de_un_evento_publicado(client, recinto, db_session):
    evento = _crear(client, recinto["id"], generos=["rock"]).json()
    db_session.execute(text("UPDATE eventos SET estado = 'publicado' WHERE id = :e"), {"e": evento["id"]})
    r = client.patch(f"/eventos/{evento['id']}", json={"generos": ["pop", "jazz"]}, headers=OWNER)
    assert r.status_code == 200
    assert {g["codigo"] for g in r.json()["generos"]} == {"pop", "jazz"}


def _envejecer(db_session, evento_id: int) -> None:
    """Deja `actualizado_at` en el pasado. El trigger lo pisaria: se apaga dentro de la transaccion del test."""
    db_session.execute(text("ALTER TABLE eventos DISABLE TRIGGER tr_eventos_actualizado_at"))
    db_session.execute(
        text("UPDATE eventos SET actualizado_at = now() - interval '1 day' WHERE id = :e"), {"e": evento_id}
    )
    db_session.execute(text("ALTER TABLE eventos ENABLE TRIGGER tr_eventos_actualizado_at"))
    db_session.expire_all()


def _actualizado_reciente(db_session, evento_id: int) -> bool:
    return db_session.scalar(
        text("SELECT actualizado_at > now() - interval '1 hour' FROM eventos WHERE id = :e"), {"e": evento_id}
    )


@pytest.mark.parametrize("cambios", [{"generos": ["pop"]}, {"participantes": ["Ciro"]}])
def test_cambio_de_tablas_asociadas_mueve_actualizado_at(client, recinto, db_session, cambios):
    evento = _crear(client, recinto["id"], generos=["rock"]).json()
    _envejecer(db_session, evento["id"])
    assert not _actualizado_reciente(db_session, evento["id"])

    assert client.patch(f"/eventos/{evento['id']}", json=cambios, headers=OWNER).status_code == 200
    assert _actualizado_reciente(db_session, evento["id"])


# --- Recintos ---------------------------------------------------------------------

def test_alta_de_recinto_con_localidad(client):
    r = client.post("/eventos/recintos", json=datos_recinto(
        "Anfiteatro Laguna Azul", localidad="  La   Plata ", provincia="Buenos Aires"), headers=OWNER)
    assert r.status_code == 201
    assert (r.json()["localidad"], r.json()["provincia"]) == ("La Plata", "Buenos Aires")


@pytest.mark.parametrize("cambios", [{"localidad": ""}, {"localidad": "   "}, {"provincia": "Narnia"}])
def test_recinto_sin_localidad_o_con_provincia_invalida(client, cambios):
    r = client.post("/eventos/recintos", json=datos_recinto(**cambios), headers=OWNER)
    assert r.status_code == 422


def test_recinto_sin_provincia(client):
    datos = datos_recinto()
    del datos["provincia"]
    assert client.post("/eventos/recintos", json=datos, headers=OWNER).status_code == 422


def test_recinto_viejo_sin_localidad(client, db_session):
    recinto_id = db_session.scalar(text("INSERT INTO recintos (nombre, direccion) VALUES ('Viejo', '') RETURNING id"))
    evento = _crear(client, recinto_id).json()
    r = client.get(f"/eventos/{evento['id']}", headers=OWNER)
    assert r.status_code == 200
    assert (r.json()["recinto"]["localidad"], r.json()["recinto"]["provincia"]) == (None, None)
