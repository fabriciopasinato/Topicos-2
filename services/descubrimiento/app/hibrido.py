"""Interpretacion hibrida: el diccionario primero y el LLM solo completa (design §4).

El diccionario es exacto con lo que conoce (localidades, categorias, generos,
sinonimos y fechas) pero no entiende frases libres. El LLM entiende frases
libres pero inventa: pone "hoy" cuando la busqueda no dice cuando, o elige una
categoria que nadie nombro. Por eso:

- Lo que encontro el diccionario no se cambia.
- El LLM se consulta solo si quedan palabras sin reconocer y algun filtro vacio.
- Lo que aporta el LLM tiene que estar anclado en esas palabras:
    * consumio alguna (su texto libre tiene menos palabras que el resto);
    * una fecha, solo si entre esas palabras hay una referencia temporal (y si
      cae antes de hoy, es la del ano siguiente: el modelo se equivoca de ano);
    * una localidad, solo si se parece a palabras de la busqueda (con errores de tipeo);
    * generos, solo si el diccionario no encontro ninguno (si encontro una
      categoria, la validacion descarta los generos que esa categoria no admite);
    * categorias, solo si el diccionario no encontro categorias ni generos y el
      LLM no dio generos (con generos, las categorias las deduce el codigo).
"""

import re
from datetime import date
from difflib import SequenceMatcher

from app.catalogo import Catalogo
from app.diccionario import RELLENO
from app.fechas import parsear_fecha
from app.interpretacion import InterpretacionCruda
from app.textos import normalizar

# Referencias temporales que el diccionario no resuelve solo pero el LLM si
# ("en navidad", "a fin de mes", "el 5 de enero", "la semana que viene").
TEMPORAL = re.compile(
    r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre"
    r"|semana|semanas|mes|meses|dia|dias|navidad|nochebuena|nochevieja|ano nuevo|fin de ano|feriado|feriados"
    r"|proxim\w*|siguiente|que viene|pasado|\d+)\b"
)
PARECIDO_MINIMO = 0.8


def palabras(texto: str) -> list[str]:
    return [p for p in normalizar(texto or "").split() if p not in RELLENO]


def hay_que_completar(dic: InterpretacionCruda) -> bool:
    """Sin palabras sin reconocer no hay nada en que anclar lo que diga el LLM; con
    todos los filtros llenos no hay nada que completar. El nombre de un participante
    no es una palabra sin reconocer: es texto para buscar por palabras."""
    reconocidas = set(dic.reconocidas)
    sobrantes = [p for p in palabras(dic.texto) if p not in reconocidas]
    vacios = dic.localidad is None or dic.cuando is None or not dic.generos
    return bool(sobrantes) and vacios


def _mencionada(nombre: str, texto: str) -> bool:
    """La localidad se parece a un tramo de la misma cantidad de palabras ("la plat" ~ "la plata")."""
    objetivo, tokens = normalizar(nombre).split(), normalizar(texto).split()
    n = len(objetivo)
    return any(
        SequenceMatcher(None, " ".join(tokens[i:i + n]), " ".join(objetivo)).ratio() >= PARECIDO_MINIMO
        for i in range(len(tokens) - n + 1)
    )


def _fecha_futura(valor: str | None, hoy: date) -> str | None:
    fecha = parsear_fecha(valor)
    if fecha and fecha < hoy:
        try:
            fecha = fecha.replace(year=hoy.year + (fecha.replace(year=hoy.year) < hoy))
        except ValueError:  # 29 de febrero
            return None
    return fecha.isoformat() if fecha else valor


def combinar(q: str, dic: InterpretacionCruda, llm: InterpretacionCruda, catalogo: Catalogo,
             hoy: date) -> tuple[InterpretacionCruda, bool]:
    """Devuelve la interpretacion combinada y si el LLM aporto algo."""
    resto = palabras(dic.texto)
    quedan = [p for p in resto if p in set(palabras(llm.texto))]
    if len(quedan) >= len(resto):
        return dic, False  # el LLM no explico ninguna palabra: lo que agregue es inventado
    resultado = dic.model_copy(deep=True)
    aporto = False

    if dic.localidad is None and llm.localidad:
        localidad = catalogo.localidad(llm.localidad)
        if localidad and _mencionada(localidad, q):
            resultado.localidad, aporto = localidad, True

    # Si el diccionario no encontro fecha, ninguna palabra temporal de la busqueda fue usada.
    if dic.cuando is None and llm.cuando and TEMPORAL.search(normalizar(q)):
        resultado.cuando, resultado.fecha, aporto = llm.cuando, _fecha_futura(llm.fecha, hoy), True

    if not dic.generos and llm.generos:
        resultado.generos, aporto = list(llm.generos), True
    elif not (dic.tipos or dic.generos) and llm.tipos:
        resultado.tipos, aporto = list(llm.tipos), True

    if aporto:
        resultado.texto = " ".join(quedan)
    return resultado, aporto
