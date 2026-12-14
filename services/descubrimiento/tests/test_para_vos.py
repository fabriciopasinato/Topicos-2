"""«Para vos» por la API: vistas, busquedas, historial, recomendaciones y cache
(contra Weaviate y PostgreSQL de test, con el embedder falso)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.sync import Sincronizador
from tests.conftest import crear_servicios_de_test
from tests.falsos import ahora

pytestmark = pytest.mark.weaviate

CLIENTE = {"X-User-Id": "20", "X-User-Role": "cliente"}
OTRO = {"X-User-Id": "21", "X-User-Role": "cliente"}
OWNER = {"X-User-Id": "10", "X-User-Role": "event_owner"}


@pytest.fixture
def sinc(indice, embedder, fuentes, cache, estado, senales):
    return Sincronizador(indice, embedder, fuentes, cache, estado, margen_s=30, lote=50, senales=senales)


@pytest.fixture
def armar(indice, embedder, cache, estado, sinc):
    clientes = []

    def _armar(senales, cache_=None):
        s = crear_servicios_de_test(indice, embedder, cache_ or cache, estado, sinc, None, "ninguno", senales)
        cliente = TestClient(create_app(servicios=s, sincronizar=False))
        cliente.__enter__()
        clientes.append(cliente)
        return cliente
    yield _armar
    for c in clientes:
        c.__exit__(None, None, None)


@pytest.fixture
def api(armar, senales):
    return armar(senales)


def _rock_y_otros(fuentes):
    fuentes.evento(1, nombre="Rock en el Estadio", generos=["rock"], descripcion="recital de rock con guitarras")
    fuentes.evento(2, nombre="Noche de Rock", generos=["rock"], descripcion="rock con guitarras y bandas")
    fuentes.evento(3, nombre="Esperando la carroza", tipo="teatro", generos=["comedia"], descripcion="obra clasica")
    fuentes.evento(4, nombre="Estudiantes vs Gimnasia", tipo="deporte", generos=["futbol"], descripcion="clasico")


def _ver(api, evento_id, headers=CLIENTE):
    r = api.post("/descubrimiento/vistas", json={"evento_id": evento_id}, headers=headers)
    assert r.status_code == 204, r.text


def _para_vos(api, headers=CLIENTE):
    r = api.get("/descubrimiento/para-vos", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _ids(respuesta):
    return [e["evento_id"] for e in respuesta["eventos"]]


def _historial(api, headers=CLIENTE):
    r = api.get("/descubrimiento/historial", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


# --- 3.2 Vistas -------------------------------------------------------------------------------

def test_vistas_repetidas_suman_veces(api, fuentes, sinc):
    fuentes.evento(1, nombre="Rock en el Estadio", generos=["rock"])
    sinc.ciclo()
    for _ in range(3):
        _ver(api, 1)
    h = _historial(api)
    assert h["vistas"] == 1
    assert (h["ultimas_vistas"][0]["evento_id"], h["ultimas_vistas"][0]["nombre"], h["ultimas_vistas"][0]["veces"]) == (
        1, "Rock en el Estadio", 3)


def test_owner_sin_sesion_o_evento_no_publicado_no_guardan_nada(api, fuentes, sinc):
    fuentes.evento(1)
    fuentes.evento(2, estado="borrador")
    sinc.ciclo()
    _ver(api, 1, headers=OWNER)
    assert api.post("/descubrimiento/vistas", json={"evento_id": 1}).status_code == 204
    _ver(api, 2)
    _ver(api, 999)
    assert _historial(api)["vistas"] == 0
    assert _historial(api, OWNER)["vistas"] == 0


def test_vista_con_la_base_caida_responde_204(armar, senales_caidas, fuentes, sinc):
    fuentes.evento(1)
    sinc.ciclo()
    _ver(armar(senales_caidas), 1)


def test_vista_con_cuerpo_invalido_responde_422(api):
    assert api.post("/descubrimiento/vistas", json={"evento_id": 0}, headers=CLIENTE).status_code == 422


# --- 3.3 Busquedas ------------------------------------------------------------------------------

@pytest.fixture
def con_catalogo(fuentes, sinc):
    fuentes.evento(1, nombre="Rock en el Estadio", generos=["rock"], localidad="La Plata")
    sinc.ciclo()


def test_busqueda_con_filtros_se_guarda_sin_el_texto(api, senales, con_catalogo):
    assert api.get("/descubrimiento/buscar", params={"q": "rock en la plata"}, headers=CLIENTE).status_code == 200
    [b] = _historial(api)["ultimas_busquedas"]
    assert (b["generos"], b["localidad"]) == (["rock"], "La Plata")
    assert set(b) == {"tipos", "generos", "localidad", "creada_at"}
    # Ninguna columna guarda texto libre.
    from sqlalchemy import inspect
    with senales._sesiones() as s:
        columnas = {c["name"] for c in inspect(s.connection()).get_columns("busquedas")}
    assert columnas == {"id", "user_id", "tipos", "generos", "localidad", "creada_at"}


def test_sin_sesion_con_filtros_explicitos_o_sin_filtros_no_se_guarda(api, con_catalogo):
    sin_sesion = api.get("/descubrimiento/buscar", params={"q": "rock en la plata"})
    con_sesion = api.get("/descubrimiento/buscar", params={"q": "rock en la plata"}, headers=CLIENTE)
    assert sin_sesion.json()["resultados"] == con_sesion.json()["resultados"]
    api.get("/descubrimiento/buscar", params={"q": "rock", "interpretar": "false", "generos": "rock"}, headers=OTRO)
    api.get("/descubrimiento/buscar", params={"q": "algo lindo"}, headers=OTRO)
    api.get("/descubrimiento/buscar", params={"q": "rock"}, headers=OWNER)
    assert _historial(api, OTRO)["busquedas"] == 0
    assert _historial(api, OWNER)["busquedas"] == 0


def test_busqueda_con_la_base_caida_responde_igual(armar, senales, senales_caidas, con_catalogo):
    normal = armar(senales).get("/descubrimiento/buscar", params={"q": "rock en la plata"}, headers=OTRO)
    caida = armar(senales_caidas).get("/descubrimiento/buscar", params={"q": "rock en la plata"}, headers=CLIENTE)
    assert caida.status_code == 200
    assert caida.json()["resultados"] == normal.json()["resultados"]


# --- 3.4 Historial ----------------------------------------------------------------------------

def test_historial_con_conteos_y_ultimas_vistas(api, fuentes, sinc, con_catalogo):
    for i in range(2, 6):
        fuentes.evento(i, nombre=f"Evento {i}")
    sinc.ciclo()
    for i in range(2, 6):
        _ver(api, i)
    for q in ("rock", "rock en la plata"):
        api.get("/descubrimiento/buscar", params={"q": q}, headers=CLIENTE)
    h = _historial(api)
    assert (h["vistas"], h["busquedas"]) == (4, 2)
    assert {v["evento_id"] for v in h["ultimas_vistas"]} == {2, 3, 4, 5}


def test_borrar_el_historial_vacia_y_las_compras_anteriores_dejan_de_pesar(api, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.compra(20, 1, 2, instante=ahora() - timedelta(days=1))
    sinc.ciclo()
    _ver(api, 3)
    assert _para_vos(api)["personalizado"] is True

    assert api.delete("/descubrimiento/historial", headers=CLIENTE).status_code == 204
    h = _historial(api)
    assert (h["vistas"], h["busquedas"], h["ultimas_vistas"]) == (0, 0, [])
    assert _para_vos(api) == {"personalizado": False, "eventos": []}

    # Una vista posterior al borrado vuelve a contar, y lo comprado sigue sin recomendarse.
    _ver(api, 2)
    despues = _para_vos(api)
    assert despues["personalizado"] is True
    assert 1 not in _ids(despues) and 2 not in _ids(despues)
    assert all(e["motivo"] == "Porque viste Noche de Rock" for e in despues["eventos"])


def test_cada_cliente_ve_y_borra_solo_lo_suyo(api, fuentes, sinc):
    fuentes.evento(1)
    sinc.ciclo()
    _ver(api, 1, CLIENTE)
    _ver(api, 1, OTRO)
    api.delete("/descubrimiento/historial", headers=OTRO)
    assert _historial(api, CLIENTE)["vistas"] == 1
    assert _historial(api, OTRO)["vistas"] == 0


def test_historial_y_para_vos_sin_sesion_responden_401(api):
    assert api.get("/descubrimiento/historial").status_code == 401
    assert api.delete("/descubrimiento/historial").status_code == 401
    assert api.get("/descubrimiento/para-vos").status_code == 401


def test_historial_y_para_vos_con_la_base_caida_responden_503(armar, senales_caidas):
    api = armar(senales_caidas)
    assert api.get("/descubrimiento/historial", headers=CLIENTE).status_code == 503
    assert api.delete("/descubrimiento/historial", headers=CLIENTE).status_code == 503
    assert api.get("/descubrimiento/para-vos", headers=CLIENTE).status_code == 503


# --- 4.2 Recomendaciones -------------------------------------------------------------------------

def test_cliente_que_compro_rock(api, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.compra(20, 1, 2)
    sinc.ciclo()
    respuesta = _para_vos(api)
    ids = _ids(respuesta)
    assert respuesta["personalizado"] is True
    assert ids[0] == 2 and 1 not in ids
    assert respuesta["eventos"][0]["motivo"] == "Porque compraste entradas para Rock en el Estadio"
    assert {"nombre", "fecha", "generos", "estado_venta", "motivo"} <= set(respuesta["eventos"][0])


def test_agotados_y_ya_empezados_no_se_recomiendan(api, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.evento(5, nombre="Rock Agotado", generos=["rock"], descripcion="recital de rock con guitarras")
    fuentes.evento(6, nombre="Rock que ya empezo", generos=["rock"], descripcion="recital de rock con guitarras",
                   fecha=ahora() - timedelta(hours=1))
    fuentes.estado_venta(5, "agotado")
    fuentes.compra(20, 1, 1)
    sinc.ciclo()
    ids = _ids(_para_vos(api))
    assert 5 not in ids and 6 not in ids
    assert 2 in ids


def test_compra_pesa_mas_que_vista(api, fuentes, sinc):
    fuentes.evento(1, nombre="Noche de Cumbia Platense", generos=["cumbia"], descripcion="cumbia bailable")
    fuentes.evento(2, nombre="Cumbia en el Club", generos=["cumbia"], descripcion="cumbia bailable toda la noche")
    fuentes.evento(3, nombre="La Nona", tipo="teatro", generos=["drama"], descripcion="obra de teatro drama")
    fuentes.evento(4, nombre="Teatro en el Sur", tipo="teatro", generos=["drama"], descripcion="obra de teatro drama")
    fuentes.compra(20, 1, 1, instante=ahora() - timedelta(days=2))
    sinc.ciclo()
    _ver(api, 3)
    ids = _ids(_para_vos(api))
    assert ids.index(2) < ids.index(4)


def test_motivo_por_compra_y_por_busquedas(api, fuentes, sinc):
    fuentes.evento(1, nombre="Noche de Cumbia Platense", generos=["cumbia"], descripcion="cumbia bailable")
    fuentes.evento(2, nombre="Cumbia en el Club", generos=["cumbia"], descripcion="cumbia bailable")
    fuentes.evento(3, nombre="Jazz en el Sotano", generos=["jazz"], descripcion="trio de jazz")
    fuentes.compra(20, 1, 1)
    sinc.ciclo()
    eventos = {e["evento_id"]: e["motivo"] for e in _para_vos(api)["eventos"]}
    assert eventos[2] == "Porque compraste entradas para Noche de Cumbia Platense"

    for _ in range(3):
        api.get("/descubrimiento/buscar", params={"q": "jazz"}, headers=OTRO)
    eventos = {e["evento_id"]: e["motivo"] for e in _para_vos(api, OTRO)["eventos"]}
    assert eventos[3] == "Por tus búsquedas de Jazz"


def test_cliente_nuevo_y_roles_que_no_son_cliente(api, fuentes, sinc):
    fuentes.evento(1)
    sinc.ciclo()
    assert _para_vos(api) == {"personalizado": False, "eventos": []}
    _ver(api, 1, OWNER)
    assert _para_vos(api, OWNER) == {"personalizado": False, "eventos": []}


def test_no_mas_de_dos_por_motivo(api, fuentes, sinc):
    fuentes.evento(1, nombre="Rock Uno", generos=["rock"], descripcion="rock guitarras")
    for i in range(2, 7):
        fuentes.evento(i, nombre=f"Rock {i}", generos=["rock"], descripcion="rock guitarras")
    sinc.ciclo()
    _ver(api, 1)
    respuesta = _para_vos(api)
    assert len(respuesta["eventos"]) == 2
    assert {e["motivo"] for e in respuesta["eventos"]} == {"Porque viste Rock Uno"}


def test_ventas_caido_recomienda_con_lo_guardado(api, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.compra(20, 1, 1)
    sinc.ciclo()
    fuentes.ventas_caido = True
    sinc.ciclo()
    assert 2 in _ids(_para_vos(api))


def test_indice_caido_responde_503(api, indice, monkeypatch, fuentes, sinc):
    fuentes.evento(1)
    sinc.ciclo()
    _ver(api, 1)

    def caido(*_a, **_k):
        raise ConnectionError("weaviate")

    monkeypatch.setattr(indice, "con_vectores", caido)
    assert api.get("/descubrimiento/para-vos", headers=CLIENTE).status_code == 503


# --- 4.3 Cache -------------------------------------------------------------------------------

def test_una_vista_nueva_cambia_la_proxima_respuesta(api, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.evento(5, nombre="Otra comedia", tipo="teatro", generos=["comedia"], descripcion="obra clasica comedia")
    sinc.ciclo()
    _ver(api, 1)
    antes = _para_vos(api)
    _ver(api, 3)
    despues = _para_vos(api)
    assert "Porque viste Esperando la carroza" not in {e["motivo"] for e in antes["eventos"]}
    assert "Porque viste Esperando la carroza" in {e["motivo"] for e in despues["eventos"]}


def test_un_recomendado_que_se_agota_sale_en_el_ciclo_siguiente(api, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.compra(20, 1, 1)
    sinc.ciclo()
    assert 2 in _ids(_para_vos(api))
    fuentes.estado_venta(2, "agotado")
    sinc.ciclo()
    assert 2 not in _ids(_para_vos(api))


def test_la_respuesta_se_guarda_en_cache(api, fuentes, sinc, indice, monkeypatch):
    _rock_y_otros(fuentes)
    fuentes.compra(20, 1, 1)
    sinc.ciclo()
    primera = _para_vos(api)
    monkeypatch.setattr(indice, "cercanos", lambda *a, **k: pytest.fail("no deberia recalcular"))
    assert _para_vos(api) == primera


def test_redis_caido_responde_sin_cache(armar, senales, cache_caida, fuentes, sinc):
    _rock_y_otros(fuentes)
    fuentes.compra(20, 1, 1)
    sinc.ciclo()
    assert 2 in _ids(_para_vos(armar(senales, cache_=cache_caida)))
