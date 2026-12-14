"""Pesos, decaimiento, afinidades, motivo y eleccion de «Para vos» (design §5), sin base ni indice."""

from datetime import UTC, datetime, timedelta

import pytest

from app import recomendaciones as r
from app.catalogo import desde_eventos
from app.senales import SenalBusqueda, SenalEvento
from tests.falsos import GENEROS, TIPOS

AHORA = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def _senal(clase="vista", dias=0, veces=1, generos=("rock",), nombre="X", tipo="recital", localidad="La Plata"):
    return SenalEvento(1, clase, AHORA - timedelta(days=dias), veces, nombre, tipo, list(generos), localidad)


@pytest.fixture
def catalogo():
    return desde_eventos(TIPOS, GENEROS)


def test_la_compra_pesa_mas_que_la_vista():
    assert r.peso(_senal("compra"), AHORA) == 3.0
    assert r.peso(_senal("vista"), AHORA) == 1.0
    assert r.peso(_senal("vista", veces=2), AHORA) == 1.5
    assert r.peso(_senal("vista", veces=10), AHORA) == 2.0  # tope
    assert r.peso(_senal("compra"), AHORA) > r.peso(_senal("vista", veces=10), AHORA)


def test_lo_reciente_pesa_mas_que_lo_viejo():
    assert r.peso(_senal(dias=30), AHORA) == pytest.approx(0.5)
    assert r.peso(_senal(dias=60), AHORA) == pytest.approx(0.25)
    assert r.peso(_senal(dias=1), AHORA) > r.peso(_senal(dias=20), AHORA)


def test_afinidades_normalizadas_y_busquedas_aparte():
    af = r.afinidades(
        [_senal("compra", generos=["cumbia"]), _senal("vista", generos=["drama"], tipo="teatro", localidad="Berisso")],
        [SenalBusqueda(AHORA, ["teatro"], ["jazz"], "La Plata")],
        AHORA,
    )
    assert af.generos == {"cumbia": 1.0, "drama": pytest.approx(1 / 3), "jazz": pytest.approx(1 / 3)}
    assert af.de_genero(["cumbia", "drama"]) == 1.0
    assert af.de_localidad("la plata") == 1.0 and af.de_localidad("Berisso") == pytest.approx(0.25)
    assert af.generos_buscados == {"jazz": 1.0}
    assert af.localidades_buscadas == {"la plata": "La Plata"}


def test_un_evento_fuera_del_indice_aporta_solo_sus_generos():
    """Su vector no esta (no entra al perfil), pero sus generos guardados en la senal si."""
    fuera = _senal("compra", generos=["tango"])
    af = r.afinidades([fuera], [], AHORA)
    assert af.generos == {"tango": 1.0}
    assert r.perfil([]) is None


def test_perfil_es_el_promedio_ponderado():
    assert r.perfil([(3.0, [1.0, 0.0]), (1.0, [0.0, 1.0])]) == [0.75, 0.25]


def test_puntaje_suma_afinidad_de_genero_y_localidad():
    af = r.Afinidades(generos={"rock": 1.0}, localidades={"la plata": 1.0})
    assert r.puntaje(0.5, ["rock"], "La Plata", af) == pytest.approx(0.5 + 0.15 + 0.05)
    assert r.puntaje(0.5, ["jazz"], "Rosario", af) == 0.5


def test_motivo_por_la_senal_mas_parecida_o_por_busquedas(catalogo):
    compra = _senal("compra", nombre="Noche de Cumbia Platense")
    vista = _senal("vista", nombre="La Nona")
    con_vector = [(compra, [1.0, 0.0]), (vista, [0.0, 1.0])]
    af = r.Afinidades(generos_buscados={"jazz": 1.0})
    assert r.motivo([0.9, 0.1], ["cumbia"], "recital", None, con_vector, af, catalogo) == \
        "Porque compraste entradas para Noche de Cumbia Platense"
    assert r.motivo([0.1, 0.9], ["drama"], "teatro", None, con_vector, af, catalogo) == "Porque viste La Nona"
    # Ninguna supera 0,5: las busquedas.
    assert r.motivo([0.3, 0.9], ["jazz"], "recital", None, [(compra, [1.0, 0.0])], af, catalogo) == \
        "Por tus búsquedas de Jazz"


def test_el_motivo_nunca_nombra_una_busqueda_que_no_coincide_con_el_evento(catalogo):
    compra = _senal("compra", nombre="Noche de Cumbia Platense")
    af = r.Afinidades(generos_buscados={"rock": 1.0})
    motivo = r.motivo([0.3, 0.9], ["futbol"], "deporte", None, [(compra, [1.0, 0.0])], af, catalogo)
    assert motivo == "Porque compraste entradas para Noche de Cumbia Platense"


def test_elegir_respeta_el_limite_y_dos_por_motivo():
    candidatos = [{"evento_id": i, "motivo": "A" if i < 5 else "B"} for i in range(10)]
    assert [c["evento_id"] for c in r.elegir(candidatos)] == [0, 1, 5, 6]
    assert len(r.elegir([{"evento_id": i, "motivo": str(i)} for i in range(10)])) == 6
