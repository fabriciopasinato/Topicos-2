"""Indices para el feed de compras de descubrimiento (por instante de la orden y de la devolucion)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_ordenes_created_at", "ordenes", ["created_at"])
    op.create_index("ix_devoluciones_resuelto_at", "devoluciones", ["resuelto_at"])


def downgrade() -> None:
    op.drop_index("ix_devoluciones_resuelto_at", table_name="devoluciones")
    op.drop_index("ix_ordenes_created_at", table_name="ordenes")
