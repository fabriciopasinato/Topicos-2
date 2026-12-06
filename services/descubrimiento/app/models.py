"""Senales de cada cliente (design §1). Solo ids, conteos, filtros e instantes:
nunca el texto de una busqueda.

Las vistas y las compras guardan tambien la categoria, los generos y la localidad
del evento al momento de la senal: si el evento sale del indice (cancelado o
terminado) sigue aportando sus generos a las afinidades, aunque no su vector."""

from datetime import datetime

from sqlalchemy import ARRAY, DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class _DatosDelEvento:
    nombre: Mapped[str | None] = mapped_column(String(200))
    tipo: Mapped[str | None] = mapped_column(String(50))
    generos: Mapped[list[str]] = mapped_column(ARRAY(String(50)), nullable=False, server_default="{}")
    localidad: Mapped[str | None] = mapped_column(String(120))


class Vista(_DatosDelEvento, Base):
    __tablename__ = "vistas"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evento_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    veces: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    primera_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    ultima_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (Index("ix_vistas_user_ultima", "user_id", "ultima_at"),)


class Busqueda(Base):
    __tablename__ = "busquedas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tipos: Mapped[list[str]] = mapped_column(ARRAY(String(50)), nullable=False, server_default="{}")
    generos: Mapped[list[str]] = mapped_column(ARRAY(String(50)), nullable=False, server_default="{}")
    localidad: Mapped[str | None] = mapped_column(String(120))
    creada_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (Index("ix_busquedas_user_creada", "user_id", "creada_at"),)


class Compra(_DatosDelEvento, Base):
    """Un movimiento del feed de ventas: +n entradas (compra) o -1 (devolucion aprobada).
    Las entradas vigentes de un cliente en un evento son SUM(tickets)."""

    __tablename__ = "compras"

    movimiento_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    evento_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tickets: Mapped[int] = mapped_column(Integer, nullable=False)
    instante: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (Index("ix_compras_user", "user_id"),)


class HistorialBorrado(Base):
    __tablename__ = "historial_borrado"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    borrado_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
