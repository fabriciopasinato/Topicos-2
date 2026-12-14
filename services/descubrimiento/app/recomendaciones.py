"""Calculo de «Para vos» sin LLM (design §5): pesos de las senales, perfil,
afinidades, puntaje, motivo y eleccion final. Funciones puras: no tocan la base,
el indice ni la cache, asi se prueban solas."""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from app.catalogo import Catalogo
from app.senales import SenalBusqueda, SenalEvento
from app.textos import normalizar

PESO_COMPRA = 3.0
PESO_VISTA_MAXIMO = 2.0
VIDA_MEDIA_DIAS = 30.0
PESO_AFINIDAD_GENERO = 0.15
PESO_AFINIDAD_LOCALIDAD = 0.05
SIMILITUD_MOTIVO = 0.5
LIMITE = 6
POR_MOTIVO = 2


def decaimiento(instante: datetime, ahora: datetime) -> float:
    """La mitad cada 30 dias."""
    dias = max(0.0, (ahora - instante).total_seconds() / 86400)
    return 0.5 ** (dias / VIDA_MEDIA_DIAS)


def peso(senal: SenalEvento, ahora: datetime) -> float:
    if senal.clase == "compra":
        base = PESO_COMPRA
    else:
        base = min(PESO_VISTA_MAXIMO, 1.0 + 0.5 * (senal.veces - 1))
    return base * decaimiento(senal.instante, ahora)


# --- Afinidades ---------------------------------------------------------------------------


def _normalizado(valores: dict[str, float]) -> dict[str, float]:
    maximo = max(valores.values(), default=0.0)
    return {k: v / maximo for k, v in valores.items()} if maximo > 0 else {}


@dataclass
class Afinidades:
    """Cuanto le interesa al cliente cada genero, categoria y localidad, de 0 a 1."""

    generos: dict[str, float] = field(default_factory=dict)
    tipos: dict[str, float] = field(default_factory=dict)
    localidades: dict[str, float] = field(default_factory=dict)  # por localidad normalizada
    # Solo las busquedas: para el motivo "Por tus busquedas de ...".
    generos_buscados: dict[str, float] = field(default_factory=dict)
    tipos_buscados: dict[str, float] = field(default_factory=dict)
    localidades_buscadas: dict[str, str] = field(default_factory=dict)  # clave -> como se escribio

    def de_genero(self, generos: list[str]) -> float:
        return max((self.generos.get(g, 0.0) for g in generos), default=0.0)

    def de_localidad(self, localidad: str | None) -> float:
        return self.localidades.get(normalizar(localidad), 0.0) if localidad else 0.0

    @property
    def vacias(self) -> bool:
        return not (self.generos or self.tipos or self.localidades)


def afinidades(eventos: list[SenalEvento], busquedas: list[SenalBusqueda], ahora: datetime) -> Afinidades:
    generos, tipos, localidades = defaultdict(float), defaultdict(float), defaultdict(float)
    g_buscados, t_buscados, l_buscadas, nombres_localidad = defaultdict(float), defaultdict(float), defaultdict(float), {}

    def sumar(peso_senal, sus_generos, su_tipo, su_localidad, buscada=False):
        for g in sus_generos:
            generos[g] += peso_senal
            if buscada:
                g_buscados[g] += peso_senal
        if su_tipo:
            tipos[su_tipo] += peso_senal
            if buscada:
                t_buscados[su_tipo] += peso_senal
        if su_localidad:
            clave = normalizar(su_localidad)
            localidades[clave] += peso_senal
            if buscada:
                l_buscadas[clave] += peso_senal
                nombres_localidad.setdefault(clave, su_localidad)

    for s in eventos:
        sumar(peso(s, ahora), s.generos, s.tipo, s.localidad)
    for b in busquedas:
        p = decaimiento(b.instante, ahora)
        for t in b.tipos:
            tipos[t] += p
            t_buscados[t] += p
        sumar(p, b.generos, None, b.localidad, buscada=True)

    lb = _normalizado(l_buscadas)
    return Afinidades(
        _normalizado(generos), _normalizado(tipos), _normalizado(localidades),
        _normalizado(g_buscados), _normalizado(t_buscados),
        {k: nombres_localidad[k] for k in sorted(lb, key=lambda k: -lb[k])},
    )


# --- Perfil y similitud ----------------------------------------------------------------------


def coseno(a: list[float], b: list[float]) -> float:
    producto = sum(x * y for x, y in zip(a, b))
    normas = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return producto / normas if normas else 0.0


def perfil(ponderados: list[tuple[float, list[float]]]) -> list[float] | None:
    """Promedio ponderado de los vectores de los eventos comprados y vistos."""
    total = sum(p for p, _ in ponderados)
    if not ponderados or total <= 0:
        return None
    dim = len(ponderados[0][1])
    return [sum(p * v[i] for p, v in ponderados) / total for i in range(dim)]


def puntaje(similitud: float, generos: list[str], localidad: str | None, af: Afinidades) -> float:
    return similitud + PESO_AFINIDAD_GENERO * af.de_genero(generos) + PESO_AFINIDAD_LOCALIDAD * af.de_localidad(localidad)


# --- Motivo -------------------------------------------------------------------------------


def motivo_de_senal(senal: SenalEvento) -> str:
    if senal.clase == "compra":
        return f"Porque compraste entradas para {senal.nombre}"
    return f"Porque viste {senal.nombre}"


def motivo_por_busquedas(generos: list[str], tipo: str | None, localidad: str | None, af: Afinidades,
                         catalogo: Catalogo) -> str | None:
    """El genero buscado del evento con mas afinidad; si no, su categoria o su localidad
    buscadas. None si ninguna busqueda coincide con el evento."""
    def nombre_genero(g):
        return catalogo.generos[g].nombre if g in catalogo.generos else g

    propios = [g for g in generos if g in af.generos_buscados]
    if propios:
        return f"Por tus búsquedas de {nombre_genero(max(propios, key=lambda g: af.generos_buscados[g]))}"
    if tipo and tipo in af.tipos_buscados:
        return f"Por tus búsquedas de {catalogo.tipos.get(tipo, tipo)}"
    if localidad and normalizar(localidad) in af.localidades_buscadas:
        return f"Por tus búsquedas en {af.localidades_buscadas[normalizar(localidad)]}"
    # Ninguna busqueda coincide con el evento: nombrar otra seria un motivo falso.
    return None


def motivo(vector: list[float] | None, generos: list[str], tipo: str | None, localidad: str | None,
           senales_con_vector: list[tuple[SenalEvento, list[float]]], af: Afinidades, catalogo: Catalogo) -> str:
    """La senal (compra o vista) mas parecida al recomendado; si ninguna supera 0,5,
    las busquedas que coinciden con el evento. Si tampoco, igual la senal mas parecida."""
    mejor, similitud = None, -1.0
    if vector is not None and senales_con_vector:
        # Empate de similitud: gana la compra, y despues la senal mas reciente.
        similitud, _, _, mejor = max(
            ((coseno(vector, v), s.clase == "compra", s.instante, s) for s, v in senales_con_vector),
            key=lambda t: t[:3],
        )
    if mejor is not None and similitud > SIMILITUD_MOTIVO:
        return motivo_de_senal(mejor)
    por_busquedas = motivo_por_busquedas(generos, tipo, localidad, af, catalogo)
    if por_busquedas:
        return por_busquedas
    if mejor is not None:
        return motivo_de_senal(mejor)
    return "Por lo que te interesa"


# --- Eleccion final -------------------------------------------------------------------------


def elegir(candidatos: list[dict], limite: int = LIMITE, por_motivo: int = POR_MOTIVO) -> list[dict]:
    """Los mejores `limite`, en el orden recibido, con no mas de `por_motivo` por motivo."""
    elegidos, usados = [], defaultdict(int)
    for c in candidatos:
        if usados[c["motivo"]] >= por_motivo:
            continue
        usados[c["motivo"]] += 1
        elegidos.append(c)
        if len(elegidos) == limite:
            break
    return elegidos
