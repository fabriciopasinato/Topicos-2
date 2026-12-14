"""Evaluador de la interpretacion, con un interprete falso."""

from datetime import date

from app.evaluar import CASOS, _SoloDiccionario, cargar_casos, evaluar, reporte
from app.interpretacion import InterpretacionCruda
from tests.conftest import ZONA


class InterpreteQueRepite:
    def __init__(self, respuestas):
        self.respuestas = respuestas

    def interpretar_con_origen(self, q, catalogo, hoy):
        return self.respuestas.get(q, InterpretacionCruda(texto=q)), "llm"


CASOS_PRUEBA = [
    {"q": "rock en la plata", "hoy": date(2026, 12, 10), "espera": {"localidad": "La Plata", "generos": ["rock"],
                                                                    "tipos": ["recital", "festival"]}},
    {"q": "teatro hoy", "hoy": "2026-12-10", "espera": {"tipos": ["teatro"], "cuando": "hoy"}},
    {"q": "ciro", "hoy": "2026-12-10", "espera": {"texto": "Ciro"}},
]


def test_aciertos_por_campo_y_casos_fallidos(catalogo):
    interprete = InterpreteQueRepite({
        "rock en la plata": InterpretacionCruda(localidad="La Plata", generos=["rock"]),
        "teatro hoy": InterpretacionCruda(tipos=["teatro"], cuando="manana"),  # falla en cuando
    })
    resultados = evaluar(interprete, catalogo, CASOS_PRUEBA, ZONA)
    assert [bool(r.fallas) for r in resultados] == [False, True, False]
    assert resultados[1].fallas == {"cuando": (("hoy", None), ("manana", None))}

    texto = reporte(resultados, CASOS_PRUEBA, "falso")
    assert "cuando      2/3" in texto
    assert "texto       1/1" in texto
    assert "completos   2/3" in texto
    assert "'teatro hoy' (llm)" in texto and "esperado ('hoy', None), obtenido ('manana', None)" in texto
    assert "tiempo medio" in texto


def test_los_casos_del_repositorio_se_cargan(catalogo):
    localidades, casos = cargar_casos(CASOS)
    assert len(casos) == 30
    assert "La Plata" in localidades
    for caso in casos:
        assert caso["q"] and caso["hoy"]
        for g in caso["espera"].get("generos", []):
            assert g in catalogo.generos, g


def test_con_diccionario(catalogo):
    localidades, casos = cargar_casos(CASOS)
    resultados = evaluar(_SoloDiccionario(), catalogo.con_localidades(localidades), casos, ZONA)
    assert len(resultados) == 30
    # Las 20 primeras usan el vocabulario del diccionario; las 10 frases libres, no.
    assert sum(not r.fallas for r in resultados[:20]) >= 18


def test_cuenta_las_consultas_al_llm(catalogo):
    from tests.test_hibrido import ClienteFalso
    from app.llm import InterpreteLLM

    cliente = ClienteFalso(texto="", generos=["stand-up"])
    casos = [
        {"q": "rock en la plata", "hoy": "2026-12-10", "espera": {"localidad": "La Plata", "generos": ["rock"],
                                                                  "tipos": ["recital", "festival"]}},
        {"q": "algo para reirme", "hoy": "2026-12-10", "espera": {"generos": ["stand-up"], "tipos": ["teatro"]}},
    ]
    resultados = evaluar(InterpreteLLM(cliente, timeout_s=1), catalogo, casos, ZONA)
    assert [r.consultas_llm for r in resultados] == [0, 1]
    assert [r.por for r in resultados] == ["diccionario", "llm"]
    texto = reporte(resultados, casos, "local/falso")
    assert "el LLM se consulto en 1 casos y completo filtros en 1" in texto
