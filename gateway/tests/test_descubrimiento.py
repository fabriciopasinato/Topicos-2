"""Prefijo /api/descubrimiento: ruteo, rutas publicas y grupo de rate limit `busqueda`."""

import time

import pytest

from app import rate_limit
from tests.conftest import solicitud_cruda, token


@pytest.fixture(autouse=True)
def ventana_fija(monkeypatch):
    ahora_fijo = (int(time.time()) // 60 + 1) * 60 + 10
    original = rate_limit.consumir

    async def consumir_en_ventana(redis, grupo, ip, limite, ahora=None):
        return await original(redis, grupo, ip, limite, ahora_fijo if ahora is None else ahora)

    monkeypatch.setattr(rate_limit, "consumir", consumir_en_ventana)


def test_reenvia_la_busqueda_a_descubrimiento_sin_token(client, servicios):
    r = client.get("/api/descubrimiento/buscar", params={"q": "cumbia hoy"})
    assert r.status_code == 200
    [llamada] = servicios.llamadas
    assert llamada.url.host == "descubrimiento"
    assert llamada.url.path == "/descubrimiento/buscar"
    assert llamada.url.params["q"] == "cumbia hoy"
    assert r.json()["x_user_id"] is None


def test_relacionados_son_publicos(client, servicios):
    r = client.get("/api/descubrimiento/eventos/7/relacionados")
    assert r.status_code == 200
    assert servicios.llamadas[0].url.path == "/descubrimiento/eventos/7/relacionados"


def test_otras_rutas_de_descubrimiento_exigen_token(client, servicios):
    assert client.post("/api/descubrimiento/buscar", json={}).status_code == 401
    assert client.get("/api/descubrimiento/reindexar").status_code == 401
    assert servicios.llamadas == []


@pytest.mark.parametrize(("metodo", "ruta"), [
    ("GET", "/api/descubrimiento/para-vos"),
    ("POST", "/api/descubrimiento/vistas"),
    ("GET", "/api/descubrimiento/historial"),
    ("DELETE", "/api/descubrimiento/historial"),
])
def test_para_vos_vistas_e_historial_exigen_token(client, servicios, metodo, ruta):
    assert client.request(metodo, ruta, json={"evento_id": 1}).status_code == 401
    assert servicios.llamadas == []


@pytest.mark.parametrize(("metodo", "ruta"), [
    ("GET", "/api/descubrimiento/para-vos"),
    ("POST", "/api/descubrimiento/vistas"),
    ("GET", "/api/descubrimiento/historial"),
    ("DELETE", "/api/descubrimiento/historial"),
])
def test_para_vos_vistas_e_historial_llegan_con_la_identidad(client, servicios, metodo, ruta):
    r = client.request(metodo, ruta, json={"evento_id": 1},
                       headers={"Authorization": f"Bearer {token('20', 'cliente')}"})
    assert r.status_code == 200
    [llamada] = servicios.llamadas
    assert llamada.url.path == ruta.removeprefix("/api")
    assert (r.json()["x_user_id"], r.json()["x_user_role"]) == ("20", "cliente")


def test_un_id_de_cliente_en_los_headers_no_pisa_el_del_token(client, servicios):
    r = client.get("/api/descubrimiento/historial", headers={
        "Authorization": f"Bearer {token('20', 'cliente')}", "X-User-Id": "99", "X-User-Role": "administrador"})
    assert (r.json()["x_user_id"], r.json()["x_user_role"]) == ("20", "cliente")


def test_la_busqueda_con_sesion_llega_con_la_identidad(client, servicios):
    r = client.get("/api/descubrimiento/buscar", params={"q": "rock"},
                   headers={"Authorization": f"Bearer {token('20', 'cliente')}"})
    assert r.json()["x_user_id"] == "20"


def test_descubrimiento_caido_responde_503(client, servicios):
    servicios.caidos.add("descubrimiento")
    assert client.get("/api/descubrimiento/buscar", params={"q": "rock"}).status_code == 503


def test_limite_propio_de_la_busqueda(crear_gateway, servicios):
    client = crear_gateway(rate_limit_busqueda=3)
    for _ in range(3):
        assert client.get("/api/descubrimiento/buscar", params={"q": "rock"}).status_code == 200
    r = client.get("/api/descubrimiento/buscar", params={"q": "rock"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert len(servicios.llamadas) == 3
    # Los relacionados y la cartelera siguen dentro del limite general.
    assert client.get("/api/descubrimiento/eventos/7/relacionados").status_code == 200
    assert client.get("/api/eventos").status_code == 200


def test_limite_de_busqueda_por_defecto_es_30(client):
    for _ in range(30):
        assert client.get("/api/descubrimiento/buscar", params={"q": "rock"}).status_code == 200
    assert client.get("/api/descubrimiento/buscar", params={"q": "rock"}).status_code == 429


@pytest.mark.parametrize("ruta", [
    "/internal/indice",
    "/internal/estado-venta",
    "/internal/compras",
    "/api/internal/indice",
    "/api/internal/compras",
    "/api/ventas/../internal/compras",
    "/api/ventas/%2e%2e/internal/compras",
    "/api/eventos/../internal/indice",
    "/api/ventas/../internal/estado-venta",
    "/api/descubrimiento/../internal/indice",
])
def test_los_feeds_internos_no_son_alcanzables(client, servicios, ruta):
    status, _ = solicitud_cruda(client, "GET", ruta, token=token())
    assert status == 404
    assert servicios.llamadas == []


def test_internal_bajo_el_prefijo_queda_dentro_de_descubrimiento(client, servicios):
    """/api/descubrimiento/internal/x llega como /descubrimiento/internal/x, nunca a /internal/x."""
    solicitud_cruda(client, "GET", "/api/descubrimiento/internal/indice", token=token())
    assert servicios.llamadas[0].url.path == "/descubrimiento/internal/indice"


def test_internal_bajo_el_prefijo_de_ventas_no_llega_al_feed_de_compras(client, servicios):
    """/api/ventas/internal/compras llega como /ventas/internal/compras (que no existe),
    nunca al feed /internal/compras."""
    solicitud_cruda(client, "GET", "/api/ventas/internal/compras", token=token())
    assert servicios.llamadas[0].url.path == "/ventas/internal/compras"


def test_timeout_propio_para_descubrimiento(crear_gateway, servicios):
    """La busqueda puede esperar al LLM: el gateway espera mas que al resto."""
    client = crear_gateway(proxy_timeout_descubrimiento_segundos=20, proxy_timeout_segundos=5)
    client.get("/api/descubrimiento/buscar", params={"q": "rock"})
    client.get("/api/eventos")
    busqueda, cartelera = servicios.llamadas
    assert busqueda.extensions["timeout"]["read"] == 20
    assert cartelera.extensions["timeout"]["read"] == 5
