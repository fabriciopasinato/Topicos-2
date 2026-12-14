"""Modelos SQLAlchemy de ventas: la UNICA fuente de verdad de que esta
disponible, reservado o vendido.

Un ticket por entrada, tanto en zonas numeradas (fila + numero) como en zonas
generales (sin fila ni numero). Asi el vencimiento de reservas funciona igual
para todas las zonas.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint, false, func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

DISPONIBLE = "disponible"
RESERVADO = "reservado"
VENDIDO = "vendido"

ACTIVA = "activa"
PAGADA = "pagada"
CANCELADA = "cancelada"

DEVOLUCION_PENDIENTE = "pendiente"
DEVOLUCION_APROBADA = "aprobada"
DEVOLUCION_RECHAZADA = "rechazada"
ESTADOS_DEVOLUCION = (DEVOLUCION_PENDIENTE, DEVOLUCION_APROBADA, DEVOLUCION_RECHAZADA)

# Estado de venta del evento: independiente de su ciclo de vida (que es de eventos).
VENTA_DISPONIBLE = "disponible"
VENTA_ULTIMAS = "ultimas"
VENTA_AGOTADO = "agotado"


class InventarioEvento(Base):
    """Marca que el inventario de un evento ya fue recibido (idempotencia).
    fecha_inicio y cancelado son copia de eventos: solo los cambia eventos."""

    __tablename__ = "inventario_eventos"
    __table_args__ = (
        CheckConstraint(
            "estado_venta IN ('disponible', 'ultimas', 'agotado')", name="ck_inventario_eventos_estado_venta"
        ),
        Index("ix_inventario_eventos_estado_venta_at", "estado_venta_at", "evento_id"),
    )

    evento_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Nula en inventarios anteriores a este dato: sin fecha no se cierra la venta.
    fecha_inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelado: Mapped[bool] = mapped_column(Boolean, server_default=false(), default=False)
    version: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    # Lo recalcula ventas despues de cada pago y devolucion aprobada; alimenta el
    # feed interno que lee descubrimiento.
    estado_venta: Mapped[str] = mapped_column(String(20), server_default=VENTA_DISPONIBLE, default=VENTA_DISPONIBLE)
    estado_venta_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Reserva(Base):
    __tablename__ = "reservas"
    __table_args__ = (
        CheckConstraint("estado IN ('activa', 'pagada', 'cancelada')", name="ck_reservas_estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    evento_id: Mapped[int] = mapped_column(Integer)
    cantidad: Mapped[int] = mapped_column(Integer)
    # "Vencida" no se guarda: es estado 'activa' con hasta < now().
    hasta: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    estado: Mapped[str] = mapped_column(String(20), default=ACTIVA)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Orden(Base):
    __tablename__ = "ordenes"
    # Feed de compras de descubrimiento: se lee por instante de la orden.
    __table_args__ = (Index("ix_ordenes_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    reserva_id: Mapped[int] = mapped_column(ForeignKey("reservas.id"), unique=True)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint("estado IN ('disponible', 'reservado', 'vendido')", name="ck_tickets_estado"),
        CheckConstraint("tipo_zona IN ('numerada', 'general')", name="ck_tickets_tipo_zona"),
        # Un asiento numerado existe una sola vez por zona.
        Index(
            "uq_tickets_asiento_numerado", "evento_id", "zona_id", "fila", "numero",
            unique=True, postgresql_where=text("tipo_zona = 'numerada'"),
        ),
        Index("ix_tickets_zona_estado", "zona_id", "estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[int] = mapped_column(Integer, index=True)
    zona_id: Mapped[int] = mapped_column(Integer)
    tipo_zona: Mapped[str] = mapped_column(String(20))
    fila: Mapped[str | None] = mapped_column(String(10))
    numero: Mapped[int | None] = mapped_column(Integer)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    estado: Mapped[str] = mapped_column(String(20), default=DISPONIBLE)
    reserva_id: Mapped[int | None] = mapped_column(ForeignKey("reservas.id"), index=True)
    reservado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    orden_id: Mapped[int | None] = mapped_column(ForeignKey("ordenes.id"), index=True)


class OrdenItem(Base):
    __tablename__ = "orden_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("ordenes.id", ondelete="CASCADE"), index=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    # Firma los codigos de acceso de esta compra. Es por item y no por ticket: un
    # ticket revendido tiene que invalidar los codigos del comprador anterior.
    secreto: Mapped[str] = mapped_column(String(64))


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(String(255))
    request_hash: Mapped[str] = mapped_column(String(64))
    reserva_id: Mapped[int | None] = mapped_column(ForeignKey("reservas.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Devolucion(Base):
    __tablename__ = "devoluciones"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'aprobada', 'rechazada')",
            name="ck_devoluciones_estado",
        ),
        # A lo sumo una solicitud activa (pendiente o aprobada) por compra de ticket.
        Index(
            "uq_devoluciones_item_activa", "orden_item_id",
            unique=True, postgresql_where=text("estado IN ('pendiente', 'aprobada')"),
        ),
        Index("ix_devoluciones_estado_created", "estado", "created_at"),
        # Feed de compras de descubrimiento: las aprobadas se leen por instante de resolucion.
        Index("ix_devoluciones_resuelto_at", "resuelto_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    orden_item_id: Mapped[int] = mapped_column(ForeignKey("orden_items.id"), index=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("ordenes.id"), index=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    estado: Mapped[str] = mapped_column(String(20), default=DEVOLUCION_PENDIENTE, server_default=DEVOLUCION_PENDIENTE)
    motivo: Mapped[str | None] = mapped_column(String(500))
    nota_resolucion: Mapped[str | None] = mapped_column(String(500))
    resuelto_por: Mapped[int | None] = mapped_column(Integer)
    resuelto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
