"""Contadores de la cache, contra el Redis de test."""

from concurrent.futures import ThreadPoolExecutor

from app.cache import FALLOS_INTERPRETACION


def test_contar_suma_de_a_uno(cache):
    cache.contar(FALLOS_INTERPRETACION)
    cache.contar(FALLOS_INTERPRETACION)
    assert cache.contador(FALLOS_INTERPRETACION) == 2


def test_contar_en_paralelo_no_pierde_cuentas(cache):
    with ThreadPoolExecutor(max_workers=20) as hilos:
        list(hilos.map(lambda _: cache.contar(FALLOS_INTERPRETACION), range(20)))
    assert cache.contador(FALLOS_INTERPRETACION) == 20


def test_contar_con_redis_caido_no_falla(cache_caida):
    cache_caida.contar(FALLOS_INTERPRETACION)
    assert cache_caida.contador(FALLOS_INTERPRETACION) == 0
