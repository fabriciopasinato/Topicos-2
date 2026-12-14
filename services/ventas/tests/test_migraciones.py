import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

TABLAS = {
    "inventario_eventos", "tickets", "reservas", "ordenes", "orden_items", "idempotency_keys", "devoluciones",
}


def test_migracion_aplica_y_revierte(engine, alembic_config):
    try:
        command.downgrade(alembic_config, "base")
        assert TABLAS.isdisjoint(inspect(engine).get_table_names())
        command.upgrade(alembic_config, "head")
        assert TABLAS <= set(inspect(engine).get_table_names())
    finally:
        command.upgrade(alembic_config, "head")


def test_migracion_0002_conserva_inventarios_existentes(engine, alembic_config):
    """Un inventario recibido antes de 0002 queda sin fecha, no cancelado y en
    version 0, asi sigue vendiendose como antes."""
    try:
        command.downgrade(alembic_config, "0001")
        with engine.begin() as conexion:
            conexion.execute(text("INSERT INTO inventario_eventos (evento_id) VALUES (999)"))
        command.upgrade(alembic_config, "head")
        with engine.connect() as conexion:
            fila = conexion.execute(
                text("SELECT fecha_inicio, cancelado, version FROM inventario_eventos WHERE evento_id = 999")
            ).one()
        assert fila == (None, False, 0)

        command.downgrade(alembic_config, "0001")
        columnas = {c["name"] for c in inspect(engine).get_columns("inventario_eventos")}
        assert columnas.isdisjoint({"fecha_inicio", "cancelado", "version"})
    finally:
        command.upgrade(alembic_config, "head")
        with engine.begin() as conexion:
            conexion.execute(text("DELETE FROM inventario_eventos WHERE evento_id = 999"))


def test_indice_unico_rechaza_asiento_numerado_duplicado(db_session):
    fila = ("INSERT INTO tickets (evento_id, zona_id, tipo_zona, fila, numero, precio) "
            "VALUES (1, 1, 'numerada', 'A', 1, 100)")
    db_session.execute(text(fila))
    with pytest.raises(IntegrityError):
        db_session.execute(text(fila))


def test_tickets_generales_no_chocan_con_el_indice_unico(db_session):
    general = ("INSERT INTO tickets (evento_id, zona_id, tipo_zona, precio) "
               "VALUES (1, 2, 'general', 50)")
    db_session.execute(text(general))
    db_session.execute(text(general))
    assert db_session.scalar(text("SELECT count(*) FROM tickets")) == 2


def test_migracion_0003_aplica_y_revierte_a_0002(engine, alembic_config):
    try:
        command.downgrade(alembic_config, "0002")
        assert "devoluciones" not in inspect(engine).get_table_names()
        command.upgrade(alembic_config, "head")
        assert "devoluciones" in inspect(engine).get_table_names()
    finally:
        command.upgrade(alembic_config, "head")


def test_indice_unico_parcial_devoluciones_permite_rechazadas_y_bloquea_duplicadas(db_session):
    db_session.execute(text("INSERT INTO reservas (id, user_id, evento_id, cantidad, hasta, estado) "
                            "VALUES (1, 20, 1, 1, now() + interval '5 minutes', 'pagada')"))
    db_session.execute(text("INSERT INTO ordenes (id, user_id, reserva_id, total) VALUES (1, 20, 1, 100)"))
    db_session.execute(text("INSERT INTO tickets (id, evento_id, zona_id, tipo_zona, fila, numero, precio, estado, orden_id) "
                            "VALUES (1, 1, 10, 'numerada', 'A', 1, 100, 'vendido', 1)"))
    db_session.execute(text("INSERT INTO orden_items (id, orden_id, ticket_id, precio, secreto) "
                            "VALUES (1, 1, 1, 100, repeat('a', 64))"))

    # Multiples rechazadas para el mismo orden_item_id estan permitidas.
    db_session.execute(text("INSERT INTO devoluciones (orden_item_id, orden_id, ticket_id, user_id, estado) "
                            "VALUES (1, 1, 1, 20, 'rechazada')"))
    db_session.execute(text("INSERT INTO devoluciones (orden_item_id, orden_id, ticket_id, user_id, estado) "
                            "VALUES (1, 1, 1, 20, 'rechazada')"))
    # Una pendiente es valida, una segunda pendiente choca con uq_devoluciones_item_activa.
    db_session.execute(text("INSERT INTO devoluciones (orden_item_id, orden_id, ticket_id, user_id, estado) "
                            "VALUES (1, 1, 1, 20, 'pendiente')"))
    with pytest.raises(IntegrityError):
        db_session.execute(text("INSERT INTO devoluciones (orden_item_id, orden_id, ticket_id, user_id, estado) "
                                "VALUES (1, 1, 1, 20, 'pendiente')"))


def test_migracion_0004_calcula_el_estado_de_venta_existente(engine, alembic_config):
    """Inventarios anteriores: uno con todo vendido queda agotado, otro con el 95 %
    queda en ultimas y uno sin ventas queda disponible."""
    try:
        command.downgrade(alembic_config, "0003")
        with engine.begin() as c:
            for evento_id, total, vendidos in ((1, 10, 10), (2, 20, 19), (3, 5, 0)):
                c.execute(text("INSERT INTO inventario_eventos (evento_id) VALUES (:e)"), {"e": evento_id})
                for n in range(total):
                    c.execute(
                        text("INSERT INTO tickets (evento_id, zona_id, tipo_zona, precio, estado) "
                             "VALUES (:e, 1, 'general', 10, :s)"),
                        {"e": evento_id, "s": "vendido" if n < vendidos else "disponible"},
                    )
        command.upgrade(alembic_config, "head")
        with engine.connect() as c:
            estados = dict(c.execute(text("SELECT evento_id, estado_venta FROM inventario_eventos")).all())
        assert estados == {1: "agotado", 2: "ultimas", 3: "disponible"}

        command.downgrade(alembic_config, "0003")
        columnas = {col["name"] for col in inspect(engine).get_columns("inventario_eventos")}
        assert "estado_venta" not in columnas
    finally:
        command.upgrade(alembic_config, "head")
        with engine.begin() as c:
            c.execute(text("TRUNCATE inventario_eventos, tickets RESTART IDENTITY CASCADE"))


def test_estado_de_venta_invalido(db_session):
    db_session.execute(text("INSERT INTO inventario_eventos (evento_id) VALUES (77)"))
    with pytest.raises(IntegrityError):
        db_session.execute(text("UPDATE inventario_eventos SET estado_venta = 'sold-out' WHERE evento_id = 77"))


def test_migracion_0005_indices_del_feed_de_compras(engine, alembic_config):
    def indices():
        i = inspect(engine)
        return {x["name"] for t in ("ordenes", "devoluciones") for x in i.get_indexes(t)}

    try:
        command.downgrade(alembic_config, "0004")
        assert indices().isdisjoint({"ix_ordenes_created_at", "ix_devoluciones_resuelto_at"})
        command.upgrade(alembic_config, "head")
        assert {"ix_ordenes_created_at", "ix_devoluciones_resuelto_at"} <= indices()
    finally:
        command.upgrade(alembic_config, "head")


def test_migracion_0006_da_un_secreto_propio_a_cada_item_ya_comprado(engine, alembic_config):
    try:
        command.downgrade(alembic_config, "0005")
        with engine.begin() as c:
            c.execute(text("INSERT INTO reservas (id, user_id, evento_id, cantidad, hasta, estado) "
                           "VALUES (1, 20, 1, 2, now(), 'pagada')"))
            c.execute(text("INSERT INTO ordenes (id, user_id, reserva_id, total) VALUES (1, 20, 1, 200)"))
            for n in (1, 2):
                c.execute(text("INSERT INTO tickets (id, evento_id, zona_id, tipo_zona, fila, numero, precio, estado, orden_id) "
                               "VALUES (:n, 1, 10, 'numerada', 'A', :n, 100, 'vendido', 1)"), {"n": n})
                c.execute(text("INSERT INTO orden_items (id, orden_id, ticket_id, precio) VALUES (:n, 1, :n, 100)"),
                          {"n": n})
        command.upgrade(alembic_config, "head")
        with engine.connect() as c:
            secretos = c.execute(text("SELECT secreto FROM orden_items ORDER BY id")).scalars().all()
        assert len(secretos) == 2 and secretos[0] != secretos[1]
        assert all(len(s) == 64 and int(s, 16) >= 0 for s in secretos)
        assert not next(col for col in inspect(engine).get_columns("orden_items") if col["name"] == "secreto")["nullable"]

        command.downgrade(alembic_config, "0005")
        assert "secreto" not in {col["name"] for col in inspect(engine).get_columns("orden_items")}
    finally:
        command.upgrade(alembic_config, "head")
        with engine.begin() as c:
            c.execute(text("TRUNCATE reservas, ordenes, tickets, orden_items RESTART IDENTITY CASCADE"))
