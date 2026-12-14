from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator


# Las 24 jurisdicciones (mismos valores que valida auth en el registro).
PROVINCIAS = (
    "Buenos Aires", "Ciudad Autónoma de Buenos Aires", "Catamarca", "Chaco", "Chubut", "Córdoba",
    "Corrientes", "Entre Ríos", "Formosa", "Jujuy", "La Pampa", "La Rioja", "Mendoza", "Misiones",
    "Neuquén", "Río Negro", "Salta", "San Juan", "San Luis", "Santa Cruz", "Santa Fe",
    "Santiago del Estero", "Tierra del Fuego", "Tucumán",
)
Provincia = Literal[PROVINCIAS]  # type: ignore[valid-type]

MAX_GENEROS = 5


class RecintoIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=200)
    direccion: str = Field(default="", max_length=300)
    localidad: str = Field(min_length=1, max_length=100)
    provincia: Provincia

    @field_validator("localidad")
    @classmethod
    def _localidad_limpia(cls, localidad: str) -> str:
        limpia = " ".join(localidad.split())
        if not limpia:
            raise ValueError("la localidad no puede estar vacia")
        return limpia


class RecintoOut(BaseModel):
    id: int
    nombre: str
    direccion: str
    # Vacias en los recintos creados antes de este dato.
    localidad: str | None = None
    provincia: str | None = None


class TipoEventoOut(BaseModel):
    codigo: str
    nombre: str


class GeneroResumen(BaseModel):
    codigo: str
    nombre: str


class GeneroOut(GeneroResumen):
    tipos: list[str]  # categorias en las que se usa; vacia = solo `otro`


def _generos_validos(generos: list[str] | None) -> list[str] | None:
    if generos is None:
        return generos
    limpios = [g.strip() for g in generos]
    if any(not g for g in limpios):
        raise ValueError("los generos no pueden estar vacios")
    if len(set(limpios)) != len(limpios):
        raise ValueError("los generos no pueden repetirse")
    return limpios


class OrganizadorOut(BaseModel):
    id: int
    nombre: str


class ParticipanteOut(BaseModel):
    id: int
    nombre: str


class EventoIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=200)
    fecha: AwareDatetime
    recinto_id: int
    tipo: str = Field(min_length=1, max_length=30)
    organizador: str = Field(max_length=200)
    participantes: list[str] = Field(default=[], max_length=50)
    descripcion: str = Field(default="", max_length=5000)
    generos: list[str] = Field(default=[], max_length=MAX_GENEROS)

    @field_validator("generos")
    @classmethod
    def _generos_sin_repetir(cls, generos):
        return _generos_validos(generos)


class EventoPatch(BaseModel):
    """La fecha no se edita aca: se reprograma, porque hay que avisar a ventas."""

    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=5000)
    tipo: str | None = Field(default=None, min_length=1, max_length=30)
    organizador: str | None = Field(default=None, max_length=200)
    participantes: list[str] | None = Field(default=None, max_length=50)
    generos: list[str] | None = Field(default=None, max_length=MAX_GENEROS)
    recinto_id: int | None = None

    @field_validator("generos")
    @classmethod
    def _generos_sin_repetir(cls, generos):
        return _generos_validos(generos)

    @model_validator(mode="before")
    @classmethod
    def _sin_fecha(cls, datos):
        if isinstance(datos, dict) and "fecha" in datos:
            raise ValueError("la fecha no se edita: se cambia con POST /eventos/{id}/reprogramar")
        return datos


class SectorIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)


class ZonaIn(BaseModel):
    """Zona numerada: `filas` + `asientos_por_fila`. Zona general: `capacidad`."""

    nombre: str = Field(min_length=1, max_length=100)
    tipo: Literal["numerada", "general"]
    precio: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    capacidad: int | None = Field(default=None, gt=0, le=100_000)
    filas: list[str] | None = None
    asientos_por_fila: int | None = Field(default=None, gt=0, le=500)

    @field_validator("filas")
    @classmethod
    def _filas_validas(cls, filas):
        if filas is None:
            return filas
        limpias = [f.strip() for f in filas]
        if not limpias or any(not f or len(f) > 10 for f in limpias) or len(set(limpias)) != len(limpias):
            raise ValueError("filas debe ser una lista no vacia de identificadores unicos")
        return limpias

    @model_validator(mode="after")
    def _segun_tipo(self):
        if self.tipo == "numerada" and (not self.filas or not self.asientos_por_fila):
            raise ValueError("una zona numerada requiere filas y asientos_por_fila")
        if self.tipo == "general" and not self.capacidad:
            raise ValueError("una zona general requiere capacidad mayor a 0")
        return self


class AsientoOut(BaseModel):
    id: int
    fila: str
    numero: int


class ZonaOut(BaseModel):
    id: int
    nombre: str
    tipo: str
    capacidad: int
    precio: float
    asientos: list[AsientoOut] = []


class SectorOut(BaseModel):
    id: int
    nombre: str
    zonas: list[ZonaOut] = []


class EventoResumen(BaseModel):
    id: int
    nombre: str
    fecha: datetime
    estado: str
    owner_id: int
    recinto: RecintoOut
    tipo: str
    organizador: OrganizadorOut | None
    participantes: list[ParticipanteOut] = []
    generos: list[GeneroResumen] = []


class OperacionPendienteOut(BaseModel):
    tipo: str
    fecha: datetime | None = None
    created_at: datetime
    intentos: int


class EventoPropio(EventoResumen):
    operaciones_pendientes: list[OperacionPendienteOut] = []


class EventoDetalle(EventoResumen):
    descripcion: str = ""
    sectores: list[SectorOut] = []
    operaciones_pendientes: list[OperacionPendienteOut] = []


class ReprogramacionIn(BaseModel):
    fecha: AwareDatetime


class RecintoIndice(BaseModel):
    nombre: str
    localidad: str | None
    provincia: str | None


class EventoIndice(BaseModel):
    """Lo que necesita el indice de busqueda de descubrimiento (red interna)."""

    id: int
    nombre: str
    descripcion: str
    estado: str  # el guardado (borrador, publicado, cancelado): finalizado lo filtra la fecha
    fecha: datetime
    tipo: str
    generos: list[str]
    organizador: str | None
    participantes: list[str]
    recinto: RecintoIndice
    actualizado_at: datetime
