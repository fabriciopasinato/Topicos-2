"""Fixtures de descubrimiento.

- Los tests de integracion usan un Weaviate de test SIN modelo (docker-compose.test.yml
  o el servicio del CI) y un embedder falso determinístico.
- Redis de test en una base propia (2), para no chocar con el gateway ni con auth.
- Nunca se llama a un proveedor de LLM real.
- Las senales van a una base cuyo nombre termina en "_test" (TEST_DATABASE_URL), nunca a
  la de desarrollo. `senales` corre cada test dentro de una transaccion que se revierte;
  `senales_reales` usa conexiones reales (para concurrencia) y limpia con TRUNCATE.
"""

import os
from datetime import date
from pathlib import Path

import pytest
import redis
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.busqueda import Descubrimiento
from app.cache import Cache
from app.catalogo import desde_eventos
from app.config import Settings
from app.indice import Indice
from app.db import crear_engine
from app.senales import Senales
from app.servicios import Servicios
from app.sync import EstadoCompartido, Sincronizador
from tests.falsos import GENEROS, TIPOS, EmbedderFalso, FuentesFalsas

SERVICIO_DIR = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://descubrimiento:descubrimiento_test@localhost:5433/descubrimiento_db_test",
)
if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
    pytest.exit("Los tests solo corren contra una base '*_test'.", returncode=2)

WEAVIATE_HOST = os.environ.get("TEST_WEAVIATE_HOST", "localhost")
WEAVIATE_HTTP = int(os.environ.get("TEST_WEAVIATE_HTTP_PORT", "8081"))
WEAVIATE_GRPC = int(os.environ.get("TEST_WEAVIATE_GRPC_PORT", "50052"))
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL_DESCUBRIMIENTO", "redis://localhost:6380/2")
ZONA = "America/Argentina/Buenos_Aires"


@pytest.fixture
def catalogo():
    return desde_eventos(TIPOS, GENEROS).con_localidades(["La Plata", "Berisso", "Rosario"])


@pytest.fixture
def hoy():
    return date(2026, 12, 6)  # domingo


@pytest.fixture(scope="session")
def _indice_sesion():
    indice = Indice.conectar(WEAVIATE_HOST, WEAVIATE_HTTP, WEAVIATE_GRPC)
    yield indice
    indice.cerrar()


@pytest.fixture
def indice(_indice_sesion):
    _indice_sesion.borrar_todo()
    _indice_sesion.asegurar_colecciones()
    yield _indice_sesion
    _indice_sesion.borrar_todo()


@pytest.fixture
def redis_cliente():
    cliente = redis.Redis.from_url(TEST_REDIS_URL, socket_timeout=1, socket_connect_timeout=1)
    cliente.flushdb()
    yield cliente
    cliente.flushdb()
    cliente.close()


@pytest.fixture
def cache(redis_cliente):
    return Cache(redis_cliente)


@pytest.fixture
def cache_caida():
    """Redis que no responde (puerto cerrado)."""
    cliente = redis.Redis(host="127.0.0.1", port=1, socket_timeout=0.2, socket_connect_timeout=0.2)
    return Cache(cliente)


# --- Base de senales ---------------------------------------------------------------------


@pytest.fixture(scope="session")
def alembic_config():
    from alembic.config import Config

    cfg = Config(str(SERVICIO_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVICIO_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    return cfg


@pytest.fixture(scope="session")
def engine(alembic_config):
    from alembic import command

    command.upgrade(alembic_config, "head")
    eng = crear_engine(TEST_DATABASE_URL)
    yield eng
    eng.dispose()


@pytest.fixture
def senales(engine):
    """Senales dentro de una transaccion que se revierte al terminar el test."""
    conexion = engine.connect()
    transaccion = conexion.begin()
    try:
        yield Senales(lambda: Session(bind=conexion, join_transaction_mode="create_savepoint",
                                      expire_on_commit=False))
    finally:
        transaccion.rollback()
        conexion.close()


@pytest.fixture
def senales_reales(engine):
    """Conexiones reales con commits visibles entre ellas (tests de concurrencia)."""
    yield Senales(sessionmaker(engine, expire_on_commit=False))
    with engine.begin() as conexion:
        conexion.execute(text("TRUNCATE vistas, busquedas, compras, historial_borrado"))


@pytest.fixture
def senales_caidas():
    """Base que no responde (puerto cerrado)."""
    return Senales.desde_url("postgresql+psycopg://nadie:nada@127.0.0.1:1/nada_test")


@pytest.fixture
def embedder():
    return EmbedderFalso()


@pytest.fixture
def fuentes():
    return FuentesFalsas()


@pytest.fixture
def estado():
    return EstadoCompartido()


@pytest.fixture
def sincronizador(indice, embedder, fuentes, cache, estado):
    return Sincronizador(indice, embedder, fuentes, cache, estado, margen_s=30, lote=50)


class InterpreteFalso:
    """Devuelve lo que se le indique y cuenta las llamadas."""

    nombre = "llm"

    def __init__(self, respuesta=None, origen="llm"):
        from app.interpretacion import InterpretacionCruda

        self.respuesta = respuesta or InterpretacionCruda()
        self.origen = origen
        self.llamadas = 0
        self.cliente = type("C", (), {"disponible": lambda self: True, "nombre": "falso", "modelo": "falso"})()

    def interpretar_con_origen(self, q, catalogo, hoy):
        self.llamadas += 1
        return self.respuesta, self.origen


def crear_servicios_de_test(indice, embedder, cache, estado, sincronizador, interprete=None, proveedor="local",
                            senales=None):
    settings = Settings(llm_proveedor=proveedor, sync_activa=False)
    d = Descubrimiento(indice, embedder, cache, estado, interprete, proveedor, "falso", ZONA)
    return Servicios(settings, indice, embedder, cache, estado, sincronizador, d, interprete, senales)
