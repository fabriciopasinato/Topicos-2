"""Interpretacion hibrida: el diccionario primero y el LLM solo completa lo anclado en la busqueda."""

from datetime import date

import pytest

from app.interpretacion import InterpretacionCruda, validar
from app.llm import InterpreteLLM
from tests.conftest import ZONA

JUEVES = date(2026, 12, 10)


class ClienteFalso:
    nombre, modelo = "falso", "falso"

    def __init__(self, **respuesta):
        self.respuesta = InterpretacionCruda(**respuesta).model_dump_json()
        self.llamadas = 0

    def completar(self, sistema, usuario, esquema, timeout):
        self.llamadas += 1
        return self.respuesta


def _interpretar(catalogo, q, **respuesta):
    cliente = ClienteFalso(**respuesta)
    cruda, por = InterpreteLLM(cliente, timeout_s=1).interpretar_con_origen(q, catalogo, JUEVES)
    return validar(cruda, catalogo, JUEVES, ZONA), por, cliente.llamadas


@pytest.mark.parametrize("q", [
    "cumbia hoy en la plata",                 # todos los filtros llenos
    "que eventos de cumbia hay en la plata",  # sin cuando, pero no queda ninguna palabra sin reconocer
])
def test_si_el_diccionario_alcanza_no_se_consulta_al_llm(catalogo, q):
    i, por, llamadas = _interpretar(catalogo, q, generos=["rock"], cuando="manana")
    assert (llamadas, por) == (0, "diccionario")
    assert i.generos == ["cumbia"] and i.cuando in (None, "hoy")


def test_lo_que_encontro_el_diccionario_no_se_cambia(catalogo):
    i, por, llamadas = _interpretar(catalogo, "rock para bailar en berisso",
                                    texto="", localidad="La Plata", generos=["cumbia"])
    assert llamadas == 1 and por == "diccionario"
    assert (i.localidad, i.generos) == ("Berisso", ["rock"])


def test_el_llm_completa_un_genero_de_una_frase_libre(catalogo):
    i, por, _ = _interpretar(catalogo, "algo para reirme en rosario", texto="", generos=["stand-up"])
    assert por == "llm"
    assert (i.localidad, i.generos, i.tipos, i.texto) == ("Rosario", ["stand-up"], ["teatro"], "")


def test_una_fecha_inventada_se_descarta(catalogo):
    """El error mas comun del modelo chico: poner "hoy" cuando la busqueda no dice cuando."""
    i, por, _ = _interpretar(catalogo, "algo para reirme en rosario", texto="", cuando="hoy", generos=["stand-up"])
    assert por == "llm"
    assert (i.cuando, i.desde, i.generos) == (None, None, ["stand-up"])


def test_una_fecha_con_referencia_temporal_se_usa(catalogo):
    i, por, _ = _interpretar(catalogo, "jazz en navidad", texto="", cuando="fecha", fecha="2026-12-25")
    assert por == "llm"
    assert (i.cuando, i.fecha, i.generos) == ("fecha", date(2026, 12, 25), ["jazz"])


def test_una_localidad_mal_escrita_se_corrige(catalogo):
    i, por, _ = _interpretar(catalogo, "folklore en la plat", texto="", localidad="La Plata")
    assert por == "llm" and i.localidad == "La Plata"


def test_una_localidad_que_la_busqueda_no_nombra_se_descarta(catalogo):
    i, por, _ = _interpretar(catalogo, "algo para bailar", texto="", localidad="Rosario", generos=["cumbia"])
    assert por == "llm"
    assert (i.localidad, i.generos) == (None, ["cumbia"])


def test_si_el_llm_no_explica_ninguna_palabra_no_se_usa_nada(catalogo):
    i, por, llamadas = _interpretar(catalogo, "los piojos", texto="los piojos", generos=["rock"], cuando="hoy")
    assert llamadas == 1 and por == "diccionario"
    assert (i.generos, i.cuando, i.texto) == ([], None, "piojos")


def test_las_categorias_del_llm_solo_sin_generos(catalogo):
    con_generos, _, _ = _interpretar(catalogo, "algo para reirme", texto="", generos=["stand-up"], tipos=["recital"])
    assert (con_generos.generos, con_generos.tipos) == (["stand-up"], ["teatro"])  # deducida, no la del modelo
    sin_generos, por, _ = _interpretar(catalogo, "algo para escuchar musica en vivo", texto="", tipos=["recital"])
    assert por == "llm" and sin_generos.tipos == ["recital"]


def test_un_genero_del_llm_completa_una_categoria_del_diccionario(catalogo):
    i, por, _ = _interpretar(catalogo, "obra para ir con los nenes", texto="", generos=["infantil"])
    assert por == "llm"
    assert (i.tipos, i.generos) == (["teatro"], ["infantil"])
    # Si no corresponde a la categoria, la validacion lo descarta.
    i, _, _ = _interpretar(catalogo, "obra para ir con los nenes", texto="", generos=["rock"])
    assert (i.tipos, i.generos) == (["teatro"], [])


def test_el_texto_libre_es_lo_que_ninguno_reconocio(catalogo):
    i, por, _ = _interpretar(catalogo, "los piojos para bailar", texto="los piojos", generos=["cumbia"])
    assert por == "llm"
    assert (i.texto, i.generos) == ("piojos", ["cumbia"])


def test_una_fecha_del_llm_que_ya_paso_es_del_anio_siguiente(catalogo):
    """El modelo chico suele poner el anio actual: "el 5 de enero" un 10 de diciembre."""
    i, por, _ = _interpretar(catalogo, "festival para fin de ano", texto="", cuando="fecha", fecha="2026-01-05")
    assert por == "llm" and i.fecha == date(2027, 1, 5)


# --- Participantes ------------------------------------------------------------------------------

def test_el_nombre_de_un_participante_no_consulta_al_llm(catalogo):
    con = catalogo.con_participantes(["Los Piojos"])
    i, por, llamadas = _interpretar(con, "los piojos en la plata", generos=["rock"])
    assert (llamadas, por) == (0, "diccionario")
    assert (i.localidad, i.generos, i.texto) == ("La Plata", [], "piojos")


def test_una_palabra_ademas_del_participante_consulta_al_llm(catalogo):
    con = catalogo.con_participantes(["Los Piojos"])
    i, por, llamadas = _interpretar(con, "los piojos para bailar", texto="los piojos", generos=["cumbia"])
    assert (llamadas, por) == (1, "llm")
    assert (i.texto, i.generos) == ("piojos", ["cumbia"])


def test_el_log_de_una_respuesta_sin_aportes_no_muestra_campos_internos(catalogo, caplog):
    caplog.set_level("INFO", logger="descubrimiento.llm")
    _interpretar(catalogo, "algo para reirme", texto="algo para reirme", generos=["stand-up"])
    [linea] = [r.getMessage() for r in caplog.records if "sin aportes" in r.getMessage()]
    assert "stand-up" in linea and "reconocidas" not in linea
