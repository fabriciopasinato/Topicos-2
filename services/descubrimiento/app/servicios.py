"""Arma las dependencias del servicio a partir de la configuracion."""

from dataclasses import dataclass, field

import redis

from app.busqueda import Descubrimiento
from app.cache import Cache
from app.config import Settings
from app.embeddings import ClienteEmbeddings
from app.fuentes import Fuentes
from app.indice import Indice
from app.llm import crear_interprete
from app.para_vos import ParaVos
from app.senales import Senales
from app.sync import EstadoCompartido, Sincronizador


@dataclass
class Servicios:
    settings: Settings
    indice: Indice
    embedder: object
    cache: Cache
    estado: EstadoCompartido
    sincronizador: Sincronizador
    descubrimiento: Descubrimiento
    interprete: object | None = None
    senales: Senales | None = None  # None: DATABASE_URL sin configurar
    para_vos: ParaVos | None = None
    cerrar: list = field(default_factory=list)

    def __post_init__(self):
        if self.para_vos is None:
            self.para_vos = ParaVos(self.indice, self.cache, self.senales, self.estado, self.settings.senales_dias)


def crear_servicios(settings: Settings) -> Servicios:
    indice = Indice.conectar(settings.weaviate_host, settings.weaviate_http_port, settings.weaviate_grpc_port)
    embedder = ClienteEmbeddings(settings.embeddings_url, settings.embeddings_modelo, settings.embeddings_timeout_s)
    redis_cliente = redis.Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1)
    cache = Cache(redis_cliente)
    estado = EstadoCompartido()
    fuentes = Fuentes(settings.eventos_url, settings.ventas_url, settings.fuentes_timeout_s)
    senales = Senales.desde_url(settings.database_url) if settings.database_url else None
    sincronizador = Sincronizador(indice, embedder, fuentes, cache, estado, settings.sync_margen_s, settings.sync_lote,
                                  senales, settings.senales_dias)
    interprete = crear_interprete(settings)
    descubrimiento = Descubrimiento(
        indice, embedder, cache, estado, interprete, settings.llm_proveedor, settings.modelo_llm(), settings.zona_horaria,
    )
    return Servicios(settings, indice, embedder, cache, estado, sincronizador, descubrimiento, interprete,
                     senales, cerrar=[indice.cerrar, redis_cliente.close])
