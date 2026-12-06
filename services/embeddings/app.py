"""Servicio de embeddings minimo (red interna, sin puerto publicado).

Misma API que la imagen de inferencia de Weaviate (POST /vectors, GET
/.well-known/ready), pero con ONNX en CPU (fastembed) en lugar de torch: la
imagen pesa una fraccion. El modelo es fijo y viene dentro de la imagen, asi
que funciona sin conexion a internet."""

import os
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI
from pydantic import BaseModel, Field

MODELO = os.environ.get("EMBEDDINGS_MODELO", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


@lru_cache
def cargar():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=MODELO, threads=int(os.environ.get("EMBEDDINGS_HILOS", "2")))


@asynccontextmanager
async def _precargar(_app):
    cargar()  # el healthcheck recien da OK con el modelo en memoria
    yield


app = FastAPI(title="embeddings", lifespan=_precargar)


class Texto(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


@app.get("/.well-known/ready", status_code=204)
def listo() -> None:
    cargar()


@app.get("/meta")
def meta() -> dict:
    return {"modelo": MODELO}


@app.post("/vectors")
def vectores(datos: Texto) -> dict:
    vector = next(iter(cargar().embed([datos.text]))).tolist()
    return {"text": datos.text, "vector": vector, "dim": len(vector)}
