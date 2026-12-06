"""Senales de los clientes en descubrimiento_db: compras desde el feed de ventas,
vistas, historial y limpieza (design §1, §2 y §6)."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.cache import CLAVE_CURSOR
from app.senales import BaseNoDisponible
from app.sync import Sincronizador
from tests.falsos import ahora

pytestmark = pytest.mark.weaviate

CLIENTE = 20
OTRO = 21


@pytest.fixture
def sinc(indice, embedder, fuentes, cache, estado, senales):
    return Sincronizador(indice, embedder, fuentes, cache, estado, margen_s=30, lote=2, senales=senales)


def _compras(senales, user_id=CLIENTE):
    return {s.evento_id: s.veces for s in senales.de_cliente(user_id, ahora(), 180).eventos if s.clase == "compra"}


# --- Compras desde el feed de ventas ---------------------------------------------------------

def test_compra_nueva_se_incorpora_con_los_datos_del_evento(sinc, fuentes, senales, cache):
    fuentes.evento(1, nombre="Rock en el Estadio", generos=["rock"], localidad="La Plata")
    fuentes.compra(CLIENTE, 1, 2)
    sinc.ciclo()

    [senal] = senales.de_cliente(CLIENTE, ahora(), 180).eventos
    assert (senal.clase, senal.evento_id, senal.veces) == ("compra", 1, 2)
    assert (senal.nombre, senal.tipo, senal.generos, senal.localidad) == ("Rock en el Estadio", "recital", ["rock"], "La Plata")
    assert senales.de_cliente(CLIENTE, ahora(), 180).comprados == {1}
    assert cache.version_usuario(CLIENTE) == 1
    assert cache.version_usuario(OTRO) == 0


def test_releer_el_mismo_periodo_no_duplica(sinc, fuentes, senales, cache, redis_cliente):
    fuentes.evento(1)
    for _ in range(3):
        fuentes.compra(CLIENTE, 1, 1)  # 3 movimientos: paginas de 2
    sinc.ciclo()
    sinc.ciclo()  # relee el margen
    redis_cliente.delete(CLAVE_CURSOR.format(fuente="compras"))
    sinc.ciclo()  # cursor perdido: relee todo
    assert _compras(senales) == {1: 3}
    assert cache.version_usuario(CLIENTE) == 3  # una vez por movimiento nuevo, no por relectura


def test_devolucion_total_deja_de_contar_como_compra(sinc, fuentes, senales):
    fuentes.evento(1)
    fuentes.compra(CLIENTE, 1, 2)
    fuentes.compra(CLIENTE, 1, -1)
    sinc.ciclo()
    assert _compras(senales) == {1: 1}
    fuentes.compra(CLIENTE, 1, -1)
    sinc.ciclo()
    assert _compras(senales) == {}
    assert senales.de_cliente(CLIENTE, ahora(), 180).comprados == set()


def test_ventas_caido_no_avanza_el_cursor_ni_frena_los_eventos(sinc, fuentes, senales, cache, indice):
    fuentes.evento(1)
    fuentes.compra(CLIENTE, 1, 1)
    fuentes.ventas_caido = True
    assert sinc.ciclo() is True
    assert indice.obtener(1) is not None
    assert cache.cursor("compras") is None and _compras(senales) == {}

    fuentes.ventas_caido = False
    sinc.ciclo()
    assert _compras(senales) == {1: 1}


def test_base_caida_no_frena_el_indice(indice, embedder, fuentes, cache, estado, senales_caidas):
    sinc = Sincronizador(indice, embedder, fuentes, cache, estado, senales=senales_caidas)
    fuentes.evento(1)
    fuentes.compra(CLIENTE, 1, 1)
    assert sinc.ciclo() is True
    assert indice.obtener(1) is not None
    assert cache.cursor("compras") is None


def test_compra_de_un_evento_fuera_del_indice_se_guarda_sin_datos(sinc, fuentes, senales):
    fuentes.compra(CLIENTE, 99, 1)
    sinc.ciclo()
    [senal] = senales.de_cliente(CLIENTE, ahora(), 180).eventos
    assert (senal.evento_id, senal.nombre, senal.generos) == (99, None, [])


# --- Vistas ----------------------------------------------------------------------------------

def test_vistas_repetidas_suman_veces(senales):
    t0 = ahora()
    for minutos in (0, 5, 10):
        senales.registrar_vista(CLIENTE, 7, {"nombre": "X", "generos": ["rock"]}, t0 + timedelta(minutes=minutos))
    [senal] = senales.de_cliente(CLIENTE, t0 + timedelta(minutes=11), 180).eventos
    assert (senal.clase, senal.veces, senal.instante) == ("vista", 3, t0 + timedelta(minutes=10))


def test_dos_vistas_simultaneas_dejan_una_fila_con_dos(senales_reales):
    barrera = threading.Barrier(2)
    errores = []

    def ver():
        try:
            barrera.wait()
            senales_reales.registrar_vista(CLIENTE, 7, {"nombre": "X"}, ahora())
        except Exception as error:  # noqa: BLE001
            errores.append(error)

    hilos = [threading.Thread(target=ver) for _ in range(2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert errores == []
    [senal] = senales_reales.de_cliente(CLIENTE, ahora(), 180).eventos
    assert senal.veces == 2


def test_base_caida_levanta_base_no_disponible(senales_caidas):
    with pytest.raises(BaseNoDisponible):
        senales_caidas.registrar_vista(CLIENTE, 7, {}, ahora())
    assert senales_caidas.disponible() is False


# --- Historial, borrado y limpieza ---------------------------------------------------------

def test_borrar_el_historial_deja_de_usar_compras_anteriores(senales):
    t0 = ahora() - timedelta(days=2)
    senales.guardar_compra({"movimiento_id": "o:1:1", "user_id": CLIENTE, "evento_id": 1, "tickets": 1,
                            "instante": t0}, {})
    senales.registrar_vista(CLIENTE, 2, {}, t0)
    senales.registrar_busqueda(CLIENTE, [], ["rock"], None, t0)
    senales.borrar_historial(CLIENTE, ahora() - timedelta(days=1))

    despues = senales.de_cliente(CLIENTE, ahora(), 180)
    assert despues.vacias
    assert despues.comprados == {1}  # igual no se le recomienda lo que ya compro
    assert senales.historial(CLIENTE)["vistas"] == 0

    senales.registrar_vista(CLIENTE, 3, {}, ahora())
    assert [s.evento_id for s in senales.de_cliente(CLIENTE, ahora(), 180).eventos] == [3]


def test_senales_de_mas_de_180_dias_no_cuentan_y_se_limpian(senales):
    viejo = ahora() - timedelta(days=200)
    senales.registrar_vista(CLIENTE, 1, {}, viejo)
    senales.registrar_busqueda(CLIENTE, ["teatro"], [], None, viejo)
    senales.registrar_vista(CLIENTE, 2, {}, ahora())
    assert [s.evento_id for s in senales.de_cliente(CLIENTE, ahora(), 180).eventos] == [2]
    assert senales.de_cliente(CLIENTE, ahora(), 180).busquedas == []

    assert senales.limpiar(ahora() - timedelta(days=180)) == 2
    assert senales.historial(CLIENTE)["vistas"] == 1


def test_el_ciclo_limpia_una_vez_por_dia(sinc, senales):
    senales.registrar_vista(CLIENTE, 1, {}, ahora() - timedelta(days=200))
    sinc.ciclo()
    assert senales.historial(CLIENTE)["vistas"] == 0
    senales.registrar_vista(CLIENTE, 1, {}, ahora() - timedelta(days=200))
    sinc.ciclo()  # menos de un dia despues: no vuelve a limpiar
    assert senales.historial(CLIENTE)["vistas"] == 1
