"""Reindexado completo: python -m app.reindexar

Borra la coleccion, la recrea y lee los dos feeds desde cero. Se usa en la
primera carga o despues de cambiar el modelo de embeddings."""

import logging

from app.config import get_settings
from app.servicios import crear_servicios


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    s = crear_servicios(get_settings())
    try:
        total = s.sincronizador.reindexar(s.embedder.modelo)
        print(f"Reindexado completo: {total} eventos en el indice (modelo de embeddings: {s.embedder.modelo}).")
    finally:
        for cerrar in s.cerrar:
            cerrar()


if __name__ == "__main__":
    main()
