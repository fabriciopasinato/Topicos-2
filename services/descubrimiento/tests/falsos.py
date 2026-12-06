"""Dobles de prueba: embedder determinístico, feeds de eventos y ventas en memoria
y el catalogo que carga la migracion de eventos."""

import hashlib
import math
import threading
from datetime import UTC, datetime, timedelta

from app.embeddings import EmbeddingsNoDisponible
from app.fuentes import FuenteNoDisponible
from app.textos import normalizar

TIPOS = [
    {"codigo": "recital", "nombre": "Recital"}, {"codigo": "teatro", "nombre": "Teatro"},
    {"codigo": "deporte", "nombre": "Deporte"}, {"codigo": "conferencia", "nombre": "Conferencia"},
    {"codigo": "festival", "nombre": "Festival"}, {"codigo": "otro", "nombre": "Otro"},
]
MUSICA = ["festival", "recital"]
GENEROS = [
    {"codigo": c, "nombre": n, "tipos": t} for c, n, t in [
        ("cumbia", "Cumbia", MUSICA), ("rock", "Rock", MUSICA), ("pop", "Pop", MUSICA),
        ("folklore", "Folklore", MUSICA), ("tango", "Tango", MUSICA), ("electronica", "Electrónica", MUSICA),
        ("jazz", "Jazz", MUSICA), ("urbano", "Urbano", MUSICA), ("clasica", "Clásica", MUSICA),
        ("drama", "Drama", ["teatro"]), ("comedia", "Comedia", ["teatro"]), ("musical", "Musical", ["teatro"]),
        ("infantil", "Infantil", ["teatro"]), ("stand-up", "Stand-up", ["teatro"]),
        ("futbol", "Fútbol", ["deporte"]), ("basquet", "Básquet", ["deporte"]), ("automovilismo", "Automovilismo", ["deporte"]),
        ("tecnologia", "Tecnología", ["conferencia"]), ("gastronomia", "Gastronomía", ["conferencia"]),
    ]
]


class EmbedderFalso:
    """Bolsa de palabras con hashing: textos que comparten palabras quedan cerca."""

    modelo = "modelo-falso"
    DIM = 64

    def __init__(self):
        self.caido = False
        self.llamadas = 0

    def vector(self, texto: str) -> list[float]:
        if self.caido:
            raise EmbeddingsNoDisponible("timeout")
        self.llamadas += 1
        v = [0.0] * self.DIM
        for palabra in normalizar(texto).replace(",", " ").replace(".", " ").split():
            v[int(hashlib.md5(palabra.encode()).hexdigest(), 16) % self.DIM] += 1.0
        norma = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norma for x in v]


def ahora() -> datetime:
    return datetime.now(UTC)


class FuentesFalsas:
    """Feeds con la misma semantica que /internal/indice y /internal/estado-venta."""

    def __init__(self):
        self.eventos: dict[int, dict] = {}
        self.estados: dict[int, dict] = {}
        self.compras: dict[str, dict] = {}
        self.eventos_caido = False
        self.ventas_caido = False
        self.consultas = {"eventos": 0, "ventas": 0, "compras": 0, "catalogo": 0}
        self._lock = threading.Lock()

    # --- Datos ---------------------------------------------------------------------------

    def evento(self, evento_id: int, *, nombre="Evento", tipo="recital", generos=(), localidad="La Plata",
               provincia="Buenos Aires", fecha: datetime | None = None, estado="publicado", participantes=(),
               organizador="Org", descripcion="", recinto="Estadio") -> dict:
        with self._lock:
            item = {
                "id": evento_id, "nombre": nombre, "descripcion": descripcion, "estado": estado,
                "fecha": (fecha or ahora() + timedelta(days=10)).isoformat(), "tipo": tipo,
                "generos": list(generos), "organizador": organizador, "participantes": list(participantes),
                "recinto": {"nombre": recinto, "localidad": localidad, "provincia": provincia},
                "actualizado_at": ahora().isoformat(),
            }
            self.eventos[evento_id] = item
            return item

    def cambiar(self, evento_id: int, **cambios) -> None:
        with self._lock:
            self.eventos[evento_id].update(cambios, actualizado_at=ahora().isoformat())

    def estado_venta(self, evento_id: int, estado: str, instante: datetime | None = None) -> None:
        with self._lock:
            self.estados[evento_id] = {"evento_id": evento_id, "estado_venta": estado,
                                       "estado_venta_at": (instante or ahora()).isoformat()}

    def compra(self, user_id: int, evento_id: int, tickets: int, instante: datetime | None = None,
               movimiento_id: str | None = None) -> dict:
        """Una compra (+n) o una devolucion aprobada (-1), como /internal/compras."""
        with self._lock:
            movimiento_id = movimiento_id or (
                f"o:{len(self.compras) + 1}:{evento_id}" if tickets > 0 else f"d:{len(self.compras) + 1}")
            item = {"movimiento_id": movimiento_id, "user_id": user_id, "evento_id": evento_id,
                    "tickets": tickets, "instante": (instante or ahora()).isoformat()}
            self.compras[movimiento_id] = item
            return item

    # --- Feeds ---------------------------------------------------------------------------

    @staticmethod
    def _feed(items, clave_at, clave_id, desde, despues_id, limite):
        def clave(i):
            return datetime.fromisoformat(i[clave_at]), i[clave_id]
        filtrados = sorted(items, key=clave)
        if desde is not None and despues_id is not None:
            filtrados = [i for i in filtrados if clave(i) > (desde, despues_id)]
        elif desde is not None:
            filtrados = [i for i in filtrados if clave(i)[0] >= desde]
        return [dict(i) for i in filtrados[:limite]]

    def cambios_eventos(self, desde, despues_id, limite):
        self.consultas["eventos"] += 1
        if self.eventos_caido:
            raise FuenteNoDisponible("eventos no responde")
        with self._lock:
            return self._feed(self.eventos.values(), "actualizado_at", "id", desde, despues_id, limite)

    def cambios_estado_venta(self, desde, despues_id, limite):
        self.consultas["ventas"] += 1
        if self.ventas_caido:
            raise FuenteNoDisponible("ventas no responde")
        with self._lock:
            return self._feed(self.estados.values(), "estado_venta_at", "evento_id", desde, despues_id, limite)

    def compras_de_clientes(self, desde, despues_id, limite):
        self.consultas["compras"] += 1
        if self.ventas_caido:
            raise FuenteNoDisponible("ventas no responde")
        with self._lock:
            return self._feed(self.compras.values(), "instante", "movimiento_id", desde, despues_id, limite)

    def tipos(self):
        self.consultas["catalogo"] += 1
        if self.eventos_caido:
            raise FuenteNoDisponible("eventos no responde")
        return TIPOS

    def generos(self):
        if self.eventos_caido:
            raise FuenteNoDisponible("eventos no responde")
        return GENEROS
