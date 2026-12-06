"""Rutas para la red interna. El gateway solo reenvia /api/<servicio>/... a
/<servicio>/..., asi que /internal/* no es alcanzable desde afuera."""

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app import servicio
from app.db import get_session
from app.schemas import EventoIndice, RecintoIndice

router = APIRouter(prefix="/internal")


@router.get("/indice", response_model=list[EventoIndice])
def indice(
    desde: AwareDatetime | None = None,
    despues_id: int | None = None,
    limite: int = Query(default=200, ge=1, le=1000),
    session: Session = Depends(get_session),
):
    """Feed de cambios para el indice de busqueda de descubrimiento: eventos con
    `actualizado_at >= desde`, o posteriores a (`desde`, `despues_id`) para paginar."""
    return [
        EventoIndice(
            id=e.id, nombre=e.nombre, descripcion=e.descripcion, estado=e.estado, fecha=e.fecha, tipo=e.tipo,
            generos=[g.codigo for g in e.generos],
            organizador=e.organizador.nombre if e.organizador else None,
            participantes=[p.nombre for p in e.participantes],
            recinto=RecintoIndice(nombre=e.recinto.nombre, localidad=e.recinto.localidad, provincia=e.recinto.provincia),
            actualizado_at=e.actualizado_at,
        )
        for e in servicio.cambios_para_indice(session, desde, limite, despues_id)
    ]
