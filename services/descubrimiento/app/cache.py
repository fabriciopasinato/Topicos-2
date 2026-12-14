"""Cache y estado de la sincronizacion en Redis, con fail-open: si Redis no
responde, se sigue sin cache (y la falla queda en el log)."""

import json
import logging
from datetime import datetime

log = logging.getLogger("descubrimiento.cache")

CLAVE_VERSION = "desc:indice:version"
CLAVE_CURSOR = "desc:sync:cursor:{fuente}"
CLAVE_ESTADOS = "desc:sync:estado_venta"
CLAVE_VERSION_USUARIO = "desc:usuario:{user_id}:version"
CLAVE_METRICA = "desc:metricas:{metrica}"
ACIERTOS_INTERPRETACION = "interpretacion:aciertos"
FALLOS_INTERPRETACION = "interpretacion:fallos"

TTL_INTERPRETACION = 24 * 3600
TTL_BUSQUEDA = 5 * 60
TTL_RELACIONADOS = 30 * 60
TTL_PARA_VOS = 10 * 60


class Cache:
    def __init__(self, redis_cliente):
        self._r = redis_cliente

    def _seguro(self, operacion, por_defecto=None):
        try:
            return operacion()
        except Exception as error:  # noqa: BLE001
            log.warning("redis no disponible (%s): se sigue sin cache", type(error).__name__)
            return por_defecto

    def disponible(self) -> bool:
        return bool(self._seguro(self._r.ping, False))

    # --- Valores con vencimiento -------------------------------------------------------

    def leer(self, clave: str):
        crudo = self._seguro(lambda: self._r.get(clave))
        return json.loads(crudo) if crudo else None

    def guardar(self, clave: str, valor, ttl: int) -> None:
        self._seguro(lambda: self._r.set(clave, json.dumps(valor), ex=ttl))

    # --- Contadores sin vencimiento (INCR es atomico: no se pierden cuentas) ------------------

    def contar(self, metrica: str) -> None:
        self._seguro(lambda: self._r.incr(CLAVE_METRICA.format(metrica=metrica)))

    def contador(self, metrica: str) -> int:
        return int(self._seguro(lambda: self._r.get(CLAVE_METRICA.format(metrica=metrica)), 0) or 0)

    # --- Version del indice: va en las claves, asi un cambio invalida sin borrar ------------

    def version(self) -> int:
        return int(self._seguro(lambda: self._r.get(CLAVE_VERSION), 0) or 0)

    def subir_version(self) -> None:
        self._seguro(lambda: self._r.incr(CLAVE_VERSION))

    # --- Version de cada cliente: sube con cada senal nueva y con el borrado del historial ---

    def version_usuario(self, user_id: int) -> int:
        return int(self._seguro(lambda: self._r.get(CLAVE_VERSION_USUARIO.format(user_id=user_id)), 0) or 0)

    def subir_version_usuario(self, user_id: int) -> None:
        self._seguro(lambda: self._r.incr(CLAVE_VERSION_USUARIO.format(user_id=user_id)))

    # --- Cursores de los feeds ----------------------------------------------------------

    def cursor(self, fuente: str) -> datetime | None:
        crudo = self._seguro(lambda: self._r.get(CLAVE_CURSOR.format(fuente=fuente)))
        return datetime.fromisoformat(crudo.decode() if isinstance(crudo, bytes) else crudo) if crudo else None

    def guardar_cursor(self, fuente: str, instante: datetime) -> None:
        self._seguro(lambda: self._r.set(CLAVE_CURSOR.format(fuente=fuente), instante.isoformat()))

    def borrar_sincronizacion(self) -> None:
        """El cursor de compras queda: las compras no viven en el indice."""
        self._seguro(lambda: self._r.delete(
            CLAVE_CURSOR.format(fuente="eventos"), CLAVE_CURSOR.format(fuente="ventas"), CLAVE_ESTADOS,
        ))

    # --- Ultimo estado de venta conocido de cada evento --------------------------------
    # Sirve cuando el estado llega antes que el evento (el feed de eventos va atras).

    def guardar_estado_venta(self, evento_id: int, estado: str, instante: datetime) -> None:
        self._seguro(lambda: self._r.hset(
            CLAVE_ESTADOS, str(evento_id), json.dumps({"estado": estado, "at": instante.isoformat()})
        ))

    def estado_venta(self, evento_id: int) -> tuple[str, datetime] | None:
        crudo = self._seguro(lambda: self._r.hget(CLAVE_ESTADOS, str(evento_id)))
        if not crudo:
            return None
        datos = json.loads(crudo)
        return datos["estado"], datetime.fromisoformat(datos["at"])
