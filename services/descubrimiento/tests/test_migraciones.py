from alembic import command
from sqlalchemy import inspect

TABLAS = {"vistas", "busquedas", "compras", "historial_borrado"}


def test_migracion_aplica_y_revierte_sobre_base_vacia(engine, alembic_config):
    try:
        command.downgrade(alembic_config, "base")
        assert TABLAS.isdisjoint(inspect(engine).get_table_names())
        command.upgrade(alembic_config, "head")
        assert TABLAS <= set(inspect(engine).get_table_names())
        indices = {i["name"] for t in TABLAS for i in inspect(engine).get_indexes(t)}
        assert {"ix_vistas_user_ultima", "ix_busquedas_user_creada", "ix_compras_user"} <= indices
    finally:
        command.upgrade(alembic_config, "head")
