"""Sincronizacion con feeds con cursor (design §2).

En cada ciclo (SYNC_INTERVALO_S) se lee una vez cada feed: los cambios de
eventos y del estado de venta (para el indice) y, si hay base de senales, las
compras y devoluciones de los clientes (para «Para vos»). La frecuencia la
decide este servicio, no el volumen de ventas. Si una fuente no responde, su
cursor no avanza y las otras se aplican igual. Una vez por dia se borran las
senales de clientes mas viejas que SENALES_DIAS."""

import logging
import threading
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone

from app.cache import Cache
from app.catalogo import Catalogo, desde_eventos
from app.embeddings import Embedder, EmbeddingsNoDisponible, texto_a_vectorizar
from app.fuentes import FuenteNoDisponible, Fuentes
from app.indice import PUBLICADO, Indice
from app.senales import BaseNoDisponible, Senales, datos_del_evento
from app.textos import normalizar

log = logging.getLogger("descubrimiento.sync")

INICIO = datetime(1970, 1, 1, tzinfo=timezone.utc)
CICLOS_POR_CATALOGO = 30  # el catalogo de categorias y generos cambia poco
LIMPIEZA_CADA = timedelta(days=1)

# Por feed: el campo que desempata la paginacion y el del instante.
CLAVES = {
    "eventos": ("id", "actualizado_at"),
    "ventas": ("evento_id", "estado_venta_at"),
    "compras": ("movimiento_id", "instante"),
}


def _instante(valor) -> datetime:
    return valor if isinstance(valor, datetime) else datetime.fromisoformat(valor)


class EstadoCompartido:
    """Lo que comparten la sincronizacion y las consultas: el catalogo vigente."""

    def __init__(self, catalogo: Catalogo | None = None):
        self.catalogo = catalogo or Catalogo()


class Sincronizador:
    def __init__(self, indice: Indice, embedder: Embedder, fuentes: Fuentes, cache: Cache,
                 estado: EstadoCompartido, margen_s: float = 30.0, lote: int = 200,
                 senales: Senales | None = None, senales_dias: int = 180):
        self.indice, self.embedder, self.fuentes, self.cache = indice, embedder, fuentes, cache
        self.estado = estado
        self.senales, self.senales_dias = senales, senales_dias
        self._ultima_limpieza: datetime | None = None
        self.margen = timedelta(seconds=margen_s)
        self.lote = lote
        self._lock = threading.Lock()
        self._ciclos = 0
        # Respaldo en memoria del ultimo estado de venta, por si Redis no responde.
        self._estados_venta: dict[int, tuple[str, datetime]] = {}

    # --- Catalogo -----------------------------------------------------------------------

    def refrescar_catalogo(self, forzar: bool = False) -> None:
        catalogo = self.estado.catalogo
        if forzar or not catalogo.generos or self._ciclos % CICLOS_POR_CATALOGO == 0:
            try:
                catalogo = desde_eventos(self.fuentes.tipos(), self.fuentes.generos())
            except FuenteNoDisponible as error:
                log.warning("no se pudo leer el catalogo de eventos (%s)", error)
        self.estado.catalogo = (catalogo.con_localidades(self.indice.localidades())
                                .con_participantes(self.indice.participantes()))

    # --- Ciclo -----------------------------------------------------------------------------

    def ciclo(self) -> bool:
        """Devuelve True si el indice cambio (y en ese caso sube la version de la cache)."""
        with self._lock:
            self.indice.asegurar_colecciones()
            self.refrescar_catalogo()
            self._ciclos += 1
            cambios = False
            feeds = [
                ("eventos", self.fuentes.cambios_eventos, self._aplicar_evento),
                ("ventas", self.fuentes.cambios_estado_venta, self._aplicar_estado_venta),
            ]
            if self.senales is not None:
                # Despues de eventos: una compra de un evento recien publicado ya lo encuentra en el indice.
                feeds.append(("compras", self.fuentes.compras_de_clientes, self._aplicar_compra))
            for fuente, pedir, procesar in feeds:
                try:
                    cambios |= self._leer_feed(fuente, pedir, procesar)
                except (FuenteNoDisponible, EmbeddingsNoDisponible, BaseNoDisponible) as error:
                    log.warning("sincronizacion de %s pospuesta: %s", fuente, error)
            if cambios:
                self.cache.subir_version()
                self.refrescar_catalogo()
            self._limpiar_senales_viejas()
            return cambios

    def _paginas(self, pedir: Callable, desde: datetime | None, clave_id: str,
                 clave_instante: str) -> Iterator[list[dict]]:
        despues_id = None
        while True:
            pagina = pedir(desde, despues_id, self.lote)
            yield pagina
            if len(pagina) < self.lote:
                return
            desde, despues_id = _instante(pagina[-1][clave_instante]), pagina[-1][clave_id]

    def _leer_feed(self, fuente: str, pedir: Callable, procesar: Callable[[dict], bool]) -> bool:
        """Se relee un margen hacia atras a proposito: una transaccion que empezo antes
        del cursor pero confirmo despues no se pierde, y el upsert idempotente hace
        inocuo el reproceso. Sin cursor (perdido o primera vez) se lee todo."""
        clave_id, clave_instante = CLAVES[fuente]
        cursor = self.cache.cursor(fuente)
        desde = cursor - self.margen if cursor else None
        maximo, cambios = cursor, False
        try:
            for pagina in self._paginas(pedir, desde, clave_id, clave_instante):
                for item in pagina:
                    cambios |= procesar(item)
                    instante = _instante(item[clave_instante])
                    maximo = instante if maximo is None or instante > maximo else maximo
        finally:
            # Avanza hasta lo ultimo aplicado, aunque una falla corte el ciclo a la mitad.
            if maximo is not None and maximo != cursor:
                self.cache.guardar_cursor(fuente, maximo)
        return cambios

    # --- Aplicar cambios ---------------------------------------------------------------------

    def _ultimo_estado_venta(self, evento_id: int, existente: dict | None) -> tuple[str, datetime]:
        candidatos = [c for c in (
            self.cache.estado_venta(evento_id),
            self._estados_venta.get(evento_id),
            (existente["estado_venta"], existente["estado_venta_at"]) if existente and existente.get("estado_venta_at") else None,
        ) if c]
        return max(candidatos, key=lambda c: c[1]) if candidatos else ("disponible", INICIO)

    def _aplicar_evento(self, item: dict) -> bool:
        evento_id = item["id"]
        if item["estado"] != PUBLICADO:
            # Borrador o cancelado: fuera del indice. Los finalizados quedan y los filtra la fecha.
            return self.indice.borrar(evento_id)
        existente = self.indice.obtener(evento_id)
        actualizado = _instante(item["actualizado_at"])
        if existente and existente.get("actualizado_at") and existente["actualizado_at"] >= actualizado:
            return False  # ya esta (o hay una version mas nueva)
        catalogo = self.estado.catalogo
        nombres_generos = {c: g.nombre for c, g in catalogo.generos.items()}
        estado_venta, estado_venta_at = self._ultimo_estado_venta(evento_id, existente)
        recinto = item.get("recinto") or {}
        propiedades = {
            "evento_id": evento_id,
            "nombre": item["nombre"],
            "descripcion": item.get("descripcion") or "",
            "tipo": item["tipo"],
            "tipo_nombre": catalogo.tipos.get(item["tipo"], item["tipo"]),
            "generos": item.get("generos", []),
            "generos_texto": ", ".join(nombres_generos.get(g, g) for g in item.get("generos", [])),
            "organizador": item.get("organizador") or "",
            "participantes": item.get("participantes", []),
            "recinto": recinto.get("nombre") or "",
            "localidad": recinto.get("localidad") or "",
            "localidad_clave": normalizar(recinto.get("localidad") or ""),
            "provincia": recinto.get("provincia") or "",
            "fecha": _instante(item["fecha"]),
            "estado": item["estado"],
            "actualizado_at": actualizado,
            "estado_venta": estado_venta,
            "estado_venta_at": estado_venta_at,
        }
        vector = self.embedder.vector(texto_a_vectorizar(item, nombres_generos, catalogo.tipos))
        self.indice.guardar(propiedades, vector)
        return True

    def _aplicar_estado_venta(self, item: dict) -> bool:
        """Solo cambian dos propiedades: el vector no se recalcula."""
        evento_id, estado, instante = item["evento_id"], item["estado_venta"], _instante(item["estado_venta_at"])
        conocido = self._ultimo_estado_venta(evento_id, None)
        if instante >= conocido[1]:
            self._estados_venta[evento_id] = (estado, instante)
            self.cache.guardar_estado_venta(evento_id, estado, instante)
        existente = self.indice.obtener(evento_id)
        if existente is None:
            return False  # se aplica cuando el evento entre al indice
        if existente.get("estado_venta_at") and existente["estado_venta_at"] >= instante:
            return False
        self.indice.actualizar(evento_id, {"estado_venta": estado, "estado_venta_at": instante})
        return True

    def _aplicar_compra(self, item: dict) -> bool:
        """Guarda el movimiento (idempotente por movimiento_id) con los datos del evento si
        esta en el indice. No cambia el indice: sube solo la version del cliente."""
        movimiento = {**item, "instante": _instante(item["instante"])}
        if self.senales.guardar_compra(movimiento, datos_del_evento(self.indice.obtener(item["evento_id"]))):
            self.cache.subir_version_usuario(item["user_id"])
        return False

    def _limpiar_senales_viejas(self) -> None:
        ahora = datetime.now(timezone.utc)
        if self.senales is None or (self._ultima_limpieza and ahora - self._ultima_limpieza < LIMPIEZA_CADA):
            return
        try:
            borradas = self.senales.limpiar(ahora - timedelta(days=self.senales_dias))
            self._ultima_limpieza = ahora
            if borradas:
                log.info("senales de mas de %s dias borradas: %s", self.senales_dias, borradas)
        except BaseNoDisponible as error:
            log.warning("limpieza de senales pospuesta: %s", error)

    # --- Reindexado completo --------------------------------------------------------------

    def reindexar(self, modelo_embeddings: str) -> int:
        with self._lock:
            self.indice.borrar_todo()
            self.cache.borrar_sincronizacion()
            self._estados_venta.clear()
        self.ciclo()
        self.indice.guardar_modelo_embeddings(modelo_embeddings)
        self.cache.subir_version()
        return self.indice.contar()


def bucle(sincronizador: Sincronizador, intervalo_s: float, parar: threading.Event) -> None:
    while not parar.is_set():
        try:
            sincronizador.ciclo()
        except Exception:  # noqa: BLE001
            log.exception("ciclo de sincronizacion fallido: se reintenta en el siguiente")
        parar.wait(intervalo_s)
