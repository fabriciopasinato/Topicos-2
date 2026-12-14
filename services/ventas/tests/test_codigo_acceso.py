"""Calculo del codigo de acceso: funciones puras, sin base."""

from datetime import UTC, datetime

from app import codigo_acceso as ca

SECRETO = "ab" * 32
OTRO_SECRETO = "cd" * 32
DURACION = 300
# 2026-12-20 21:00:00 UTC, multiplo exacto de 300: inicio de una ventana.
INICIO = 1_797_800_400.0


def test_inicio_es_borde_de_ventana():
    assert INICIO % DURACION == 0


def test_mismo_contenido_dentro_de_la_ventana():
    v1 = ca.ventana(INICIO, DURACION)
    v2 = ca.ventana(INICIO + DURACION - 0.001, DURACION)
    assert v1 == v2
    assert ca.contenido(SECRETO, 501, v1) == ca.contenido(SECRETO, 501, v2)


def test_contenido_distinto_en_la_ventana_siguiente():
    v = ca.ventana(INICIO, DURACION)
    assert ca.ventana(INICIO + DURACION, DURACION) == v + 1
    assert ca.contenido(SECRETO, 501, v) != ca.contenido(SECRETO, 501, v + 1)


def test_items_distintos_tienen_firmas_distintas():
    v = ca.ventana(INICIO, DURACION)
    assert ca.firma(SECRETO, 501, v) != ca.firma(OTRO_SECRETO, 502, v)
    # Aun con el mismo secreto, el id del item entra en la firma.
    assert ca.firma(SECRETO, 501, v) != ca.firma(SECRETO, 502, v)


def test_formato_del_contenido():
    v = ca.ventana(INICIO, DURACION)
    prefijo, item, ventana, firma = ca.contenido(SECRETO, 501, v).split(".")
    assert (prefijo, item, ventana) == ("TQ1", "501", str(v))
    assert len(firma) == 24 and firma.isalnum() and firma.isupper()


def test_la_firma_se_verifica_con_el_secreto():
    contenido = ca.contenido(SECRETO, 501, ca.ventana(INICIO, DURACION))
    _, item, ventana, firma = contenido.split(".")
    assert ca.firma(SECRETO, int(item), int(ventana)) == firma


def test_contenido_alterado_no_verifica():
    contenido = ca.contenido(SECRETO, 501, ca.ventana(INICIO, DURACION))
    _, item, ventana, firma = contenido.split(".")
    assert ca.firma(SECRETO, int(item), int(ventana) + 1) != firma
    assert ca.firma(SECRETO, int(item) + 1, int(ventana)) != firma
    assert ca.firma(OTRO_SECRETO, int(item), int(ventana)) != firma


def test_el_contenido_no_incluye_el_secreto():
    contenido = ca.contenido(SECRETO, 501, ca.ventana(INICIO, DURACION))
    assert SECRETO not in contenido.lower() and SECRETO[:16] not in contenido.lower()


def test_vencimiento_y_segundos_restantes():
    v = ca.ventana(INICIO + 117.4, DURACION)
    assert ca.vence_at(v, DURACION) == datetime.fromtimestamp(INICIO + DURACION, tz=UTC)
    assert ca.segundos_restantes(INICIO + 117.4, DURACION) == 183


def test_en_el_borde_exacto_empieza_una_ventana_entera():
    assert ca.segundos_restantes(INICIO, DURACION) == DURACION
    assert ca.vence_at(ca.ventana(INICIO, DURACION), DURACION) == datetime.fromtimestamp(INICIO + DURACION, tz=UTC)


def test_justo_antes_del_borde_queda_al_menos_un_segundo():
    assert ca.segundos_restantes(INICIO + DURACION - 0.2, DURACION) == 1
