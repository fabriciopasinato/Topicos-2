"""Resolutor de fechas y validacion comun de la interpretacion (design §4)."""

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.fechas import a_instantes, hoy_en, rango_de_dias
from app.interpretacion import Interpretacion, InterpretacionCruda, validar
from tests.conftest import ZONA

JUEVES = date(2026, 12, 10)
SABADO = date(2026, 12, 12)
DOMINGO = date(2026, 12, 13)


# --- Fechas relativas -------------------------------------------------------------------

@pytest.mark.parametrize(("cuando", "hoy", "esperado"), [
    ("hoy", JUEVES, (JUEVES, JUEVES)),
    ("manana", JUEVES, (date(2026, 12, 11), date(2026, 12, 11))),
    ("este_finde", JUEVES, (SABADO, DOMINGO)),
    ("este_finde", SABADO, (SABADO, DOMINGO)),
    ("este_finde", DOMINGO, (DOMINGO, DOMINGO)),
    ("proximo_finde", JUEVES, (date(2026, 12, 19), date(2026, 12, 20))),
    ("proximo_finde", DOMINGO, (date(2026, 12, 19), date(2026, 12, 20))),
    ("esta_semana", JUEVES, (JUEVES, DOMINGO)),
    ("este_mes", JUEVES, (JUEVES, date(2026, 12, 31))),
    # Cambios de mes y de anio.
    ("manana", date(2026, 11, 30), (date(2026, 12, 1), date(2026, 12, 1))),
    ("este_finde", date(2026, 12, 31), (date(2027, 1, 2), date(2027, 1, 3))),
    ("este_mes", date(2027, 2, 3), (date(2027, 2, 3), date(2027, 2, 28))),
    (None, JUEVES, None),
])
def test_rango_de_dias(cuando, hoy, esperado):
    assert rango_de_dias(cuando, hoy) == esperado


def test_fecha_puntual():
    assert rango_de_dias("fecha", JUEVES, date(2026, 12, 20)) == (date(2026, 12, 20), date(2026, 12, 20))
    assert rango_de_dias("fecha", JUEVES, None) is None


def test_instantes_en_la_zona_del_negocio():
    desde, hasta = a_instantes((SABADO, DOMINGO), ZONA)
    assert desde == datetime(2026, 12, 12, 0, 0, tzinfo=ZoneInfo(ZONA))
    assert hasta == datetime(2026, 12, 14, 0, 0, tzinfo=ZoneInfo(ZONA))  # excluido
    assert desde.utcoffset().total_seconds() == -3 * 3600


def test_hoy_en_argentina_cuando_en_utc_ya_es_manana():
    # 01:30 UTC del viernes = 22:30 del jueves en Buenos Aires.
    assert hoy_en(ZONA, datetime(2026, 12, 11, 1, 30, tzinfo=ZoneInfo("UTC"))) == JUEVES


# --- Validacion contra el catalogo --------------------------------------------------------

def _validar(catalogo, **campos):
    return validar(InterpretacionCruda(**campos), catalogo, JUEVES, ZONA)


def test_este_finde_un_jueves(catalogo):
    i = _validar(catalogo, cuando="este_finde")
    assert (i.desde.date(), i.hasta.date()) == (SABADO, date(2026, 12, 14))


def test_cumbia_deduce_recital_y_festival(catalogo):
    i = _validar(catalogo, generos=["cumbia"])
    assert set(i.tipos) == {"recital", "festival"}
    assert i.tipos_deducidos


def test_stand_up_deduce_teatro(catalogo):
    i = _validar(catalogo, localidad="la plata", generos=["Stand-up"])
    assert (i.localidad, i.tipos, i.generos, i.tipos_deducidos) == ("La Plata", ["teatro"], ["stand-up"], True)


def test_teatro_de_futbol_conserva_la_categoria_y_descarta_el_genero(catalogo, caplog):
    with caplog.at_level(logging.INFO, logger="descubrimiento.interpretacion"):
        i = _validar(catalogo, tipos=["teatro"], generos=["futbol"])
    assert (i.tipos, i.generos, i.tipos_deducidos) == (["teatro"], [], False)
    assert "genero:futbol" in caplog.text


def test_categoria_otro_admite_cualquier_genero(catalogo):
    i = _validar(catalogo, tipos=["otro"], generos=["futbol", "rock"])
    assert i.generos == ["futbol", "rock"]


def test_valores_fuera_del_catalogo_se_descartan_y_quedan_en_el_log(catalogo, caplog):
    with caplog.at_level(logging.INFO, logger="descubrimiento.interpretacion"):
        i = _validar(catalogo, localidad="Springfield", tipos=["circo"], generos=["reggaeton-andino"],
                     cuando="el-anio-que-viene")
    assert (i.localidad, i.tipos, i.generos, i.cuando, i.desde) == (None, [], [], None, None)
    for descartado in ("localidad:Springfield", "categoria:circo", "genero:reggaeton-andino", "cuando:el-anio-que-viene"):
        assert descartado in caplog.text


def test_localidad_aproximada(catalogo):
    assert _validar(catalogo, localidad="la plat").localidad == "La Plata"
    assert _validar(catalogo, localidad="LA  PLATA").localidad == "La Plata"


def test_fecha_invalida_se_descarta(catalogo):
    i = _validar(catalogo, cuando="fecha", fecha="2026-13-45")
    assert (i.cuando, i.desde) == (None, None)


def test_repetidos_y_nombres_visibles(catalogo):
    i = _validar(catalogo, tipos=["Teatro", "teatro"], generos=["Fútbol", "futbol"])
    assert (i.tipos, i.generos) == (["teatro"], [])


def test_texto_recortado(catalogo):
    assert len(_validar(catalogo, texto="a " * 400).texto) <= 300


def test_ida_y_vuelta_json(catalogo):
    i = _validar(catalogo, cuando="hoy", generos=["rock"])
    assert Interpretacion.de_json(i.a_json()) == i
