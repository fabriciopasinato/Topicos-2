"""Busqueda en lenguaje natural y eventos relacionados, con cache."""

import hashlib
import json
import logging
from datetime import datetime

from app.cache import (ACIERTOS_INTERPRETACION, FALLOS_INTERPRETACION, TTL_BUSQUEDA, TTL_INTERPRETACION,
                       TTL_RELACIONADOS, Cache)
from app.catalogo import Catalogo
from app.diccionario import InterpreteDiccionario
from app.embeddings import Embedder, EmbeddingsNoDisponible
from app.fechas import CUANDOS, hoy_en
from app.hibrido import hay_que_completar
from app.indice import AGOTADO, Indice, Resultado
from app.interpretacion import Interpretacion, validar
from app.sync import EstadoCompartido
from app.textos import normalizar

log = logging.getLogger("descubrimiento.busqueda")

# Si el LLM fallo ("respaldo"), la interpretacion por diccionario se guarda poco: cuando
# el modelo vuelva, la misma busqueda tiene que poder completarse con el.
TTL_INTERPRETACION_RESPALDO = 5 * 60


def _sha(texto: str) -> str:
    return hashlib.sha1(texto.encode()).hexdigest()


def _iso(valor):
    return valor.isoformat() if isinstance(valor, datetime) else valor


def evento_out(resultado: Resultado, catalogo: Catalogo) -> dict:
    p = resultado.propiedades
    return {
        "evento_id": p["evento_id"],
        "nombre": p["nombre"],
        "fecha": _iso(p["fecha"]),
        "tipo": p["tipo"],
        "tipo_nombre": catalogo.tipos.get(p["tipo"], p.get("tipo_nombre") or p["tipo"]),
        "generos": [
            {"codigo": g, "nombre": catalogo.generos[g].nombre if g in catalogo.generos else g}
            for g in p.get("generos") or []
        ],
        "participantes": p.get("participantes") or [],
        "recinto": p.get("recinto") or "",
        "localidad": p.get("localidad") or None,
        "provincia": p.get("provincia") or None,
        "estado_venta": p.get("estado_venta") or "disponible",
        "puntaje": resultado.puntaje,
    }


def agotados_al_final(resultados: list[dict]) -> list[dict]:
    """Los agotados pasan al final, conservando su orden relativo; el resto sigue por relevancia."""
    return [r for r in resultados if r["estado_venta"] != AGOTADO] + [r for r in resultados if r["estado_venta"] == AGOTADO]


class Descubrimiento:
    def __init__(self, indice: Indice, embedder: Embedder, cache: Cache, estado: EstadoCompartido, interprete,
                 proveedor: str, modelo: str, zona: str, reloj=None):
        self.indice, self.embedder, self.cache, self.estado = indice, embedder, cache, estado
        self.interprete = interprete  # InterpreteLLM o None (LLM_PROVEEDOR=ninguno)
        self.diccionario = InterpreteDiccionario()
        self.proveedor, self.modelo, self.zona = proveedor, modelo, zona
        self.reloj = reloj  # para tests: devuelve el "ahora" aware

    def _hoy(self):
        return hoy_en(self.zona, self.reloj() if self.reloj else None)

    # --- Interpretacion -------------------------------------------------------------------

    def interpretar(self, q: str) -> tuple[Interpretacion, str]:
        """Solo se cachea lo que consulta al modelo: lo que resuelve el diccionario es instantaneo."""
        hoy = self._hoy()
        catalogo = self.estado.catalogo
        dic = self.diccionario.interpretar(q, catalogo, hoy)
        if self.interprete is None or not hay_que_completar(dic):
            return validar(dic, catalogo, hoy, self.zona), "diccionario"

        clave = (f"desc:interp:{self.proveedor}:{self.modelo}:{hoy.isoformat()}:{catalogo.huella()}:"
                 f"{_sha(normalizar(q))}")
        guardada = self.cache.leer(clave)
        self.cache.contar(ACIERTOS_INTERPRETACION if guardada else FALLOS_INTERPRETACION)
        if guardada:
            return Interpretacion.de_json(guardada["interpretacion"]), guardada["por"]

        cruda, por = self.interprete.interpretar_con_origen(q, catalogo, hoy)
        interpretacion = validar(cruda, catalogo, hoy, self.zona)
        degradada = por == "respaldo"
        por = "diccionario" if degradada else por
        self.cache.guardar(clave, {"interpretacion": interpretacion.a_json(), "por": por},
                           TTL_INTERPRETACION_RESPALDO if degradada else TTL_INTERPRETACION)
        return interpretacion, por

    def explicita(self, localidad, desde, hasta, tipos, generos, cuando) -> Interpretacion:
        """Filtros que manda el usuario (por ejemplo, al quitar uno): se usan tal cual,
        sin deducir nada, pero solo con valores que existen en el catalogo."""
        catalogo = self.estado.catalogo
        return Interpretacion(
            localidad=catalogo.localidad(localidad),
            cuando=cuando if cuando in CUANDOS else None,
            desde=desde, hasta=hasta,
            tipos=[t for t in dict.fromkeys(tipos or []) if t in catalogo.tipos],
            generos=[g for g in dict.fromkeys(generos or []) if g in catalogo.generos],
        )

    # --- Busqueda --------------------------------------------------------------------------

    def buscar(self, q: str, interpretacion: Interpretacion, por: str, limite: int = 30) -> dict:
        filtros = {
            "localidad": normalizar(interpretacion.localidad) if interpretacion.localidad else None,
            "desde": _iso(interpretacion.desde), "hasta": _iso(interpretacion.hasta),
            "tipos": interpretacion.tipos, "generos": interpretacion.generos,
        }
        clave = f"desc:busq:{self.cache.version()}:{_sha(json.dumps(filtros, sort_keys=True) + normalizar(q))}"
        resultados = self.cache.leer(clave)
        if resultados is None:
            try:
                vector = self.embedder.vector(q)
            except EmbeddingsNoDisponible as error:
                log.warning("embeddings no disponible (%s): busqueda solo por palabras", error)
                vector = None
            encontrados = self.indice.buscar(q, vector, Indice.filtros(
                desde=interpretacion.desde, hasta=interpretacion.hasta, localidad_clave=filtros["localidad"],
                tipos=interpretacion.tipos, generos=interpretacion.generos,
                ahora=self.reloj() if self.reloj else None,
            ), limite)
            catalogo = self.estado.catalogo
            resultados = agotados_al_final([evento_out(r, catalogo) for r in encontrados])
            self.cache.guardar(clave, resultados, TTL_BUSQUEDA)
        return {"interpretacion": self._interpretacion_out(interpretacion), "interpretacion_por": por,
                "resultados": resultados}

    def _interpretacion_out(self, i: Interpretacion) -> dict:
        catalogo = self.estado.catalogo
        datos = i.a_json()
        datos.pop("descartados", None)
        datos["tipos"] = [{"codigo": t, "nombre": catalogo.tipos.get(t, t)} for t in i.tipos]
        datos["generos"] = [
            {"codigo": g, "nombre": catalogo.generos[g].nombre if g in catalogo.generos else g} for g in i.generos
        ]
        return datos

    # --- Relacionados -------------------------------------------------------------------------

    def relacionados(self, evento_id: int) -> list[dict] | None:
        clave = f"desc:rel:{self.cache.version()}:{evento_id}"
        guardados = self.cache.leer(clave)
        if guardados is not None:
            return guardados
        encontrados = self.indice.relacionados(evento_id, ahora=self.reloj() if self.reloj else None)
        if encontrados is None:
            return None
        catalogo = self.estado.catalogo
        resultado = [evento_out(r, catalogo) for r in encontrados]
        self.cache.guardar(clave, resultado, TTL_RELACIONADOS)
        return resultado
