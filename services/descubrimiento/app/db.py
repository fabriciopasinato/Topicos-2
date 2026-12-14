"""Conexion a descubrimiento_db, la unica base durable del servicio (design §1)."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def crear_engine(url: str) -> Engine:
    # pool_pre_ping: si PostgreSQL se reinicio, descarta conexiones muertas y reconecta sola.
    # connect_timeout corto: con la base caida, para-vos responde 503 rapido y la vista no espera.
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})
