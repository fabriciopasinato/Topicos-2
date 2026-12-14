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


RUTAS_NO_PERMITIDAS = [
    ("PUT", "/api/ventas/../internal/eventos/2"),
    ("POST", "/api/ventas/%2e%2e/internal/inventario"),
    ("PUT", "/api/ventas/%2E%2e/internal/eventos/2"),
    ("POST", "/api/ventas/.%2e/internal/inventario"),
    ("POST", "/api/ventas/..%2finternal/inventario"),
    ("POST", "/api/ventas/ventas%2f..%2f..%2finternal/inventario"),
    ("PUT", "/api/ventas//../internal/eventos/2"),
    ("PUT", "/api/ventas/../../internal/eventos/2"),
    ("PUT", "/api/ventas/%3F/../internal/eventos/2"),
    ("PUT", "/api/ventas/%23/../internal/eventos/2"),
    ("GET", "/api/ventas/compras%3Fa=/../../internal/eventos/2"),
    ("GET", "/api/eventos/../ventas/compras"),
    ("GET", "/api/eventos/x/../../ventas/compras"),
    ("GET", "/api/ventas/./compras"),
    ("GET", "/api/ventas/%2e/compras"),
    ("PUT", "/api/ventas/..;/internal/eventos/2"),
    ("PUT", "/api/ventas/x/..;/internal/eventos/2"),
    ("PUT", "/api/ventas/..\\internal/eventos/2"),
    ("PUT", "/api/ventas/..%5cinternal/eventos/2"),
    ("PUT", "/api/ventas//internal/eventos/2"),
    ("POST", "/api/ventas/%252e%252e/internal/inventario"),
    ("PUT", "/api/ventas/\uff0e\uff0e/internal/eventos/2"),
    ("PUT", "/api/ventas/..%00/internal/eventos/2"),
    ("PUT", "/api/ventas/..%09/internal/eventos/2"),
    ("POST", "/api/auth/../auth/login"),
    ("GET", "/api/v%65ntas/compras"),
    ("GET", "/api/ventas/compras%2e"),
    ("GET", "/api/ventas/compras."),
    ("GET", "/api/ventas/compras;a=b"),
    ("GET", "/api/ventas/reservas/"),
]


@pytest.mark.parametrize("metodo,ruta", RUTAS_NO_PERMITIDAS)
def test_rutas_no_permitidas_responden_404_sin_llamar_servicios(client, servicios, metodo, ruta):
    status, cuerpo = solicitud_cruda(client, metodo, ruta, token=token())
    assert [str(llamada.url) for llamada in servicios.llamadas] == []
    assert status == 404
    assert b"ruta inexistente" in cuerpo


def test_salto_desde_el_prefijo_publico_sin_token_responde_404(client, servicios):
    """GET /api/eventos/* no exige token: el salto a ventas no puede usarlo."""
    status, cuerpo = solicitud_cruda(client, "GET", "/api/eventos/../ventas/compras")
    assert servicios.llamadas == []
    assert status == 404
    assert b"ruta inexistente" in cuerpo


def test_ruta_no_permitida_queda_en_la_bitacora(client, engine_sync):
    solicitud_cruda(client, "PUT", "/api/ventas/../internal/eventos/2", token=token(sub="42"))
    [fila] = filas_bitacora(engine_sync)
    assert fila["ruta"] == "/api/ventas/../internal/eventos/2"
    assert fila["user_id"] == "42"
    assert fila["status"] == 404


RUTAS_LEGITIMAS = [
    ("GET", "/api/eventos", "/eventos", []),
    ("GET", "/api/eventos/", "/eventos", []),
    ("GET", "/api/eventos?tipo=recital&q=rock", "/eventos", [("tipo", "recital"), ("q", "rock")]),
    ("GET", "/api/eventos/mios", "/eventos/mios", []),
    ("POST", "/api/eventos/3/sectores/4/zonas", "/eventos/3/sectores/4/zonas", []),
    ("DELETE", "/api/eventos/3/zonas/9", "/eventos/3/zonas/9", []),
    ("POST", "/api/auth/perfil/contrasenia", "/auth/perfil/contrasenia", []),
    ("POST", "/api/auth/event-owners", "/auth/event-owners", []),
    ("GET", "/api/auth/admin/usuarios?estado=x&pagina=1&tamanio=20", "/auth/admin/usuarios",
     [("estado", "x"), ("pagina", "1"), ("tamanio", "20")]),
    ("POST", "/api/auth/admin/usuarios/7/restablecer-contrasenia",
     "/auth/admin/usuarios/7/restablecer-contrasenia", []),
    ("GET", "/api/ventas/eventos/7/disponibilidad", "/ventas/eventos/7/disponibilidad", []),
    ("POST", "/api/ventas/reservas/55/pago", "/ventas/reservas/55/pago", []),
    ("DELETE", "/api/ventas/reservas/55", "/ventas/reservas/55", []),
    ("POST", "/api/ventas/devoluciones/5/aprobar", "/ventas/devoluciones/5/aprobar", []),
    ("GET", "/api/ventas/devoluciones?estado=pendiente", "/ventas/devoluciones", [("estado", "pendiente")]),
    ("GET", "/api/ventas/compras?r=../../x", "/ventas/compras", [("r", "../../x")]),
]


@pytest.mark.parametrize("metodo,ruta,destino,params", RUTAS_LEGITIMAS)
def test_rutas_legitimas_llegan_sin_cambios_al_servicio(client, servicios, metodo, ruta, destino, params):
    status, _ = solicitud_cruda(client, metodo, ruta, token=token())
    assert status == 200
    [llamada] = servicios.llamadas
    assert llamada.method == metodo
    assert llamada.url.raw_path.split(b"?")[0] == destino.encode()
    assert llamada.url.params.multi_items() == params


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


def test_codigos_de_acceso_exigen_token_y_se_reenvian_a_ventas(client, servicios):
    assert client.get("/api/ventas/compras/qr").status_code == 401
    assert servicios.llamadas == []
    r = client.get("/api/ventas/compras/qr", headers={"Authorization": f"Bearer {token(rol='cliente')}"})
    assert r.status_code == 200
    assert r.json() == r.json() | {"servicio": "ventas", "ruta": "/ventas/compras/qr"}
