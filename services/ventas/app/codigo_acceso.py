"""Codigo de acceso rotativo de una entrada (lo que muestra el QR).

contenido = TQ1.<orden_item_id>.<ventana>.<firma>, con
firma = base32(HMAC-SHA256(secreto del item, "<orden_item_id>.<ventana>")[:15]).

No se guarda ningun codigo: con el secreto y la ventana que trae el contenido se
puede recalcular la firma y verificarla. Las ventanas se cuentan desde el epoch,
asi todas las entradas cambian a la vez.
"""

import base64
import hashlib
import hmac
import math
from datetime import UTC, datetime

PREFIJO = "TQ1"
BYTES_DE_FIRMA = 15  # 120 bits: 24 caracteres base32 sin relleno.


def ventana(ahora: float, duracion: int) -> int:
    return int(ahora // duracion)


def vence_at(numero_de_ventana: int, duracion: int) -> datetime:
    return datetime.fromtimestamp((numero_de_ventana + 1) * duracion, tz=UTC)


def segundos_restantes(ahora: float, duracion: int) -> int:
    return max(1, math.ceil((ventana(ahora, duracion) + 1) * duracion - ahora))


def firma(secreto: str, orden_item_id: int, numero_de_ventana: int) -> str:
    mensaje = f"{orden_item_id}.{numero_de_ventana}".encode()
    digest = hmac.new(bytes.fromhex(secreto), mensaje, hashlib.sha256).digest()
    return base64.b32encode(digest[:BYTES_DE_FIRMA]).decode()


def contenido(secreto: str, orden_item_id: int, numero_de_ventana: int) -> str:
    return f"{PREFIJO}.{orden_item_id}.{numero_de_ventana}.{firma(secreto, orden_item_id, numero_de_ventana)}"
