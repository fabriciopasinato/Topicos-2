"""API del servicio de embeddings, con un modelo falso (no baja nada)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app as servicio


class ModeloFalso:
    def embed(self, textos):
        for texto in textos:
            yield np.array([float(len(texto)), 1.0, 0.0])


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(servicio, "cargar", lambda: ModeloFalso())
    with TestClient(servicio.app) as c:
        yield c


def test_listo(client):
    assert client.get("/.well-known/ready").status_code == 204


def test_vector_de_un_texto(client):
    r = client.post("/vectors", json={"text": "cumbia"})
    assert r.status_code == 200
    assert r.json() == {"text": "cumbia", "vector": [6.0, 1.0, 0.0], "dim": 3}


@pytest.mark.parametrize("cuerpo", [{}, {"text": ""}])
def test_texto_invalido(client, cuerpo):
    assert client.post("/vectors", json=cuerpo).status_code == 422


def test_informa_el_modelo(client):
    assert client.get("/meta").json()["modelo"].endswith("paraphrase-multilingual-MiniLM-L12-v2")
