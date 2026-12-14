"""Clientes de los feeds internos de eventos y de ventas (estado de venta y compras),
y del catalogo de eventos."""

from datetime import datetime

import httpx


class FuenteNoDisponible(Exception):
    pass


class Fuentes:
    def __init__(self, eventos_url: str, ventas_url: str, timeout_s: float = 5.0,
                 transport: httpx.BaseTransport | None = None):
        self._eventos = httpx.Client(base_url=eventos_url.rstrip("/"), timeout=timeout_s, transport=transport)
        self._ventas = httpx.Client(base_url=ventas_url.rstrip("/"), timeout=timeout_s, transport=transport)

    @staticmethod
    def _get(cliente: httpx.Client, ruta: str, params: dict | None = None):
        try:
            r = cliente.get(ruta, params={k: v for k, v in (params or {}).items() if v is not None})
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as error:
            raise FuenteNoDisponible(f"{cliente.base_url}{ruta}: {type(error).__name__}") from error

    @staticmethod
    def _pagina(desde: datetime | None, despues_id: int | str | None, limite: int) -> dict:
        return {"desde": desde.isoformat() if desde else None, "despues_id": despues_id, "limite": limite}

    def cambios_eventos(self, desde: datetime | None, despues_id: int | None, limite: int) -> list[dict]:
        return self._get(self._eventos, "/internal/indice", self._pagina(desde, despues_id, limite))

    def cambios_estado_venta(self, desde: datetime | None, despues_id: int | None, limite: int) -> list[dict]:
        return self._get(self._ventas, "/internal/estado-venta", self._pagina(desde, despues_id, limite))

    def compras_de_clientes(self, desde: datetime | None, despues_id: str | None, limite: int) -> list[dict]:
        """Compras pagadas (+n entradas) y devoluciones aprobadas (-1) de todos los clientes."""
        return self._get(self._ventas, "/internal/compras", self._pagina(desde, despues_id, limite))

    def tipos(self) -> list[dict]:
        return self._get(self._eventos, "/eventos/tipos")

    def generos(self) -> list[dict]:
        return self._get(self._eventos, "/eventos/generos")
