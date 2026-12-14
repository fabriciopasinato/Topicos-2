"""API de descubrimiento: salud, busqueda, relacionados y cache (contra Weaviate de test)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.cache import ACIERTOS_INTERPRETACION, FALLOS_INTERPRETACION
from app.interpretacion import InterpretacionCruda
from app.main import create_app
from tests.conftest import ZONA, InterpreteFalso, crear_servicios_de_test

pytestmark = pytest.mark.weaviate

TZ = ZoneInfo(ZONA)
AHORA = datetime(2026, 12, 10, 15, 0, tzinfo=TZ)  # jueves


class Reloj:
    def __init__(self, instante=AHORA):
        self.instante = instante

    def __call__(self):
        return self.instante


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def armar(indice, embedder, cache, estado, sincronizador, reloj):
    """Devuelve una funcion que arma el cliente HTTP con el interprete pedido."""
    clientes = []

    def _armar(interprete=None, proveedor="ninguno", cache_=None, senales=None):
        s = crear_servicios_de_test(indice, embedder, cache_ or cache, estado, sincronizador, interprete, proveedor,
                                    senales)
        s.descubrimiento.reloj = reloj
        cliente = TestClient(create_app(servicios=s, sincronizar=False))
        cliente.__enter__()
        clientes.append(cliente)
        return cliente
    yield _armar
    for c in clientes:
        c.__exit__(None, None, None)


@pytest.fixture
def api(armar):
    return armar()


def hoy_a_las(hora: int, dias: int = 0) -> datetime:
    return (AHORA + timedelta(days=dias)).replace(hour=hora, minute=0)


@pytest.fixture
def cartelera(fuentes, sincronizador):
    fuentes.evento(1, nombre="La Delio Valdez", generos=["cumbia"], fecha=hoy_a_las(21),
                   descripcion="Orquesta de cumbia en vivo")
    fuentes.evento(2, nombre="Los Palmeras", generos=["cumbia"], fecha=hoy_a_las(22), localidad="Berisso")
    fuentes.evento(3, nombre="Esperando la carroza", tipo="teatro", generos=["comedia"], fecha=hoy_a_las(20, 2))
    fuentes.evento(4, nombre="Ya paso", generos=["cumbia"], fecha=hoy_a_las(10))  # antes de AHORA
    fuentes.evento(5, nombre="Damas Gratis", generos=["cumbia"], fecha=hoy_a_las(23))
    fuentes.evento(6, nombre="Estudiantes vs Gimnasia", tipo="deporte", generos=["futbol"], fecha=hoy_a_las(17, 3))
    fuentes.estado_venta(5, "agotado")
    fuentes.estado_venta(1, "ultimas")
    sincronizador.ciclo()
    return fuentes


def _buscar(api, **params):
    r = api.get("/descubrimiento/buscar", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _ids(respuesta):
    return [r["evento_id"] for r in respuesta["resultados"]]


# --- Salud ------------------------------------------------------------------------------

def test_health_ok(api, indice):
    r = api.get("/health")
    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["indice"], cuerpo["redis"]) == ("ok", "ok")
    assert cuerpo["llm"] == {"proveedor": "ninguno", "modelo": "", "estado": "no configurado"}
    assert cuerpo["embeddings"]["reindexar"] is False


def test_health_informa_modelo_de_embeddings_distinto(api, indice):
    indice.guardar_modelo_embeddings("otro-modelo")
    assert api.get("/health").json()["embeddings"] == {
        "modelo": "modelo-falso", "modelo_del_indice": "otro-modelo", "reindexar": True}


def test_health_con_llm_y_redis_caidos_sigue_en_200(armar, cache_caida):
    interprete = InterpreteFalso()
    interprete.cliente.disponible = lambda: False
    api = armar(interprete, "local", cache_=cache_caida)
    r = api.get("/health")
    assert r.status_code == 200
    assert (r.json()["redis"], r.json()["llm"]["estado"]) == ("no responde", "no responde")


def test_health_informa_la_base_de_senales(armar, senales):
    assert armar(senales=senales).get("/health").json()["base"] == "ok"


def test_health_con_la_base_caida_sigue_en_200(armar, senales_caidas):
    r = armar(senales=senales_caidas).get("/health")
    assert r.status_code == 200
    assert r.json()["base"] == "no responde"


def test_health_sin_indice_responde_503(armar, indice, monkeypatch):
    api = armar()
    monkeypatch.setattr(indice, "listo", lambda: False)
    r = api.get("/health")
    assert r.status_code == 503
    assert r.json()["indice"] == "no responde"


# --- Busqueda ---------------------------------------------------------------------------

def test_cumbia_hoy_en_la_plata(api, cartelera):
    r = _buscar(api, q="qué eventos de cumbia hay hoy en la plata")
    assert r["interpretacion_por"] == "diccionario"
    i = r["interpretacion"]
    assert (i["localidad"], i["cuando"], i["tipos_deducidos"]) == ("La Plata", "hoy", True)
    assert i["generos"] == [{"codigo": "cumbia", "nombre": "Cumbia"}]
    assert {"codigo": "recital", "nombre": "Recital"} in i["tipos"]
    # Berisso (2) queda afuera, el que ya paso (4) tambien, y el agotado (5) va al final.
    assert _ids(r) == [1, 5]
    primero = r["resultados"][0]
    assert primero["estado_venta"] == "ultimas"
    assert (primero["localidad"], primero["recinto"], primero["tipo_nombre"]) == ("La Plata", "Estadio", "Recital")
    assert primero["generos"] == [{"codigo": "cumbia", "nombre": "Cumbia"}]


def test_agotados_al_final(api, cartelera):
    estados = [r["estado_venta"] for r in _buscar(api, q="cumbia")["resultados"]]
    assert estados[-1] == "agotado" and "agotado" not in estados[:-1]


def test_coincidencia_por_nombre(api, cartelera):
    assert _ids(_buscar(api, q="esperando la carroza"))[0] == 3


def test_no_visibles_excluidos(api, cartelera, fuentes, sincronizador):
    fuentes.cambiar(3, estado="cancelado")
    sincronizador.ciclo()
    ids = _ids(_buscar(api, q="la carroza"))
    assert 3 not in ids and 4 not in ids


def test_sin_resultados(api, cartelera, fuentes, sincronizador):
    # Rosario es una localidad conocida (tiene un partido), pero no hay teatro ahi.
    fuentes.evento(9, nombre="Central vs Newells", tipo="deporte", generos=["futbol"], fecha=hoy_a_las(17, 4),
                   localidad="Rosario", provincia="Santa Fe")
    sincronizador.ciclo()
    r = _buscar(api, q="teatro en rosario")
    assert r["resultados"] == []
    assert r["interpretacion"]["localidad"] == "Rosario"


def test_quitar_un_filtro(api, cartelera):
    """La pantalla manda los filtros que quedan con interpretar=false: se usan tal cual."""
    r = _buscar(api, q="cumbia", interpretar="false", generos=["cumbia"])
    assert r["interpretacion_por"] == "explicita"
    assert set(_ids(r)) == {1, 2, 5}
    con_localidad = _buscar(api, q="cumbia", interpretar="false", generos=["cumbia"], localidad="berisso")
    assert _ids(con_localidad) == [2]


def test_filtros_explicitos_fuera_del_catalogo_se_ignoran(api, cartelera):
    r = _buscar(api, q="x", interpretar="false", tipos=["circo"], generos=["inventado"])
    assert (r["interpretacion"]["tipos"], r["interpretacion"]["generos"]) == ([], [])


def test_rango_de_fechas_explicito(api, cartelera):
    desde = hoy_a_las(0, 2).isoformat()
    hasta = hoy_a_las(0, 3).isoformat()
    assert _ids(_buscar(api, q="evento", interpretar="false", desde=desde, hasta=hasta)) == [3]


def test_embeddings_caido_busca_solo_por_palabras(api, cartelera, embedder):
    embedder.caido = True
    assert _ids(_buscar(api, q="palmeras"))[0] == 2
    # Ninguna palabra coincide: igual se listan los que cumplen los filtros.
    r = _buscar(api, q="cumbia en berisso")
    assert _ids(r) == [2]


@pytest.mark.parametrize("q", ["", "   ", "x" * 301])
def test_q_invalido(api, q):
    assert api.get("/descubrimiento/buscar", params={"q": q}).status_code == 422


def test_con_llm(armar, cartelera):
    interprete = InterpreteFalso(InterpretacionCruda(localidad="La Plata", generos=["cumbia"], cuando="hoy"))
    r = _buscar(armar(interprete, "local"), q="algo bailable esta noche por la plata")
    assert r["interpretacion_por"] == "llm"
    assert _ids(r) == [1, 5]


# --- Relacionados -------------------------------------------------------------------------

def test_relacionados_parecidos_primero_sin_agotados_ni_el_propio(api, cartelera, fuentes, sincronizador):
    fuentes.evento(7, nombre="Ke Personajes", generos=["cumbia"], fecha=hoy_a_las(21, 5),
                   descripcion="Orquesta de cumbia en vivo")
    sincronizador.ciclo()
    r = api.get("/descubrimiento/eventos/1/relacionados")
    assert r.status_code == 200
    ids = [e["evento_id"] for e in r.json()]
    assert 1 not in ids and 5 not in ids and 4 not in ids  # el propio, el agotado y el que ya paso
    assert ids.index(7) < ids.index(3)  # el recital de cumbia antes que la obra de teatro
    assert len(ids) <= 6
    assert all("estado_venta" in e for e in r.json())


def test_relacionado_que_se_agota_desaparece(api, cartelera, fuentes, sincronizador):
    assert 2 in [e["evento_id"] for e in api.get("/descubrimiento/eventos/1/relacionados").json()]
    fuentes.estado_venta(2, "agotado")
    sincronizador.ciclo()
    assert 2 not in [e["evento_id"] for e in api.get("/descubrimiento/eventos/1/relacionados").json()]


@pytest.mark.parametrize("evento_id", [999, 4])  # inexistente y ya finalizado
def test_relacionados_404(api, cartelera, evento_id):
    assert api.get(f"/descubrimiento/eventos/{evento_id}/relacionados").status_code == 404


# --- Cache ------------------------------------------------------------------------------------

def test_busqueda_repetida_no_llama_al_llm(armar, cartelera, cache):
    interprete = InterpreteFalso(InterpretacionCruda(generos=["cumbia"]))
    api = armar(interprete, "local")
    primera = _buscar(api, q="Algo bailable")
    segunda = _buscar(api, q="  algo   BAILABLE ")  # misma busqueda normalizada
    assert interprete.llamadas == 1
    assert segunda == primera
    assert (cache.contador(ACIERTOS_INTERPRETACION), cache.contador(FALLOS_INTERPRETACION)) == (1, 1)


def test_lo_que_resuelve_el_diccionario_no_usa_la_cache(armar, cartelera, cache, redis_cliente):
    interprete = InterpreteFalso(InterpretacionCruda(generos=["rock"]))
    r = _buscar(armar(interprete, "local"), q="cumbia en La Plata")
    assert (r["interpretacion_por"], interprete.llamadas) == ("diccionario", 0)
    assert redis_cliente.keys("desc:interp:*") == []
    assert (cache.contador(ACIERTOS_INTERPRETACION), cache.contador(FALLOS_INTERPRETACION)) == (0, 0)


def test_hoy_se_reinterpreta_otro_dia(armar, cartelera, reloj):
    interprete = InterpreteFalso(InterpretacionCruda(cuando="hoy"))
    api = armar(interprete, "local")
    assert _buscar(api, q="algo bailable hoy")["interpretacion"]["desde"].startswith("2026-12-10")
    reloj.instante = AHORA + timedelta(days=1)
    assert _buscar(api, q="algo bailable hoy")["interpretacion"]["desde"].startswith("2026-12-11")
    assert interprete.llamadas == 2


def test_una_localidad_nueva_en_el_indice_reinterpreta(armar, fuentes, sincronizador):
    """Una interpretacion hecha cuando la localidad no estaba en el indice no queda en cache."""
    fuentes.evento(1, nombre="Algo en Ensenada", localidad="Ensenada", fecha=hoy_a_las(21, 1))
    sincronizador.ciclo()
    interprete = InterpreteFalso(InterpretacionCruda(generos=["cumbia"]))
    api = armar(interprete, "local")
    assert _buscar(api, q="cumbia en quilmes")["interpretacion"]["localidad"] is None
    _buscar(api, q="algo bailable en quilmes")
    fuentes.evento(2, nombre="Cumbia del sur", generos=["cumbia"], localidad="Quilmes", fecha=hoy_a_las(21, 1))
    sincronizador.ciclo()
    _buscar(api, q="algo bailable en quilmes")
    assert interprete.llamadas == 3  # la segunda "algo bailable en quilmes" no reutiliza la guardada
    r = _buscar(api, q="cumbia en quilmes")
    assert r["interpretacion"]["localidad"] == "Quilmes"
    assert _ids(r) == [2]


def test_respaldo_por_diccionario_se_guarda_poco(armar, cartelera, redis_cliente):
    interprete = InterpreteFalso(InterpretacionCruda(generos=["cumbia"]), origen="respaldo")
    r = _buscar(armar(interprete, "local"), q="algo bailable")
    assert r["interpretacion_por"] == "diccionario"
    [clave] = redis_cliente.keys("desc:interp:*")
    assert redis_cliente.ttl(clave) <= 5 * 60


def test_consulta_al_llm_sin_aporte_se_guarda_un_dia(armar, cartelera, redis_cliente):
    """El modelo respondio pero no completo nada: no es un respaldo, y lo caro ya se pago."""
    interprete = InterpreteFalso(InterpretacionCruda(generos=["cumbia"]), origen="diccionario")
    r = _buscar(armar(interprete, "local"), q="algo bailable")
    assert r["interpretacion_por"] == "diccionario"
    [clave] = redis_cliente.keys("desc:interp:*")
    assert redis_cliente.ttl(clave) > 5 * 60


def test_sincronizacion_con_cambios_invalida_los_relacionados(api, cartelera, fuentes, sincronizador, embedder):
    antes = api.get("/descubrimiento/eventos/1/relacionados").json()
    fuentes.evento(8, nombre="Nuevo recital de cumbia", generos=["cumbia"], fecha=hoy_a_las(21, 4),
                   descripcion="Orquesta de cumbia en vivo")
    sincronizador.ciclo()
    despues = api.get("/descubrimiento/eventos/1/relacionados").json()
    assert 8 not in [e["evento_id"] for e in antes]
    assert 8 in [e["evento_id"] for e in despues]


def test_resultados_cacheados_por_version(api, cartelera, embedder):
    _buscar(api, q="cumbia")
    llamadas = embedder.llamadas
    _buscar(api, q="cumbia")
    assert embedder.llamadas == llamadas


def test_redis_caido_responde_sin_cache(armar, cartelera, cache_caida):
    interprete = InterpreteFalso(InterpretacionCruda(generos=["cumbia"]))
    api = armar(interprete, "local", cache_=cache_caida)
    assert _ids(_buscar(api, q="algo bailable"))
    assert _ids(_buscar(api, q="algo bailable"))
    assert interprete.llamadas == 2
    assert api.get("/descubrimiento/eventos/1/relacionados").status_code == 200


# --- Participantes -------------------------------------------------------------------------------

def test_nombre_de_un_participante_sin_consultar_al_llm(armar, fuentes, sincronizador):
    fuentes.evento(1, nombre="Gira 2026", participantes=["Los Piojos"], fecha=hoy_a_las(21, 2))
    fuentes.evento(2, nombre="Tributo a Los Piojos", participantes=["Banda Tributo"], fecha=hoy_a_las(21, 3))
    sincronizador.ciclo()
    interprete = InterpreteFalso(InterpretacionCruda(generos=["rock"]))
    api = armar(interprete, "local")

    r = _buscar(api, q="los piojos en La Plata")
    assert (interprete.llamadas, r["interpretacion_por"]) == (0, "diccionario")
    i = r["interpretacion"]
    assert (i["localidad"], i["generos"], i["cuando"], i["texto"]) == ("La Plata", [], None, "piojos")
    assert 1 in _ids(r)

    assert {1, 2} <= set(_ids(_buscar(api, q="los piojos")))
    assert interprete.llamadas == 0
