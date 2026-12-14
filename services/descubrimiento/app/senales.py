"""Senales de cada cliente en descubrimiento_db (design §1): vistas, busquedas,
movimientos de compra y el instante del ultimo borrado del historial.

Cada operacion es una transaccion corta. Si la base no responde se levanta
BaseNoDisponible y quien llama decide: las vistas y las busquedas lo ignoran
(best-effort) y para-vos e historial responden 503."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db import crear_engine
from app.models import Busqueda, Compra, HistorialBorrado, Vista

log = logging.getLogger("descubrimiento.senales")

ULTIMAS = 5


class BaseNoDisponible(Exception):
    pass


@dataclass
class SenalEvento:
    """Una vista o una compra vigente de un evento, con los datos del evento guardados."""

    evento_id: int
    clase: str  # "compra" o "vista"
    instante: datetime
    veces: int  # vistas: cuantas veces lo abrio; compras: entradas vigentes
    nombre: str | None = None
    tipo: str | None = None
    generos: list[str] = field(default_factory=list)
    localidad: str | None = None


@dataclass
class SenalBusqueda:
    instante: datetime
    tipos: list[str] = field(default_factory=list)
    generos: list[str] = field(default_factory=list)
    localidad: str | None = None


@dataclass
class SenalesDelCliente:
    eventos: list[SenalEvento]
    busquedas: list[SenalBusqueda]
    # Eventos con entradas vigentes, aunque haya borrado el historial: nunca se recomiendan.
    comprados: set[int]

    @property
    def vacias(self) -> bool:
        return not self.eventos and not self.busquedas


def datos_del_evento(propiedades: dict | None) -> dict:
    """Lo que se guarda del evento junto con la senal, sacado del indice."""
    if not propiedades:
        return {}
    return {
        "nombre": propiedades.get("nombre"),
        "tipo": propiedades.get("tipo"),
        "generos": list(propiedades.get("generos") or []),
        "localidad": propiedades.get("localidad") or None,
    }


class Senales:
    def __init__(self, sesiones: Callable[[], Session]):
        self._sesiones = sesiones

    @classmethod
    def desde_url(cls, url: str) -> "Senales":
        return cls(sessionmaker(crear_engine(url), expire_on_commit=False))

    def _transaccion(self, operacion):
        try:
            with self._sesiones() as sesion, sesion.begin():
                return operacion(sesion)
        except SQLAlchemyError as error:
            raise BaseNoDisponible(type(error).__name__) from error

    def disponible(self) -> bool:
        try:
            self._transaccion(lambda s: s.execute(text("SELECT 1")))
            return True
        except BaseNoDisponible:
            return False

    # --- Escritura ---------------------------------------------------------------------

    def registrar_vista(self, user_id: int, evento_id: int, datos: dict, ahora: datetime) -> None:
        """Upsert atomico: dos avisos simultaneos terminan en una fila con veces = 2."""
        sentencia = insert(Vista).values(
            user_id=user_id, evento_id=evento_id, veces=1, primera_at=ahora, ultima_at=ahora, **datos,
        )
        sentencia = sentencia.on_conflict_do_update(
            index_elements=[Vista.user_id, Vista.evento_id],
            set_={
                "veces": Vista.veces + 1,
                "ultima_at": func.greatest(Vista.ultima_at, sentencia.excluded.ultima_at),
                **{c: sentencia.excluded[c] for c in datos},
            },
        )
        self._transaccion(lambda s: s.execute(sentencia))

    def registrar_busqueda(self, user_id: int, tipos: list[str], generos: list[str], localidad: str | None,
                           ahora: datetime) -> None:
        self._transaccion(lambda s: s.add(Busqueda(
            user_id=user_id, tipos=list(tipos), generos=list(generos), localidad=localidad, creada_at=ahora,
        )))

    def guardar_compra(self, movimiento: dict, datos: dict) -> bool:
        """True si el movimiento es nuevo. Releer el feed no duplica nada."""
        sentencia = insert(Compra).values(
            movimiento_id=movimiento["movimiento_id"], user_id=movimiento["user_id"],
            evento_id=movimiento["evento_id"], tickets=movimiento["tickets"], instante=movimiento["instante"],
            **datos,
        ).on_conflict_do_nothing(index_elements=[Compra.movimiento_id]).returning(Compra.movimiento_id)
        return self._transaccion(lambda s: s.execute(sentencia).scalar()) is not None

    def borrar_historial(self, user_id: int, ahora: datetime) -> None:
        """Borra vistas y busquedas. Las compras quedan (hacen falta para no recomendar lo
        ya comprado) pero dejan de pesar: se usan solo las posteriores a borrado_at."""

        def operacion(s: Session):
            s.execute(delete(Vista).where(Vista.user_id == user_id))
            s.execute(delete(Busqueda).where(Busqueda.user_id == user_id))
            sentencia = insert(HistorialBorrado).values(user_id=user_id, borrado_at=ahora)
            s.execute(sentencia.on_conflict_do_update(
                index_elements=[HistorialBorrado.user_id], set_={"borrado_at": sentencia.excluded.borrado_at},
            ))

        self._transaccion(operacion)

    def limpiar(self, antes: datetime) -> int:
        """Borra las senales anteriores a `antes` (design §1, privacidad)."""

        def operacion(s: Session) -> int:
            total = 0
            for sentencia in (
                delete(Vista).where(Vista.ultima_at < antes).returning(Vista.user_id),
                delete(Busqueda).where(Busqueda.creada_at < antes).returning(Busqueda.id),
                delete(Compra).where(Compra.instante < antes).returning(Compra.movimiento_id),
                delete(HistorialBorrado).where(HistorialBorrado.borrado_at < antes).returning(HistorialBorrado.user_id),
            ):
                total += len(s.execute(sentencia).all())
            return total

        return self._transaccion(operacion)

    # --- Lectura -------------------------------------------------------------------------

    def de_cliente(self, user_id: int, ahora: datetime, dias: int) -> SenalesDelCliente:
        """Senales que cuentan: de los ultimos `dias` y posteriores al ultimo borrado."""

        def operacion(s: Session) -> SenalesDelCliente:
            borrado = s.scalar(select(HistorialBorrado.borrado_at).where(HistorialBorrado.user_id == user_id))
            limite = ahora - timedelta(days=dias)
            if borrado is not None and borrado > limite:
                limite = borrado

            eventos = [
                SenalEvento(v.evento_id, "vista", v.ultima_at, v.veces, v.nombre, v.tipo, list(v.generos), v.localidad)
                for v in s.scalars(select(Vista).where(Vista.user_id == user_id, Vista.ultima_at > limite))
            ]

            # Las compras se agregan por evento: vigente si SUM(tickets) > 0, con el
            # instante y los datos de la ultima compra.
            por_evento: dict[int, list[Compra]] = {}
            for c in s.scalars(select(Compra).where(Compra.user_id == user_id).order_by(Compra.instante)):
                por_evento.setdefault(c.evento_id, []).append(c)
            comprados = set()
            for evento_id, movimientos in por_evento.items():
                vigentes = sum(m.tickets for m in movimientos)
                compras = [m for m in movimientos if m.tickets > 0]
                if vigentes <= 0 or not compras:
                    continue
                comprados.add(evento_id)
                ultima = compras[-1]
                if ultima.instante > limite:
                    eventos.append(SenalEvento(evento_id, "compra", ultima.instante, vigentes, ultima.nombre,
                                               ultima.tipo, list(ultima.generos), ultima.localidad))

            busquedas = [
                SenalBusqueda(b.creada_at, list(b.tipos), list(b.generos), b.localidad)
                for b in s.scalars(
                    select(Busqueda).where(Busqueda.user_id == user_id, Busqueda.creada_at > limite)
                    .order_by(Busqueda.creada_at.desc()).limit(200)
                )
            ]
            return SenalesDelCliente(eventos, busquedas, comprados)

        return self._transaccion(operacion)

    def historial(self, user_id: int) -> dict:
        def operacion(s: Session) -> dict:
            vistas = s.scalar(select(func.count()).select_from(Vista).where(Vista.user_id == user_id))
            busquedas = s.scalar(select(func.count()).select_from(Busqueda).where(Busqueda.user_id == user_id))
            ultimas_vistas = s.scalars(
                select(Vista).where(Vista.user_id == user_id)
                .order_by(Vista.ultima_at.desc(), Vista.evento_id.desc()).limit(ULTIMAS)
            ).all()
            ultimas_busquedas = s.scalars(
                select(Busqueda).where(Busqueda.user_id == user_id)
                .order_by(Busqueda.creada_at.desc(), Busqueda.id.desc()).limit(ULTIMAS)
            ).all()
            return {
                "vistas": vistas,
                "busquedas": busquedas,
                "ultimas_vistas": [
                    {"evento_id": v.evento_id, "nombre": v.nombre, "veces": v.veces, "ultima_at": v.ultima_at.isoformat()}
                    for v in ultimas_vistas
                ],
                "ultimas_busquedas": [
                    {"tipos": list(b.tipos), "generos": list(b.generos), "localidad": b.localidad,
                     "creada_at": b.creada_at.isoformat()}
                    for b in ultimas_busquedas
                ],
            }

        return self._transaccion(operacion)
