"""Sincronizacion periodica de los dos feeds con cursor (design §2)."""

import threading
from datetime import timedelta

import pytest

from app.sync import EstadoCompartido, Sincronizador
from tests.falsos import ahora

pytestmark = pytest.mark.weaviate


def test_evento_publicado_entra_y_cancelado_sale(sincronizador, fuentes, indice, cache):
    fuentes.evento(1, nombre="La Delio Valdez", generos=["cumbia"])
    fuentes.evento(2, nombre="Borrador", estado="borrador")
    version = cache.version()

    assert sincronizador.ciclo() is True
    guardado = indice.obtener(1)
    assert (guardado["nombre"], guardado["generos"], guardado["localidad"]) == ("La Delio Valdez", ["cumbia"], "La Plata")
    assert (guardado["tipo_nombre"], guardado["generos_texto"], guardado["estado_venta"]) == ("Recital", "Cumbia", "disponible")
    assert indice.obtener(2) is None
    assert cache.version() == version + 1

    fuentes.cambiar(1, estado="cancelado")
    assert sincronizador.ciclo() is True
    assert indice.obtener(1) is None


def test_sin_cambios_no_sube_la_version(sincronizador, fuentes, cache):
    fuentes.evento(1)
    sincronizador.ciclo()
    version = cache.version()
    assert sincronizador.ciclo() is False
    assert cache.version() == version


def test_relectura_de_un_cancelado_no_sube_la_version(sincronizador, fuentes, cache):
    fuentes.evento(1)
    sincronizador.ciclo()
    fuentes.cambiar(1, estado="cancelado")
    assert sincronizador.ciclo() is True
    version = cache.version()
    assert sincronizador.ciclo() is False  # vuelve a leer el cancelado dentro del margen
    assert cache.version() == version


def test_relectura_del_margen_no_recalcula_el_vector(sincronizador, fuentes, embedder):
    fuentes.evento(1)
    sincronizador.ciclo()
    sincronizador.ciclo()  # vuelve a leer el evento (esta dentro del margen) y lo saltea
    assert embedder.llamadas == 1


def test_edicion_actualiza_el_indice(sincronizador, fuentes, indice):
    fuentes.evento(1, nombre="Antes")
    sincronizador.ciclo()
    fuentes.cambiar(1, nombre="Despues", participantes=["Ciro"])
    sincronizador.ciclo()
    assert (indice.obtener(1)["nombre"], indice.obtener(1)["participantes"]) == ("Despues", ["Ciro"])
    assert indice.contar() == 1


def test_evento_agotado_actualiza_su_estado_sin_recalcular_el_vector(sincronizador, fuentes, indice, embedder):
    fuentes.evento(1)
    sincronizador.ciclo()
    fuentes.estado_venta(1, "agotado")
    assert sincronizador.ciclo() is True
    assert indice.obtener(1)["estado_venta"] == "agotado"
    assert embedder.llamadas == 1


def test_estado_que_llega_antes_que_el_evento(sincronizador, fuentes, indice):
    fuentes.estado_venta(7, "agotado")
    assert sincronizador.ciclo() is False  # nada que mostrar todavia
    fuentes.evento(7)
    sincronizador.ciclo()
    assert indice.obtener(7)["estado_venta"] == "agotado"


def test_estado_pendiente_sin_redis_se_recuerda_en_memoria(indice, embedder, fuentes, cache_caida, estado):
    s = Sincronizador(indice, embedder, fuentes, cache_caida, estado, margen_s=30, lote=50)
    fuentes.estado_venta(7, "ultimas")
    s.ciclo()
    fuentes.evento(7)
    s.ciclo()
    assert indice.obtener(7)["estado_venta"] == "ultimas"


def test_gana_el_estado_de_venta_mas_nuevo(sincronizador, fuentes, indice):
    fuentes.evento(1)
    fuentes.estado_venta(1, "agotado")
    sincronizador.ciclo()
    # Un estado mas viejo que se relee (o llega tarde) no pisa al nuevo.
    fuentes.estado_venta(1, "ultimas", instante=ahora() - timedelta(seconds=10))
    sincronizador.ciclo()
    assert indice.obtener(1)["estado_venta"] == "agotado"


def test_ventas_caido_no_frena_los_eventos(sincronizador, fuentes, indice, cache):
    fuentes.ventas_caido = True
    fuentes.evento(1)
    fuentes.estado_venta(1, "agotado")
    assert sincronizador.ciclo() is True
    assert indice.obtener(1)["estado_venta"] == "disponible"
    assert cache.cursor("ventas") is None  # no avanzo
    assert cache.cursor("eventos") is not None

    fuentes.ventas_caido = False
    sincronizador.ciclo()
    assert indice.obtener(1)["estado_venta"] == "agotado"


def test_eventos_caido_no_frena_las_ventas(sincronizador, fuentes, indice):
    fuentes.evento(1)
    sincronizador.ciclo()
    fuentes.eventos_caido = True
    fuentes.estado_venta(1, "ultimas")
    sincronizador.ciclo()
    assert indice.obtener(1)["estado_venta"] == "ultimas"


def test_embeddings_caido_pospone_sin_perder_el_evento(sincronizador, fuentes, indice, embedder, cache):
    embedder.caido = True
    fuentes.evento(1)
    sincronizador.ciclo()
    assert indice.obtener(1) is None
    assert cache.cursor("eventos") is None

    embedder.caido = False
    sincronizador.ciclo()
    assert indice.obtener(1) is not None


def test_transaccion_que_confirma_tarde_entra_por_el_margen(sincronizador, fuentes, indice):
    fuentes.evento(1)
    sincronizador.ciclo()
    # Empezo antes del cursor y confirmo despues: su actualizado_at queda atras.
    item = fuentes.evento(2)
    item["actualizado_at"] = (ahora() - timedelta(seconds=10)).isoformat()
    sincronizador.ciclo()
    assert indice.obtener(2) is not None


def test_cursor_perdido_resincroniza_todo(sincronizador, fuentes, indice, redis_cliente, embedder):
    for evento_id in range(1, 4):
        fuentes.evento(evento_id)
    sincronizador.ciclo()
    redis_cliente.flushdb()
    fuentes.estado_venta(2, "agotado")

    pedidos = []
    original = fuentes.cambios_eventos
    fuentes.cambios_eventos = lambda desde, despues_id, limite: pedidos.append(desde) or original(desde, despues_id, limite)
    sincronizador.ciclo()
    assert pedidos[0] is None  # sin cursor, desde el principio
    assert indice.contar() == 3
    assert indice.obtener(2)["estado_venta"] == "agotado"
    assert embedder.llamadas == 3  # los que ya estaban no se recalculan


def test_paginado_de_los_feeds(indice, embedder, fuentes, cache, estado):
    s = Sincronizador(indice, embedder, fuentes, cache, estado, margen_s=30, lote=2)
    for evento_id in range(1, 6):
        fuentes.evento(evento_id)
    s.ciclo()
    assert indice.contar() == 5
    assert fuentes.consultas["eventos"] == 3  # 2 + 2 + 1


def test_dos_sincronizaciones_concurrentes_dejan_una_sola_copia(indice, embedder, fuentes, cache):
    """Dos replicas sincronizando a la vez: el UUID determinístico evita duplicados."""
    for evento_id in range(1, 11):
        fuentes.evento(evento_id, nombre=f"Evento {evento_id}")
    replicas = [Sincronizador(indice, embedder, fuentes, cache, EstadoCompartido(), lote=3) for _ in range(2)]
    barrera = threading.Barrier(2)
    errores = []

    def correr(s):
        barrera.wait()
        try:
            s.ciclo()
        except Exception as error:  # noqa: BLE001
            errores.append(error)

    hilos = [threading.Thread(target=correr, args=(s,)) for s in replicas]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=30)
    assert not errores
    assert indice.contar() == 10


def test_una_consulta_a_ventas_por_ciclo(sincronizador, fuentes):
    """El volumen de ventas no cambia la frecuencia: el feed solo trae cambios de estado."""
    for evento_id in range(1, 21):
        fuentes.evento(evento_id)
    for ciclo in range(3):
        sincronizador.ciclo()
    assert fuentes.consultas["ventas"] == 3


def test_el_catalogo_y_las_localidades_salen_de_eventos_y_del_indice(sincronizador, fuentes, estado):
    fuentes.evento(1, localidad="Berisso")
    sincronizador.ciclo()
    assert "cumbia" in estado.catalogo.generos
    assert estado.catalogo.localidad("berisso") == "Berisso"


def test_reindexar_desde_cero(sincronizador, fuentes, indice, cache, embedder):
    for evento_id in range(1, 4):
        fuentes.evento(evento_id)
    fuentes.estado_venta(3, "agotado")
    sincronizador.ciclo()
    version = cache.version()

    assert sincronizador.reindexar("modelo-falso") == 3
    assert indice.modelo_embeddings() == "modelo-falso"
    assert indice.obtener(3)["estado_venta"] == "agotado"
    assert embedder.llamadas == 6  # se recalculan todos
    assert cache.version() > version


def test_comando_reindexar(monkeypatch, sincronizador, fuentes, indice, embedder, cache, estado, capsys):
    from app import reindexar
    from tests.conftest import crear_servicios_de_test

    fuentes.evento(1)
    servicios = crear_servicios_de_test(indice, embedder, cache, estado, sincronizador)
    monkeypatch.setattr(reindexar, "crear_servicios", lambda settings: servicios)
    reindexar.main()
    assert "1 eventos" in capsys.readouterr().out
    assert indice.modelo_embeddings() == "modelo-falso"


def test_localidades_y_participantes_sin_el_tope_de_100_grupos(sincronizador, fuentes, indice):
    for i in range(1, 151):
        fuentes.evento(i, localidad=f"Localidad {i}", participantes=[f"Banda {i}"])
    sincronizador.ciclo()
    assert len(indice.localidades()) == 150
    assert len(indice.participantes()) == 150


def test_el_catalogo_tiene_los_participantes_del_indice(sincronizador, fuentes, estado):
    fuentes.evento(1, participantes=["Los Piojos", "La Renga"])
    sincronizador.ciclo()
    assert estado.catalogo.participantes == {"los piojos": "Los Piojos", "la renga": "La Renga"}

    fuentes.cambiar(1, estado="cancelado")
    sincronizador.ciclo()
    assert estado.catalogo.participantes == {}
