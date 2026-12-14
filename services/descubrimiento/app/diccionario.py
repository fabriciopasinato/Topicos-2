"""Interpretacion por diccionario: el modo sin LLM, el primer paso del modo hibrido y el respaldo.

Busca en el texto normalizado localidades del indice, categorias y generos del
catalogo (por codigo, nombre y algunos sinonimos) y expresiones de fecha. Lo
que no reconoce queda como texto libre."""

import re
from datetime import date, timedelta

from app.catalogo import Catalogo
from app.interpretacion import InterpretacionCruda
from app.textos import normalizar

SINONIMOS_TIPOS = {
    "recital": ["recitales", "show", "shows", "concierto", "conciertos", "banda", "bandas"],
    "teatro": ["obra", "obras", "obra de teatro", "teatral"],
    "deporte": ["deportes", "partido", "partidos", "deportivo"],
    "festival": ["festivales", "fest"],
    "conferencia": ["conferencias", "charla", "charlas", "congreso", "congresos", "jornada", "jornadas"],
}
SINONIMOS_GENEROS = {
    "stand-up": ["standup", "stand up", "humor", "humorista", "humoristas"],
    "electronica": ["electro", "techno", "musica electronica"],
    "clasica": ["musica clasica", "orquesta", "sinfonica"],
    "urbano": ["reggaeton", "regueton"],
    "futbol": ["fulbo", "futbolero"],
    "basquet": ["basket", "basquetbol", "basketball"],
    "voley": ["voleibol", "volley"],
    "infantil": ["chicos", "ninos", "para chicos", "para ninos"],
    "tecnologia": ["tech", "programacion", "software"],
    "gastronomia": ["comida", "cocina"],
    "folklore": ["folclore", "folklorico"],
    "musical": ["musicales"],
}
FECHAS = [
    ("proximo_finde", ["proximo finde", "proximo fin de semana", "el finde que viene", "el fin de semana que viene"]),
    ("este_finde", ["este finde", "este fin de semana", "el finde", "el fin de semana", "finde", "fin de semana"]),
    ("esta_semana", ["esta semana"]),
    ("este_mes", ["este mes"]),
    ("hoy", ["hoy", "esta noche", "hoy a la noche"]),
    ("manana", ["manana", "pasado manana"]),
]
DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIA_NOMBRADO = re.compile(r"\b(?:el\s+|este\s+)?(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b")
FECHA_NUMERICA = re.compile(r"\b(?:el\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
FECHA_CON_MES = re.compile(
    r"\b(?:el\s+)?(\d{1,2})\s+de\s+(" + "|".join(MESES) + r"|setiembre)(?:\s+(?:de\s+|del\s+)?(\d{4}))?\b"
)
RELLENO = {
    "que", "eventos", "evento", "hay", "de", "del", "en", "la", "el", "los", "las", "un", "una", "para", "y", "o",
    "a", "al", "algun", "alguna", "algo", "quiero", "ver", "busco", "buscar", "donde", "cuando", "me", "con", "por",
    "mostrame", "mostra", "decime", "hay", "tenes", "tienen", "sobre", "se", "puede",
}


def _contiene(texto: str, frase: str) -> re.Match | None:
    return re.search(rf"(?<![\w-]){re.escape(frase)}(?![\w-])", texto)


def _quitar(texto: str, coincidencia: re.Match) -> str:
    return texto[: coincidencia.start()] + " " + texto[coincidencia.end():]


class InterpreteDiccionario:
    nombre = "diccionario"

    def interpretar(self, q: str, catalogo: Catalogo, hoy) -> InterpretacionCruda:
        texto = normalizar(q)
        cruda = InterpretacionCruda()

        fecha = FECHA_NUMERICA.search(texto) or FECHA_CON_MES.search(texto)
        if fecha:
            mes = fecha.group(2)
            mes = int(mes) if mes.isdigit() else MESES.index(mes.replace("setiembre", "septiembre")) + 1
            dia, anio = int(fecha.group(1)), fecha.group(3)
            anio = int(anio) + (2000 if len(anio) == 2 else 0) if anio else hoy.year
            try:
                elegida = date(anio, mes, dia)
                if not fecha.group(3) and elegida < hoy:
                    elegida = elegida.replace(year=anio + 1)
                cruda.cuando, cruda.fecha = "fecha", elegida.isoformat()
            except ValueError:
                pass
            texto = _quitar(texto, fecha)
        if cruda.cuando is None:
            dia = DIA_NOMBRADO.search(texto)
            if dia:
                # El proximo dia con ese nombre; si es hoy, hoy.
                adelante = (DIAS_SEMANA.index(dia.group(1)) - hoy.weekday()) % 7
                cruda.cuando, cruda.fecha = "fecha", (hoy + timedelta(days=adelante)).isoformat()
                texto = _quitar(texto, dia)
        if cruda.cuando is None:
            for cuando, frases in FECHAS:
                coincidencia = next((m for f in frases if (m := _contiene(texto, f))), None)
                if coincidencia:
                    cruda.cuando = cuando
                    texto = _quitar(texto, coincidencia)
                    break

        # Frases mas largas primero: "obra de teatro" antes que "teatro", "la plata" antes que "plata".
        candidatos: list[tuple[str, str, str]] = []
        for clave, nombre in catalogo.localidades.items():
            candidatos.append((clave, "localidad", nombre))
        for codigo, nombre in catalogo.tipos.items():
            for frase in {codigo, normalizar(nombre), *SINONIMOS_TIPOS.get(codigo, [])}:
                candidatos.append((normalizar(frase), "tipo", codigo))
        for codigo, genero in catalogo.generos.items():
            for frase in {normalizar(codigo), normalizar(genero.nombre), *SINONIMOS_GENEROS.get(codigo, [])}:
                candidatos.append((normalizar(frase), "genero", codigo))
        candidatos.sort(key=lambda c: len(c[0]), reverse=True)

        for frase, clase, valor in candidatos:
            coincidencia = _contiene(texto, frase)
            if not coincidencia:
                continue
            if clase == "localidad" and cruda.localidad is None:
                cruda.localidad = valor
            elif clase == "tipo" and valor not in cruda.tipos:
                cruda.tipos.append(valor)
            elif clase == "genero" and valor not in cruda.generos:
                cruda.generos.append(valor)
            else:
                continue
            texto = _quitar(texto, coincidencia)

        significativas = [p for p in texto.split() if p not in RELLENO]
        cruda.texto = " ".join(significativas)
        cruda.reconocidas = _participantes(significativas, catalogo)
        return cruda


def _participantes(palabras: list[str], catalogo: Catalogo) -> list[str]:
    """Las palabras que forman, seguidas y sin relleno, el nombre completo de un participante.
    Los nombres mas largos primero: "los piojos tributo" no se parte en "los piojos" + "tributo"."""
    nombres = {tuple(p for p in clave.split() if p not in RELLENO) for clave in catalogo.participantes}
    usadas = [False] * len(palabras)
    for nombre in sorted((n for n in nombres if n), key=len, reverse=True):
        for i in range(len(palabras) - len(nombre) + 1):
            tramo = slice(i, i + len(nombre))
            if tuple(palabras[tramo]) == nombre and not any(usadas[tramo]):
                usadas[tramo] = [True] * len(nombre)
    return [p for p, usada in zip(palabras, usadas) if usada]
