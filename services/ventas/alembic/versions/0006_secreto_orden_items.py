"""Secreto por item comprado, para los codigos de acceso rotativos

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-14
"""
import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orden_items", sa.Column("secreto", sa.String(64), nullable=True))
    # Desde Python y no con random() de Postgres, que no es criptografico.
    conexion = op.get_bind()
    ids = conexion.execute(sa.text("SELECT id FROM orden_items WHERE secreto IS NULL")).scalars().all()
    for item_id in ids:
        conexion.execute(
            sa.text("UPDATE orden_items SET secreto = :s WHERE id = :i"),
            {"s": secrets.token_bytes(32).hex(), "i": item_id},
        )
    op.alter_column("orden_items", "secreto", nullable=False)


def downgrade() -> None:
    op.drop_column("orden_items", "secreto")
