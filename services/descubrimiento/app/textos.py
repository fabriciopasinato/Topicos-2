import unicodedata


def normalizar(texto: str) -> str:
    """Minusculas, sin tildes y con los espacios colapsados: 'La  Plata' -> 'la plata'."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return " ".join(sin_tildes.casefold().split())
