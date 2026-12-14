"""Interpretacion de una busqueda: el esquema que llena el LLM (o el diccionario)
y la validacion comun que la deja acotada al catalogo."""

import logging
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.catalogo import Catalogo
from app.fechas import CUANDOS, a_instantes, parsear_fecha, rango_de_dias

log = logging.getLogger("descubrimiento.interpretacion")


class InterpretacionCruda(BaseModel):
    """Lo que devuelve un interprete, antes de validar. Nada de esto es confiable."""

    texto: str = ""
    localidad: str | None = None
    cuando: str | None = None
    fecha: str | None = None
    tipos: list[str] = Field(default_factory=list)
    generos: list[str] = Field(default_factory=list)
    # Palabras de `texto` que forman el nombre de un participante: no son filtro ni
    # cuentan como sin reconocer. No pasa a la Interpretacion.
    reconocidas: list[str] = Field(default_factory=list)


@dataclass
class Interpretacion:
    texto: str = ""
    localidad: str | None = None
    cuando: str | None = None
    fecha: date | None = None
    desde: datetime | None = None
    hasta: datetime | None = None  # excluido: inicio del dia siguiente al ultimo
    tipos: list[str] = field(default_factory=list)
    generos: list[str] = field(default_factory=list)
    tipos_deducidos: bool = False
    descartados: list[str] = field(default_factory=list)

    def a_json(self) -> dict:
        datos = asdict(self)
        for clave in ("fecha", "desde", "hasta"):
            if datos[clave] is not None:
                datos[clave] = datos[clave].isoformat()
        return datos

    @classmethod
    def de_json(cls, datos: dict) -> "Interpretacion":
        datos = dict(datos)
        if datos.get("fecha"):
            datos["fecha"] = date.fromisoformat(datos["fecha"])
        for clave in ("desde", "hasta"):
            if datos.get(clave):
                datos[clave] = datetime.fromisoformat(datos[clave])
        return cls(**datos)


def _unicos(valores):
    vistos = []
    for v in valores:
        if v is not None and v not in vistos:
            vistos.append(v)
    return vistos


def validar(cruda: InterpretacionCruda, catalogo: Catalogo, hoy: date, zona: str) -> Interpretacion:
    """Deja solo valores del catalogo, deduce categorias y resuelve las fechas.

    - Un genero o categoria que no existe se descarta (y queda en el log).
    - Generos sin categoria: las categorias son las que admiten esos generos.
    - Categorias y generos incompatibles: se conservan las categorias y se
      descartan los generos que ninguna de ellas admite.
    - Las fechas relativas se convierten con la fecha de hoy del servidor."""
    descartados: list[str] = []

    tipos = []
    for valor in cruda.tipos:
        codigo = catalogo.codigo_tipo(valor)
        (tipos.append(codigo) if codigo else descartados.append(f"categoria:{valor}"))
    generos = []
    for valor in cruda.generos:
        codigo = catalogo.codigo_genero(valor)
        (generos.append(codigo) if codigo else descartados.append(f"genero:{valor}"))
    tipos, generos = _unicos(tipos), _unicos(generos)

    deducidos = False
    if generos and not tipos:
        tipos = catalogo.tipos_de(generos)
        deducidos = bool(tipos)
    elif generos and tipos:
        compatibles = [g for g in generos if any(catalogo.admite(t, g) for t in tipos)]
        descartados += [f"genero:{g} (no corresponde a {', '.join(tipos)})" for g in generos if g not in compatibles]
        generos = compatibles

    localidad = catalogo.localidad(cruda.localidad)
    if cruda.localidad and localidad is None:
        descartados.append(f"localidad:{cruda.localidad}")

    cuando = cruda.cuando if cruda.cuando in CUANDOS else None
    if cruda.cuando and cuando is None:
        descartados.append(f"cuando:{cruda.cuando}")
    fecha = parsear_fecha(cruda.fecha) if cuando == "fecha" else None
    dias = rango_de_dias(cuando, hoy, fecha)
    if cuando and dias is None:
        descartados.append(f"fecha:{cruda.fecha}")
        cuando = None
    desde, hasta = a_instantes(dias, zona) if dias else (None, None)

    if descartados:
        log.info("interpretacion: se descartaron %s", descartados)
    return Interpretacion(
        texto=" ".join(cruda.texto.split())[:300], localidad=localidad, cuando=cuando, fecha=fecha,
        desde=desde, hasta=hasta, tipos=tipos, generos=generos, tipos_deducidos=deducidos, descartados=descartados,
    )
