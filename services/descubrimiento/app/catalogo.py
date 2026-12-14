"""Catalogo cerrado contra el que se valida cualquier interpretacion.

Las categorias (tipos) y los generos los define `eventos`; las localidades son
las que tienen eventos en el indice. El modelo de lenguaje nunca agrega valores:
lo que no esta aca se descarta.
"""

import difflib
import hashlib
import json
from dataclasses import dataclass, field, replace

from app.textos import normalizar

# Categoria que admite cualquier genero (en eventos se resuelve igual).
TIPO_LIBRE = "otro"


def _por_clave(nombres) -> dict[str, str]:
    return {normalizar(n): n for n in nombres if n and n.strip()}


@dataclass(frozen=True)
class Genero:
    codigo: str
    nombre: str
    tipos: frozenset[str]  # categorias donde se usa; vacia = solo `otro`


@dataclass
class Catalogo:
    tipos: dict[str, str] = field(default_factory=dict)  # codigo -> nombre visible
    generos: dict[str, Genero] = field(default_factory=dict)
    localidades: dict[str, str] = field(default_factory=dict)  # clave normalizada -> nombre visible
    participantes: dict[str, str] = field(default_factory=dict)  # clave normalizada -> nombre visible

    def huella(self) -> str:
        """Cambia si cambian las categorias, los generos o las localidades. Va en la
        clave de cache de la interpretacion: una localidad que recien entra al indice
        no puede quedar descartada por una interpretacion vieja. Los participantes no
        entran: una busqueda que reconoce uno ya no llega a leer la cache."""
        datos = json.dumps([
            sorted(self.tipos.items()),
            sorted((g.codigo, sorted(g.tipos)) for g in self.generos.values()),
            sorted(self.localidades),
        ])
        return hashlib.sha1(datos.encode()).hexdigest()[:12]

    def con_localidades(self, nombres) -> "Catalogo":
        return replace(self, localidades=_por_clave(nombres))

    def con_participantes(self, nombres) -> "Catalogo":
        return replace(self, participantes=_por_clave(nombres))

    def localidad(self, valor: str | None) -> str | None:
        """Nombre visible de la localidad, con coincidencia aproximada ('la plat' -> 'La Plata')."""
        if not valor:
            return None
        clave = normalizar(valor)
        if clave in self.localidades:
            return self.localidades[clave]
        parecidas = difflib.get_close_matches(clave, list(self.localidades), n=1, cutoff=0.8)
        return self.localidades[parecidas[0]] if parecidas else None

    def codigo_tipo(self, valor: str) -> str | None:
        clave = normalizar(valor)
        for codigo, nombre in self.tipos.items():
            if clave in (codigo, normalizar(nombre)):
                return codigo
        return None

    def codigo_genero(self, valor: str) -> str | None:
        clave = normalizar(valor)
        for codigo, genero in self.generos.items():
            if clave in (normalizar(codigo), normalizar(genero.nombre)):
                return codigo
        return None

    def admite(self, tipo: str, genero: str) -> bool:
        return tipo == TIPO_LIBRE or tipo in self.generos[genero].tipos

    def tipos_de(self, generos: list[str]) -> list[str]:
        """Categorias que admiten alguno de los generos, en el orden del catalogo."""
        admitidas = set().union(*(self.generos[g].tipos for g in generos)) if generos else set()
        return [t for t in self.tipos if t in admitidas]


def desde_eventos(tipos: list[dict], generos: list[dict]) -> Catalogo:
    """Arma el catalogo con las respuestas de GET /eventos/tipos y GET /eventos/generos."""
    return Catalogo(
        tipos={t["codigo"]: t["nombre"] for t in tipos},
        generos={g["codigo"]: Genero(g["codigo"], g["nombre"], frozenset(g["tipos"])) for g in generos},
    )
