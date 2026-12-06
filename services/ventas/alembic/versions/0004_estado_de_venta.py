"""Estado de venta del evento (disponible, ultimas, agotado) y su instante de cambio

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mismo valor que UMBRAL_ULTIMAS por defecto: solo se usa para los inventarios existentes.
UMBRAL_ULTIMAS = 0.9


def upgrade() -> None:
    op.add_column(
        "inventario_eventos",
        sa.Column("estado_venta", sa.String(20), nullable=False, server_default="disponible"),
    )
    op.add_column(
        "inventario_eventos",
        sa.Column("estado_venta_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_check_constraint(
        "ck_inventario_eventos_estado_venta", "inventario_eventos",
        "estado_venta IN ('disponible', 'ultimas', 'agotado')",
    )
    op.create_index("ix_inventario_eventos_estado_venta_at", "inventario_eventos", ["estado_venta_at", "evento_id"])

    # Solo cuentan los tickets pagados: las reservas vencen solas.
    op.execute(f"""
        UPDATE inventario_eventos i SET estado_venta = CASE
            WHEN c.vendidos >= c.total THEN 'agotado'
            WHEN c.vendidos >= c.total * {UMBRAL_ULTIMAS} THEN 'ultimas'
            ELSE 'disponible' END
        FROM (
            SELECT evento_id, count(*) AS total, count(*) FILTER (WHERE estado = 'vendido') AS vendidos
            FROM tickets GROUP BY evento_id
        ) c
        WHERE c.evento_id = i.evento_id AND c.total > 0
    """)


def downgrade() -> None:
    op.drop_index("ix_inventario_eventos_estado_venta_at", table_name="inventario_eventos")
    op.drop_constraint("ck_inventario_eventos_estado_venta", "inventario_eventos", type_="check")
    op.drop_column("inventario_eventos", "estado_venta_at")
    op.drop_column("inventario_eventos", "estado_venta")
