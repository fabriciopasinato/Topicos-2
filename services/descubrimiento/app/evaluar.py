"""Evaluacion de la interpretacion: python -m app.evaluar [--proveedor ...] [--casos ...]

Corre los casos de evaluacion/busquedas.yaml con el interprete elegido (por
defecto, el de LLM_PROVEEDOR) y reporta los aciertos por campo, los casos
fallidos y el tiempo medio. El catalogo de categorias y generos se lee de
eventos; las localidades vienen en el archivo de casos."""

import argparse
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from app.catalogo import Catalogo, desde_eventos
from app.diccionario import RELLENO, InterpreteDiccionario
from app.interpretacion import Interpretacion, validar
from app.textos import normalizar

CASOS = Path(__file__).resolve().parent.parent / "evaluacion" / "busquedas.yaml"
CAMPOS = ("localidad", "cuando", "tipos", "generos", "texto")


@dataclass
class Resultado:
    q: str
    tiempo_s: float
    por: str
    consultas_llm: int = 0
    fallas: dict[str, tuple] = field(default_factory=dict)  # campo -> (esperado, obtenido)


def cargar_casos(ruta: Path = CASOS) -> tuple[list[str], list[dict]]:
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return datos.get("localidades", []), datos["casos"]


def _palabras(texto: str) -> list[str]:
    """Para comparar el texto libre: sin articulos ni palabras de relleno."""
    return [p for p in normalizar(texto or "").split() if p not in RELLENO]


def _comparar(espera: dict, i: Interpretacion) -> dict[str, tuple]:
    fallas = {}
    if (espera.get("localidad") or None) != i.localidad:
        fallas["localidad"] = (espera.get("localidad"), i.localidad)
    cuando_esperado = (espera.get("cuando"), str(espera["fecha"]) if espera.get("fecha") else None)
    cuando_obtenido = (i.cuando, i.fecha.isoformat() if i.fecha else None)
    if cuando_esperado != cuando_obtenido:
        fallas["cuando"] = (cuando_esperado, cuando_obtenido)
    for campo in ("tipos", "generos"):
        if set(espera.get(campo) or []) != set(getattr(i, campo)):
            fallas[campo] = (sorted(espera.get(campo) or []), sorted(getattr(i, campo)))
    if "texto" in espera and _palabras(espera["texto"]) != _palabras(i.texto):
        fallas["texto"] = (espera["texto"], i.texto)
    return fallas


class _SoloDiccionario:
    def __init__(self):
        self._d = InterpreteDiccionario()

    def interpretar_con_origen(self, q, catalogo, hoy):
        return self._d.interpretar(q, catalogo, hoy), "diccionario"


class _Contador:
    """Envuelve el cliente del LLM para saber en que casos se lo consulto."""

    def __init__(self, cliente):
        self._cliente, self.llamadas = cliente, 0

    def __getattr__(self, nombre):
        return getattr(self._cliente, nombre)

    def completar(self, *args, **kwargs):
        self.llamadas += 1
        return self._cliente.completar(*args, **kwargs)


def evaluar(interprete, catalogo: Catalogo, casos: list[dict], zona: str) -> list[Resultado]:
    contador = None
    if getattr(interprete, "cliente", None) is not None:
        contador = interprete.cliente = _Contador(interprete.cliente)
    resultados = []
    for caso in casos:
        hoy = caso["hoy"] if isinstance(caso["hoy"], date) else date.fromisoformat(caso["hoy"])
        antes = contador.llamadas if contador else 0
        inicio = time.perf_counter()
        cruda, por = interprete.interpretar_con_origen(caso["q"], catalogo, hoy)
        tiempo = time.perf_counter() - inicio
        i = validar(cruda, catalogo, hoy, zona)
        consultas = (contador.llamadas - antes) if contador else 0
        resultados.append(Resultado(caso["q"], tiempo, por, consultas, _comparar(caso.get("espera") or {}, i)))
    return resultados


def reporte(resultados: list[Resultado], casos: list[dict], nombre: str) -> str:
    total = len(resultados)
    lineas = [f"Evaluacion de la interpretacion ({nombre}): {total} casos", ""]
    for campo in CAMPOS:
        evaluados = total if campo != "texto" else sum("texto" in (c.get("espera") or {}) for c in casos)
        if evaluados:
            bien = evaluados - sum(campo in r.fallas for r in resultados)
            lineas.append(f"  {campo:<10} {bien:>2}/{evaluados}  ({100 * bien / evaluados:.0f} %)")
    completos = sum(not r.fallas for r in resultados)
    lineas.append(f"  {'completos':<10} {completos:>2}/{total}  ({100 * completos / total:.0f} %)")
    respaldo = sum(r.por == "respaldo" for r in resultados)
    if nombre != "diccionario" and respaldo:
        lineas.append(f"  {respaldo} casos quedaron solo con el diccionario porque el LLM fallo o no respondio a tiempo")
    consultados = [r for r in resultados if r.consultas_llm]
    if nombre != "diccionario":
        lineas.append(f"  el LLM se consulto en {len(consultados)} casos y completo filtros en "
                      f"{sum(r.por == 'llm' for r in resultados)}")
    lineas.append(f"  tiempo medio: {sum(r.tiempo_s for r in resultados) / total:.2f} s")
    if consultados:
        lineas.append(f"  tiempo medio cuando se consulta al LLM: "
                      f"{sum(r.tiempo_s for r in consultados) / len(consultados):.2f} s")
    fallidos = [r for r in resultados if r.fallas]
    if fallidos:
        lineas += ["", "Casos fallidos:"]
        for r in fallidos:
            consulta = ", se consulto al LLM" if r.consultas_llm else ""
            lineas.append(f"  - {r.q!r} ({r.por}{consulta})")
            for campo, (esperado, obtenido) in r.fallas.items():
                lineas.append(f"      {campo}: esperado {esperado}, obtenido {obtenido}")
    return "\n".join(lineas)


def main(argv=None) -> None:
    from app.config import get_settings
    from app.fuentes import Fuentes
    from app.llm import crear_interprete

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--proveedor", choices=["diccionario", "local", "openai", "anthropic"],
                        help="por defecto, el de LLM_PROVEEDOR")
    parser.add_argument("--casos", type=Path, default=CASOS)
    args = parser.parse_args(argv)

    settings = get_settings()
    proveedor = args.proveedor or settings.llm_proveedor
    if proveedor in ("diccionario", "ninguno"):
        interprete, nombre = _SoloDiccionario(), "diccionario"
    else:
        settings = settings.model_copy(update={"llm_proveedor": proveedor})
        interprete, nombre = crear_interprete(settings), f"{proveedor}/{settings.modelo_llm()}"

    localidades, casos = cargar_casos(args.casos)
    fuentes = Fuentes(settings.eventos_url, settings.ventas_url, settings.fuentes_timeout_s)
    catalogo = desde_eventos(fuentes.tipos(), fuentes.generos()).con_localidades(localidades)
    print(reporte(evaluar(interprete, catalogo, casos, settings.zona_horaria), casos, nombre))


if __name__ == "__main__":
    main()
