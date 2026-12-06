"""Generos por categoria, localidad de los recintos y actualizado_at para el indice de busqueda

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MUSICA = ("recital", "festival")

# (codigo, nombre, categorias). La categoria `otro` admite cualquier genero y
# se resuelve en codigo, sin filas.
GENEROS_INICIALES = [
    ("cumbia", "Cumbia", MUSICA),
    ("rock", "Rock", MUSICA),
    ("pop", "Pop", MUSICA),
    ("folklore", "Folklore", MUSICA),
    ("tango", "Tango", MUSICA),
    ("cuarteto", "Cuarteto", MUSICA),
    ("electronica", "Electrónica", MUSICA),
    ("jazz", "Jazz", MUSICA),
    ("clasica", "Clásica", MUSICA),
    ("reggae", "Reggae", MUSICA),
    ("trap", "Trap", MUSICA),
    ("urbano", "Urbano", MUSICA),
    ("drama", "Drama", ("teatro",)),
    ("comedia", "Comedia", ("teatro",)),
    ("musical", "Musical", ("teatro",)),
    ("infantil", "Infantil", ("teatro",)),
    ("stand-up", "Stand-up", ("teatro",)),
    ("danza", "Danza", ("teatro",)),
    ("futbol", "Fútbol", ("deporte",)),
    ("basquet", "Básquet", ("deporte",)),
    ("voley", "Vóley", ("deporte",)),
    ("rugby", "Rugby", ("deporte",)),
    ("tenis", "Tenis", ("deporte",)),
    ("automovilismo", "Automovilismo", ("deporte",)),
    ("tecnologia", "Tecnología", ("conferencia",)),
    ("negocios", "Negocios", ("conferencia",)),
    ("ciencia", "Ciencia", ("conferencia",)),
    ("educacion", "Educación", ("conferencia",)),
    ("gastronomia", "Gastronomía", ("conferencia",)),
]

FUNCION_TRIGGER = """
CREATE FUNCTION eventos_marcar_actualizado() RETURNS trigger AS $$
BEGIN
    NEW.actualizado_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql
"""


def upgrade() -> None:
    generos = op.create_table(
        "generos",
        sa.Column("codigo", sa.String(30), primary_key=True),
        sa.Column("nombre", sa.String(100), nullable=False),
    )
    genero_tipos = op.create_table(
        "genero_tipos",
        sa.Column("genero", sa.String(30), sa.ForeignKey("generos.codigo", ondelete="CASCADE"), primary_key=True),
        sa.Column("tipo", sa.String(30), sa.ForeignKey("tipos_evento.codigo", ondelete="CASCADE"), primary_key=True),
    )
    op.bulk_insert(generos, [{"codigo": c, "nombre": n} for c, n, _ in GENEROS_INICIALES])
    op.bulk_insert(genero_tipos, [{"genero": c, "tipo": t} for c, _, tipos in GENEROS_INICIALES for t in tipos])

    op.create_table(
        "evento_generos",
        sa.Column("evento_id", sa.Integer(), sa.ForeignKey("eventos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("genero", sa.String(30), sa.ForeignKey("generos.codigo"), primary_key=True),
    )
    op.create_index("ix_evento_generos_genero", "evento_generos", ["genero"])

    # Nulas solo por los recintos existentes: la API las exige en las altas.
    op.add_column("recintos", sa.Column("localidad", sa.String(100), nullable=True))
    op.add_column("recintos", sa.Column("provincia", sa.String(60), nullable=True))

    op.add_column(
        "eventos",
        sa.Column("actualizado_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_eventos_actualizado_at", "eventos", ["actualizado_at", "id"])
    op.execute(FUNCION_TRIGGER)
    op.execute(
        "CREATE TRIGGER tr_eventos_actualizado_at BEFORE UPDATE ON eventos "
        "FOR EACH ROW EXECUTE FUNCTION eventos_marcar_actualizado()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER tr_eventos_actualizado_at ON eventos")
    op.execute("DROP FUNCTION eventos_marcar_actualizado()")
    op.drop_index("ix_eventos_actualizado_at", table_name="eventos")
    op.drop_column("eventos", "actualizado_at")

    op.drop_column("recintos", "provincia")
    op.drop_column("recintos", "localidad")

    op.drop_index("ix_evento_generos_genero", table_name="evento_generos")
    op.drop_table("evento_generos")
    op.drop_table("genero_tipos")
    op.drop_table("generos")
