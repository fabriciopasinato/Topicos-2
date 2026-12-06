"""Cliente del contenedor `embeddings` (imagen propia con fastembed y el modelo
paraphrase-multilingual-MiniLM-L12-v2, misma API que la imagen de inferencia de
Weaviate). Los vectores los calcula descubrimiento y se los pasa a Weaviate: el
indice no depende de un modulo de Weaviate."""

from typing import Protocol

import httpx


class EmbeddingsNoDisponible(Exception):
    pass


class Embedder(Protocol):
    modelo: str

    def vector(self, texto: str) -> list[float]: ...


class ClienteEmbeddings:
    def __init__(self, url: str, modelo: str, timeout_s: float = 5.0, transport: httpx.BaseTransport | None = None):
        self.modelo = modelo
        self._timeout = timeout_s
        self._http = httpx.Client(base_url=url.rstrip("/"), transport=transport)

    def vector(self, texto: str) -> list[float]:
        try:
            r = self._http.post("/vectors", json={"text": texto}, timeout=self._timeout)
            r.raise_for_status()
            return r.json()["vector"]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise EmbeddingsNoDisponible(f"{type(error).__name__}: {error}") from error

    def disponible(self) -> bool:
        try:
            return self._http.get("/.well-known/ready", timeout=1.0).status_code < 300
        except httpx.HTTPError:
            return False


def texto_a_vectorizar(evento: dict, nombres_generos: dict[str, str], nombres_tipos: dict[str, str]) -> str:
    """La localidad y la fecha no entran en el vector: son filtros."""
    generos = ", ".join(nombres_generos.get(g, g) for g in evento.get("generos", []))
    partes = [
        nombres_tipos.get(evento["tipo"], evento["tipo"]),
        generos,
        evento["nombre"],
        ", ".join(evento.get("participantes", [])),
        evento.get("organizador") or "",
        evento.get("descripcion") or "",
    ]
    return ". ".join(p for p in partes if p)
