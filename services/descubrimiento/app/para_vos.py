"""«Para vos»: registro de vistas y busquedas, historial del cliente y
recomendaciones (design §3 a §7).

La identidad sale solo de los headers que pone el gateway (X-User-Id y
X-User-Role); ninguna operacion recibe un id de cliente por parametro."""

import logging
from datetime import UTC, datetime

from app import recomendaciones as r
from app.busqueda import evento_out
from app.cache import TTL_PARA_VOS, Cache
from app.indice import PUBLICADO, Indice, Resultado
from app.interpretacion import Interpretacion
from app.senales import BaseNoDisponible, Senales, datos_del_evento
from app.sync import EstadoCompartido
from app.textos import normalizar

log = logging.getLogger("descubrimiento.para_vos")

CLIENTE = "cliente"
CANDIDATOS = 40


class NoDisponible(Exception):
    """La base de senales o el indice no responden: para-vos e historial responden 503."""


class ParaVos:
    def __init__(self, indice: Indice, cache: Cache, senales: Senales | None, estado: EstadoCompartido,
                 dias: int = 180, reloj=None):
        self.indice, self.cache, self.senales, self.estado = indice, cache, senales, estado
        self.dias = dias
        self.reloj = reloj  # para tests: devuelve el "ahora" aware

    def _ahora(self) -> datetime:
        return self.reloj() if self.reloj else datetime.now(UTC)

    def _base(self) -> Senales:
        if self.senales is None:
            raise NoDisponible("descubrimiento_db no esta configurada")
        return self.senales

    # --- Senales (best-effort: nunca cambian la respuesta) ----------------------------------

    def registrar_vista(self, user_id: int, rol: str, evento_id: int) -> bool:
        """Solo clientes y eventos publicados del indice. True si se guardo."""
        if rol != CLIENTE or self.senales is None:
            return False
        try:
            propiedades = self.indice.obtener(evento_id)
            if not propiedades or propiedades.get("estado") != PUBLICADO:
                return False
            self.senales.registrar_vista(user_id, evento_id, datos_del_evento(propiedades), self._ahora())
        except Exception as error:  # noqa: BLE001  (base o indice caidos: el detalle sigue igual)
            log.warning("vista no registrada (%s)", type(error).__name__)
            return False
        self.cache.subir_version_usuario(user_id)
        return True

    def registrar_busqueda(self, user_id: int, rol: str, interpretacion: Interpretacion) -> bool:
        """Guarda solo los filtros interpretados, nunca el texto. True si se guardo."""
        i = interpretacion
        if rol != CLIENTE or self.senales is None or not (i.tipos or i.generos or i.localidad):
            return False
        try:
            self.senales.registrar_busqueda(user_id, i.tipos, i.generos, i.localidad, self._ahora())
        except BaseNoDisponible as error:
            log.warning("busqueda no registrada (%s)", error)
            return False
        self.cache.subir_version_usuario(user_id)
        return True

    # --- Historial ----------------------------------------------------------------------------

    def historial(self, user_id: int) -> dict:
        try:
            return self._base().historial(user_id)
        except BaseNoDisponible as error:
            raise NoDisponible(str(error)) from error

    def borrar_historial(self, user_id: int) -> None:
        try:
            self._base().borrar_historial(user_id, self._ahora())
        except BaseNoDisponible as error:
            raise NoDisponible(str(error)) from error
        self.cache.subir_version_usuario(user_id)

    # --- Recomendaciones ---------------------------------------------------------------------

    def recomendar(self, user_id: int, rol: str) -> dict:
        if rol != CLIENTE:
            return {"personalizado": False, "eventos": []}
        ahora = self._ahora()
        clave = f"desc:paravos:{self.cache.version()}:{user_id}:{self.cache.version_usuario(user_id)}"
        guardada = self.cache.leer(clave)
        if guardada is not None:
            # Un evento que empezo no cambia la version del indice: se filtra al leer.
            guardada["eventos"] = [e for e in guardada["eventos"] if datetime.fromisoformat(e["fecha"]) > ahora]
            return guardada
        try:
            senales = self._base().de_cliente(user_id, ahora, self.dias)
            resultado = self._calcular(senales, ahora)
        except BaseNoDisponible as error:
            raise NoDisponible(str(error)) from error
        except NoDisponible:
            raise
        except Exception as error:  # noqa: BLE001  (Weaviate caido)
            raise NoDisponible(type(error).__name__) from error
        self.cache.guardar(clave, resultado, TTL_PARA_VOS)
        return resultado

    def _calcular(self, senales, ahora: datetime) -> dict:
        if senales.vacias:
            return {"personalizado": False, "eventos": []}
        af = r.afinidades(senales.eventos, senales.busquedas, ahora)
        en_indice = self.indice.con_vectores([s.evento_id for s in senales.eventos])
        con_vector = [(s, en_indice[s.evento_id].vector) for s in senales.eventos
                      if s.evento_id in en_indice and en_indice[s.evento_id].vector]
        # Ni lo que ya compro ni lo que ya vio: el motivo seria el mismo evento.
        excluidos = senales.comprados | {s.evento_id for s in senales.eventos}

        vector_perfil = r.perfil([(r.peso(s, ahora), v) for s, v in con_vector])
        if vector_perfil is not None:
            candidatos = self.indice.cercanos(vector_perfil, CANDIDATOS + len(excluidos), ahora)
        else:
            candidatos = self._por_afinidad(af, len(excluidos), ahora)

        catalogo = self.estado.catalogo
        puntuados = []
        for c in candidatos:
            p = c.propiedades
            if p["evento_id"] in excluidos:
                continue
            generos = list(p.get("generos") or [])
            puntaje = r.puntaje(c.puntaje or 0.0, generos, p.get("localidad"), af)
            evento = evento_out(Resultado(p, round(puntaje, 4)), catalogo)
            evento["motivo"] = r.motivo(c.vector, generos, p.get("tipo"), p.get("localidad"), con_vector, af, catalogo)
            puntuados.append((puntaje, p["fecha"], p["evento_id"], evento))
        # Mismo historial y mismo indice: mismo resultado (desempata la fecha y despues el id).
        puntuados.sort(key=lambda t: (-t[0], t[1], t[2]))
        return {"personalizado": True, "eventos": r.elegir([t[3] for t in puntuados])}

    def _por_afinidad(self, af: r.Afinidades, excluidos: int, ahora: datetime) -> list[Resultado]:
        """Sin compras ni vistas en el indice: eventos de los generos (o categorias, o
        localidades) con mas afinidad, por fecha."""
        limite = CANDIDATOS + excluidos
        if af.generos:
            return self.indice.proximos(generos=_mejores(af.generos), limite=limite, ahora=ahora)
        if af.tipos:
            return self.indice.proximos(tipos=_mejores(af.tipos), limite=limite, ahora=ahora)
        if af.localidades:
            return self.indice.proximos(localidad_clave=normalizar(_mejores(af.localidades, 1)[0]), limite=limite,
                                        ahora=ahora)
        return []


def _mejores(afinidad: dict[str, float], cuantos: int = 3) -> list[str]:
    return sorted(afinidad, key=lambda k: (-afinidad[k], k))[:cuantos]
