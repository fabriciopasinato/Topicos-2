"""Senales de los clientes: vistas, busquedas, compras y borrados del historial

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _datos_del_evento() -> list[sa.Column]:
    return [
        sa.Column("nombre", sa.String(200)),
        sa.Column("tipo", sa.String(50)),
        sa.Column("generos", postgresql.ARRAY(sa.String(50)), nullable=False, server_default="{}"),
        sa.Column("localidad", sa.String(120)),
    ]


def upgrade() -> None:
    op.create_table(
        "vistas",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("evento_id", sa.Integer(), primary_key=True),
        sa.Column("veces", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("primera_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("ultima_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        *_datos_del_evento(),
    )
    op.create_index("ix_vistas_user_ultima", "vistas", ["user_id", "ultima_at"])

    op.create_table(
        "busquedas",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("tipos", postgresql.ARRAY(sa.String(50)), nullable=False, server_default="{}"),
        sa.Column("generos", postgresql.ARRAY(sa.String(50)), nullable=False, server_default="{}"),
        sa.Column("localidad", sa.String(120)),
        sa.Column("creada_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_busquedas_user_creada", "busquedas", ["user_id", "creada_at"])

    op.create_table(
        "compras",
        sa.Column("movimiento_id", sa.String(80), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("evento_id", sa.Integer(), nullable=False),
        sa.Column("tickets", sa.Integer(), nullable=False),
        sa.Column("instante", sa.DateTime(timezone=True), nullable=False),
        *_datos_del_evento(),
    )
    op.create_index("ix_compras_user", "compras", ["user_id"])

    op.create_table(
        "historial_borrado",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("borrado_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("historial_borrado")
    op.drop_index("ix_compras_user", table_name="compras")
    op.drop_table("compras")
    op.drop_index("ix_busquedas_user_creada", table_name="busquedas")
    op.drop_table("busquedas")
    op.drop_index("ix_vistas_user_ultima", table_name="vistas")
    op.drop_table("vistas")
