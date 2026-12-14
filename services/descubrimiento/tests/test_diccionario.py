"""Interpretacion por diccionario (modo sin LLM y respaldo)."""

from datetime import date

import pytest

from app.diccionario import InterpreteDiccionario
from app.interpretacion import validar
from tests.conftest import ZONA

JUEVES = date(2026, 12, 10)


@pytest.fixture
def interpretar(catalogo):
    d = InterpreteDiccionario()

    def _interpretar(q, hoy=JUEVES):
        return validar(d.interpretar(q, catalogo, hoy), catalogo, hoy, ZONA)
    return _interpretar


def test_rock_en_la_plata(interpretar):
    i = interpretar("rock en La Plata")
    assert (i.localidad, i.generos, set(i.tipos), i.texto) == ("La Plata", ["rock"], {"recital", "festival"}, "")


def test_teatro_este_finde(interpretar):
    i = interpretar("teatro este finde")
    assert (i.tipos, i.cuando, i.desde.date()) == (["teatro"], "este_finde", date(2026, 12, 12))


def test_stand_up_en_la_plata_deduce_teatro(interpretar):
    i = interpretar("stand-up en La Plata")
    assert (i.localidad, i.tipos, i.generos, i.tipos_deducidos) == ("La Plata", ["teatro"], ["stand-up"], True)


def test_que_eventos_de_cumbia_hay_hoy_en_la_plata(interpretar):
    i = interpretar("qué eventos de cumbia hay hoy en la plata")
    assert (i.localidad, i.generos, i.cuando, i.texto) == ("La Plata", ["cumbia"], "hoy", "")


@pytest.mark.parametrize(("q", "tipo"), [
    ("obras de teatro", "teatro"), ("partidos en Rosario", "deporte"), ("charlas de tecnologia", "conferencia"),
    ("algun show", "recital"),
])
def test_sinonimos_de_categorias(interpretar, q, tipo):
    assert tipo in interpretar(q).tipos


def test_sinonimos_de_generos(interpretar):
    assert interpretar("humor en berisso").generos == ["stand-up"]
    assert interpretar("fulbo").generos == ["futbol"]


def test_fecha_numerica(interpretar):
    i = interpretar("los piojos el 20/12")
    assert (i.cuando, i.fecha, i.texto) == ("fecha", date(2026, 12, 20), "piojos")


def test_fecha_numerica_ya_pasada_es_del_anio_que_viene(interpretar):
    assert interpretar("algo el 5/1").fecha == date(2027, 1, 5)


def test_proximo_finde_antes_que_finde(interpretar):
    assert interpretar("recitales el finde que viene").cuando == "proximo_finde"


def test_lo_que_no_reconoce_queda_como_texto(interpretar):
    i = interpretar("Los Palmeras en vivo")
    assert (i.localidad, i.tipos, i.generos) == (None, [], [])
    assert i.texto == "palmeras vivo"


def test_la_plata_no_se_confunde_con_plata(interpretar):
    assert interpretar("plata dulce").localidad is None


def test_dia_de_la_semana(interpretar):
    i = interpretar("algo para ir con chicos el sabado")
    assert (i.cuando, i.fecha, i.generos) == ("fecha", date(2026, 12, 12), ["infantil"])
    assert interpretar("rock el jueves").fecha == JUEVES  # hoy
    assert interpretar("rock el miercoles").fecha == date(2026, 12, 16)


@pytest.mark.parametrize("q, fecha", [
    ("festival el 5 de enero", date(2027, 1, 5)),         # ya paso este anio: el que viene
    ("rock el 20 de diciembre", date(2026, 12, 20)),
    ("teatro el 3 de setiembre de 2027", date(2027, 9, 3)),
])
def test_fecha_con_nombre_del_mes(interpretar, q, fecha):
    i = interpretar(q)
    assert (i.cuando, i.fecha) == ("fecha", fecha)
    assert "de" not in i.texto.split() and not any(c.isdigit() for c in i.texto)


# --- Participantes ----------------------------------------------------------------------------

@pytest.fixture
def con_participantes(catalogo):
    return catalogo.con_participantes(["Los Piojos", "Los Piojos Tributo", "Rock", "Ciro y los Persas"])


@pytest.mark.parametrize("q", ["los piojos en la plata", "Piojos en La Plata"])
def test_reconoce_un_participante_sin_volverlo_filtro(con_participantes, q):
    cruda = InterpreteDiccionario().interpretar(q, con_participantes, JUEVES)
    assert (cruda.localidad, cruda.generos, cruda.cuando) == ("La Plata", [], None)
    assert (cruda.texto, cruda.reconocidas) == ("piojos", ["piojos"])


def test_un_filtro_gana_sobre_un_participante_con_su_nombre(con_participantes):
    cruda = InterpreteDiccionario().interpretar("rock en la plata", con_participantes, JUEVES)
    assert (cruda.generos, cruda.texto, cruda.reconocidas) == (["rock"], "", [])


def test_un_nombre_incompleto_no_se_reconoce(con_participantes):
    cruda = InterpreteDiccionario().interpretar("ciro en la plata", con_participantes, JUEVES)
    assert (cruda.texto, cruda.reconocidas) == ("ciro", [])


def test_el_nombre_completo_con_relleno_se_reconoce(con_participantes):
    cruda = InterpreteDiccionario().interpretar("ciro y los persas", con_participantes, JUEVES)
    assert cruda.reconocidas == ["ciro", "persas"]


def test_el_nombre_mas_largo_gana(con_participantes):
    cruda = InterpreteDiccionario().interpretar("los piojos tributo", con_participantes, JUEVES)
    assert cruda.reconocidas == ["piojos", "tributo"]


def test_lo_reconocido_no_llega_a_la_interpretacion(con_participantes):
    i = validar(InterpreteDiccionario().interpretar("los piojos", con_participantes, JUEVES), con_participantes,
                JUEVES, ZONA)
    assert i.texto == "piojos"
    assert "reconocidas" not in i.a_json()
