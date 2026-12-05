"""4.2 Proxy por prefijo, 404, /internal no expuesto, 503 y CORS."""

import pytest

from tests.conftest import filas_bitacora, solicitud_cruda, token


def test_reenvia_a_eventos_con_la_ruta_del_servicio(client, servicios):
    r = client.get("/api/eventos", params={"q": "rock"})
    assert r.status_code == 200
    assert r.json()["servicio"] == "eventos"
    assert r.json()["ruta"] == "/eventos"
    assert r.json()["query"] == "q=rock"


def test_reenvia_subrutas_a_cada_servicio(client):
    assert client.post("/api/auth/login", json={}).json()["ruta"] == "/auth/login"
    r = client.get("/api/ventas/compras", headers={"Authorization": f"Bearer {token()}"})
    assert r.json() == r.json() | {"servicio": "ventas", "ruta": "/ventas/compras"}


def test_prefijo_desconocido_responde_404_sin_llamar_servicios(client, servicios):
    r = client.get("/api/pagos/algo", headers={"Authorization": f"Bearer {token()}"})
    assert r.status_code == 404
    assert servicios.llamadas == []


def test_rutas_internas_no_son_alcanzables(client, servicios):
    assert client.post("/internal/inventario", json={}).status_code == 404
    assert client.post("/api/internal/inventario", json={},
                       headers={"Authorization": f"Bearer {token()}"}).status_code == 404
    assert client.put("/internal/eventos/1", json={}).status_code == 404
    assert client.put("/api/internal/eventos/1", json={},
                      headers={"Authorization": f"Bearer {token()}"}).status_code == 404
    assert servicios.llamadas == []


RUTAS_CON_SEGMENTOS_DE_PUNTO = [
    ("PUT", "/api/ventas/../internal/eventos/2"),
    ("POST", "/api/ventas/../internal/inventario"),
    ("POST", "/api/ventas/%2e%2e/internal/inventario"),
    ("PUT", "/api/ventas/%2E%2E/internal/eventos/2"),
    ("POST", "/api/ventas/..%2finternal/inventario"),
    ("GET", "/api/ventas/./compras"),
    ("GET", "/api/ventas/%2e/compras"),
    ("GET", "/api/eventos/x/../../ventas/compras"),
]


@pytest.mark.parametrize("metodo,ruta", RUTAS_CON_SEGMENTOS_DE_PUNTO)
def test_rutas_con_segmentos_de_punto_responden_404_sin_llamar_servicios(client, servicios, metodo, ruta):
    status, cuerpo = solicitud_cruda(client, metodo, ruta, token=token())
    assert [str(llamada.url) for llamada in servicios.llamadas] == []
    assert status == 404
    assert b"ruta inexistente" in cuerpo


def test_ruta_con_segmentos_de_punto_queda_en_la_bitacora(client, engine_sync):
    solicitud_cruda(client, "PUT", "/api/ventas/../internal/eventos/2", token=token(sub="42"))
    [fila] = filas_bitacora(engine_sync)
    assert fila["ruta"] == "/api/ventas/../internal/eventos/2"
    assert fila["user_id"] == "42"
    assert fila["status"] == 404


def test_doble_codificacion_no_sale_del_prefijo_del_servicio(client, servicios):
    """httpx no decodifica %2e al normalizar: el servicio recibe %2e%2e literal."""
    solicitud_cruda(client, "POST", "/api/ventas/%252e%252e/internal/inventario", token=token())
    [llamada] = servicios.llamadas
    assert llamada.url.raw_path.startswith(b"/ventas/")


def test_servicio_caido_responde_503(client, servicios):
    servicios.caidos.add("eventos")
    assert client.get("/api/eventos").status_code == 503


def test_no_reenvia_el_token_a_los_servicios(client):
    r = client.get("/api/eventos", headers={"Authorization": f"Bearer {token()}"})
    assert r.json()["authorization"] is None


def test_cors_permite_el_origen_del_frontend(crear_gateway):
    client = crear_gateway(cors_origins="http://localhost:3000")
    r = client.options(
        "/api/eventos",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


ORIGEN = {"Origin": "http://localhost:3000"}


def test_los_401_del_gateway_llevan_headers_cors(crear_gateway):
    """Si no los llevan, el navegador bloquea la respuesta y el frontend no
    puede renovar el token ni mostrar el motivo."""
    client = crear_gateway(cors_origins="http://localhost:3000")
    r = client.get("/api/ventas/compras", headers={**ORIGEN, "Authorization": f"Bearer {token(minutos=-1)}"})
    assert r.status_code == 401
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_en_respuesta_401(crear_gateway):
    client = crear_gateway(cors_origins="http://localhost:3000")
    r = client.get(
        "/api/eventos",
        headers={"Origin": "http://localhost:3000", "Authorization": "Bearer invalido"},
    )
    assert r.status_code == 401
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_los_429_llevan_cors_y_exponen_retry_after(crear_gateway):
    client = crear_gateway(cors_origins="http://localhost:3000", rate_limit_auth=1)
    client.post("/api/auth/login", json={}, headers=ORIGEN)
    r = client.post("/api/auth/login", json={}, headers=ORIGEN)
    assert r.status_code == 429
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "retry-after" in r.headers["access-control-expose-headers"].lower()


def test_cors_en_respuesta_429(crear_gateway):
    client = crear_gateway(cors_origins="http://localhost:3000", rate_limit_general=1)
    assert client.get("/api/eventos", headers={"Origin": "http://localhost:3000"}).status_code == 200
    r = client.get("/api/eventos", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 429
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "Retry-After" in r.headers.get("access-control-expose-headers", "")
