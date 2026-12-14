"""Indice de eventos en Weaviate (vectores propios, sin modulos).

Cada evento es un objeto con UUID determinístico, uuid5(evento_id): procesar dos
veces el mismo evento escribe el mismo objeto."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import weaviate
from weaviate.classes.aggregate import GroupByAggregate
from weaviate.classes.config import Configure, DataType, Property, Tokenization
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter, MetadataQuery, Sort

log = logging.getLogger("descubrimiento.indice")

COLECCION = "Evento"
META = "IndiceMeta"
UUID_META = uuid.UUID(int=1)
ESPACIO = uuid.UUID("6f1b2c1e-2a43-4c5e-9e8b-7d2f3a9c0b11")

PUBLICADO = "publicado"
AGOTADO = "agotado"
LIMITE_GRUPOS = 10_000


def uuid_de(evento_id: int) -> uuid.UUID:
    return uuid.uuid5(ESPACIO, str(evento_id))


def _clave(propiedad: str, tipo=DataType.TEXT) -> Property:
    """Propiedad para filtrar exacto, fuera de la busqueda por palabras."""
    return Property(name=propiedad, data_type=tipo, tokenization=Tokenization.FIELD, index_searchable=False)


PROPIEDADES = [
    Property(name="evento_id", data_type=DataType.INT),
    Property(name="nombre", data_type=DataType.TEXT),
    Property(name="descripcion", data_type=DataType.TEXT),
    _clave("tipo"),
    Property(name="tipo_nombre", data_type=DataType.TEXT),
    _clave("generos", DataType.TEXT_ARRAY),
    Property(name="generos_texto", data_type=DataType.TEXT),
    Property(name="organizador", data_type=DataType.TEXT),
    Property(name="participantes", data_type=DataType.TEXT_ARRAY),
    Property(name="recinto", data_type=DataType.TEXT),
    Property(name="localidad", data_type=DataType.TEXT, index_searchable=False, tokenization=Tokenization.FIELD),
    _clave("localidad_clave"),
    Property(name="provincia", data_type=DataType.TEXT, index_searchable=False, tokenization=Tokenization.FIELD),
    Property(name="fecha", data_type=DataType.DATE),
    _clave("estado"),
    Property(name="actualizado_at", data_type=DataType.DATE),
    _clave("estado_venta"),
    Property(name="estado_venta_at", data_type=DataType.DATE),
]


@dataclass
class Resultado:
    propiedades: dict
    puntaje: float | None = None
    vector: list[float] | None = None


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _visibles(ahora: datetime | None = None) -> Filter:
    return Filter.by_property("estado").equal(PUBLICADO) & Filter.by_property("fecha").greater_than(ahora or _ahora())


def _comprables(ahora: datetime | None = None) -> Filter:
    """Visibles y no agotados: lo que se puede recomendar."""
    return _visibles(ahora) & Filter.by_property("estado_venta").not_equal(AGOTADO)


def _vector(objeto) -> list[float] | None:
    v = objeto.vector
    if isinstance(v, dict):
        v = v.get("default") or next(iter(v.values()), None)
    return list(v) if v else None


class Indice:
    def __init__(self, cliente: weaviate.WeaviateClient):
        self._cliente = cliente

    @classmethod
    def conectar(cls, host: str, http_port: int, grpc_port: int) -> "Indice":
        cliente = weaviate.connect_to_custom(
            http_host=host, http_port=http_port, http_secure=False,
            grpc_host=host, grpc_port=grpc_port, grpc_secure=False, skip_init_checks=True,
        )
        return cls(cliente)

    def cerrar(self) -> None:
        self._cliente.close()

    def listo(self) -> bool:
        try:
            if not self._cliente.is_connected():
                self._cliente.connect()
            return self._cliente.is_ready()
        except Exception:  # noqa: BLE001
            return False

    # --- Esquema ---------------------------------------------------------------------

    def asegurar_colecciones(self) -> None:
        if not self._cliente.collections.exists(COLECCION):
            self._cliente.collections.create(
                COLECCION,
                vector_config=Configure.Vectors.self_provided(),
                properties=PROPIEDADES,
            )
        if not self._cliente.collections.exists(META):
            self._cliente.collections.create(
                META,
                vector_config=Configure.Vectors.self_provided(),
                properties=[Property(name="modelo_embeddings", data_type=DataType.TEXT)],
            )

    def borrar_todo(self) -> None:
        for nombre in (COLECCION, META):
            if self._cliente.collections.exists(nombre):
                self._cliente.collections.delete(nombre)

    def modelo_embeddings(self) -> str | None:
        if not self._cliente.collections.exists(META):
            return None
        objeto = self._cliente.collections.get(META).query.fetch_object_by_id(UUID_META)
        return objeto.properties.get("modelo_embeddings") if objeto else None

    def guardar_modelo_embeddings(self, modelo: str) -> None:
        self.asegurar_colecciones()
        self._cliente.collections.get(META).data.insert_many(
            [DataObject(properties={"modelo_embeddings": modelo}, uuid=UUID_META)]
        )

    @property
    def _eventos(self):
        return self._cliente.collections.get(COLECCION)

    # --- Escritura ---------------------------------------------------------------------

    def obtener(self, evento_id: int) -> dict | None:
        objeto = self._eventos.query.fetch_object_by_id(uuid_de(evento_id))
        return dict(objeto.properties) if objeto else None

    def guardar(self, propiedades: dict, vector: list[float]) -> None:
        """Upsert: el lote con el mismo UUID reemplaza el objeto."""
        resultado = self._eventos.data.insert_many(
            [DataObject(properties=propiedades, uuid=uuid_de(propiedades["evento_id"]), vector=vector)]
        )
        if resultado.has_errors:
            raise RuntimeError(f"weaviate rechazo el evento {propiedades['evento_id']}: {resultado.errors}")

    def actualizar(self, evento_id: int, propiedades: dict) -> None:
        """Actualizacion parcial: no toca el vector."""
        self._eventos.data.update(uuid=uuid_de(evento_id), properties=propiedades)

    def borrar(self, evento_id: int) -> bool:
        """True solo si el evento estaba: Weaviate responde 204 aunque no exista, y la
        relectura del margen pediria borrar lo mismo en cada ciclo."""
        objetivo = uuid_de(evento_id)
        if not self._eventos.data.exists(objetivo):
            return False
        return bool(self._eventos.data.delete_by_id(objetivo))

    def contar(self) -> int:
        return self._eventos.aggregate.over_all(total_count=True).total_count or 0

    def _valores(self, propiedad: str) -> list[str]:
        # Sin limite, Weaviate devuelve como mucho 100 grupos.
        respuesta = self._eventos.aggregate.over_all(group_by=GroupByAggregate(prop=propiedad, limit=LIMITE_GRUPOS))
        return sorted(g.grouped_by.value for g in respuesta.groups if g.grouped_by.value)

    def localidades(self) -> list[str]:
        return self._valores("localidad")

    def participantes(self) -> list[str]:
        return self._valores("participantes")

    # --- Consultas -----------------------------------------------------------------------

    @staticmethod
    def filtros(desde=None, hasta=None, localidad_clave=None, tipos=None, generos=None, ahora=None) -> Filter:
        condicion = _visibles(ahora)
        if desde is not None:
            condicion &= Filter.by_property("fecha").greater_or_equal(desde)
        if hasta is not None:
            condicion &= Filter.by_property("fecha").less_than(hasta)
        if localidad_clave:
            condicion &= Filter.by_property("localidad_clave").equal(localidad_clave)
        if tipos:
            condicion &= Filter.by_property("tipo").contains_any(tipos)
        if generos:
            condicion &= Filter.by_property("generos").contains_any(generos)
        return condicion

    def buscar(self, texto: str, vector: list[float] | None, filtros: Filter, limite: int = 30) -> list[Resultado]:
        """Hibrida (palabras + vector, alpha 0,5). Sin vector, solo palabras (BM25)."""
        if vector is not None:
            respuesta = self._eventos.query.hybrid(
                query=texto, vector=vector, alpha=0.5, filters=filtros, limit=limite,
                return_metadata=MetadataQuery(score=True),
            )
        else:
            respuesta = self._eventos.query.bm25(
                query=texto, filters=filtros, limit=limite, return_metadata=MetadataQuery(score=True),
            )
            if not respuesta.objects:
                # Ninguna palabra coincide: igual se muestran los eventos que cumplen los filtros.
                respuesta = self._eventos.query.fetch_objects(filters=filtros, limit=limite)
        return [Resultado(dict(o.properties), o.metadata.score if o.metadata else None) for o in respuesta.objects]

    def relacionados(self, evento_id: int, limite: int = 6, ahora=None) -> list[Resultado] | None:
        """None si el evento no esta en el indice o ya no es visible."""
        objetivo = uuid_de(evento_id)
        objeto = self._eventos.query.fetch_object_by_id(objetivo)
        if objeto is None:
            return None
        p = objeto.properties
        momento = ahora or _ahora()
        if p.get("estado") != PUBLICADO or p.get("fecha") is None or p["fecha"] <= momento:
            return None
        filtros = (
            _visibles(momento)
            & Filter.by_property("estado_venta").not_equal(AGOTADO)
            & Filter.by_id().not_equal(objetivo)
        )
        respuesta = self._eventos.query.near_object(
            near_object=objetivo, filters=filtros, limit=limite, return_metadata=MetadataQuery(distance=True),
        )
        return [
            Resultado(dict(o.properties), 1 - o.metadata.distance if o.metadata and o.metadata.distance is not None else None)
            for o in respuesta.objects
        ]

    # --- Para vos ------------------------------------------------------------------------

    def con_vectores(self, evento_ids: list[int]) -> dict[int, Resultado]:
        """Los eventos que estan en el indice, con su vector (los que no estan, no vuelven)."""
        if not evento_ids:
            return {}
        respuesta = self._eventos.query.fetch_objects(
            filters=Filter.by_id().contains_any([uuid_de(i) for i in evento_ids]),
            limit=len(evento_ids), include_vector=True,
        )
        return {o.properties["evento_id"]: Resultado(dict(o.properties), None, _vector(o)) for o in respuesta.objects}

    def cercanos(self, vector: list[float], limite: int, ahora=None) -> list[Resultado]:
        """Eventos comprables mas parecidos a un vector, con su similitud y su vector."""
        respuesta = self._eventos.query.near_vector(
            near_vector=vector, filters=_comprables(ahora), limit=limite, include_vector=True,
            return_metadata=MetadataQuery(distance=True),
        )
        return [
            Resultado(dict(o.properties), 1 - o.metadata.distance if o.metadata and o.metadata.distance is not None else 0.0,
                      _vector(o))
            for o in respuesta.objects
        ]

    def proximos(self, *, generos=None, tipos=None, localidad_clave=None, limite: int = 40, ahora=None) -> list[Resultado]:
        """Eventos comprables de esos generos (o categorias, o localidad), por fecha."""
        condicion = _comprables(ahora)
        if generos:
            condicion &= Filter.by_property("generos").contains_any(generos)
        elif tipos:
            condicion &= Filter.by_property("tipo").contains_any(tipos)
        elif localidad_clave:
            condicion &= Filter.by_property("localidad_clave").equal(localidad_clave)
        respuesta = self._eventos.query.fetch_objects(
            filters=condicion, limit=limite, sort=Sort.by_property("fecha", ascending=True), include_vector=True,
        )
        return [Resultado(dict(o.properties), 0.0, _vector(o)) for o in respuesta.objects]
