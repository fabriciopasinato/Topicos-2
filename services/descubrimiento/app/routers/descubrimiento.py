import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from pydantic import AwareDatetime, BaseModel, Field

from app.para_vos import NoDisponible

log = logging.getLogger("descubrimiento.api")

router = APIRouter(prefix="/descubrimiento")


def _identidad(request: Request) -> tuple[int, str] | None:
    """La pone el gateway a partir del token. Sin ella, no hay sesion."""
    try:
        return int(request.headers["X-User-Id"]), request.headers.get("X-User-Role", "")
    except (KeyError, ValueError):
        return None


def _exigir_identidad(request: Request) -> tuple[int, str]:
    identidad = _identidad(request)
    if identidad is None:
        raise HTTPException(status_code=401, detail="se necesita una sesion")
    return identidad


def _no_disponible(error: NoDisponible) -> HTTPException:
    log.warning("para vos no disponible: %s", error)
    return HTTPException(status_code=503, detail="las recomendaciones no estan disponibles en este momento")


@router.get("/buscar")
def buscar(
    request: Request,
    q: Annotated[str, Query(min_length=1, max_length=300)],
    interpretar: bool = True,
    localidad: str | None = None,
    desde: AwareDatetime | None = None,
    hasta: AwareDatetime | None = None,
    tipos: Annotated[list[str] | None, Query()] = None,
    generos: Annotated[list[str] | None, Query()] = None,
    cuando: str | None = None,
):
    """Con `interpretar=true` (por defecto) se interpreta `q`. Con `interpretar=false`
    se usan tal cual los filtros explicitos (por ejemplo, despues de quitar uno)."""
    if not q.strip():
        raise HTTPException(status_code=422, detail="la busqueda no puede estar vacia")
    s = request.app.state.servicios
    d = s.descubrimiento
    if interpretar:
        interpretacion, por = d.interpretar(q)
        identidad = _identidad(request)
        if identidad is not None:
            # Senal para «Para vos»: solo los filtros interpretados, nunca el texto (design §4).
            # Los filtros explicitos (interpretar=false) son ajustes de una busqueda ya contada.
            try:
                s.para_vos.registrar_busqueda(*identidad, interpretacion)
            except Exception:  # noqa: BLE001
                log.exception("no se pudo registrar la busqueda")
    else:
        interpretacion, por = d.explicita(localidad, desde, hasta, tipos, generos, cuando), "explicita"
    return d.buscar(q, interpretacion, por)


@router.get("/eventos/{evento_id}/relacionados")
def relacionados(evento_id: int, request: Request):
    resultado = request.app.state.servicios.descubrimiento.relacionados(evento_id)
    if resultado is None:
        raise HTTPException(status_code=404, detail="el evento no esta publicado o no existe")
    return resultado


# --- Para vos (todas con sesion: el gateway exige token) --------------------------------------


class VistaIn(BaseModel):
    evento_id: int = Field(gt=0)


@router.post("/vistas", status_code=status.HTTP_204_NO_CONTENT)
def registrar_vista(datos: VistaIn, request: Request):
    """Siempre 204: guarda solo clientes y eventos publicados, y una falla no se informa."""
    identidad = _identidad(request)
    if identidad is not None:
        request.app.state.servicios.para_vos.registrar_vista(*identidad, datos.evento_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/para-vos")
def para_vos(request: Request):
    identidad = _exigir_identidad(request)
    try:
        return request.app.state.servicios.para_vos.recomendar(*identidad)
    except NoDisponible as error:
        raise _no_disponible(error) from error


@router.get("/historial")
def historial(request: Request):
    user_id, _ = _exigir_identidad(request)
    try:
        return request.app.state.servicios.para_vos.historial(user_id)
    except NoDisponible as error:
        raise _no_disponible(error) from error


@router.delete("/historial", status_code=status.HTTP_204_NO_CONTENT)
def borrar_historial(request: Request):
    user_id, _ = _exigir_identidad(request)
    try:
        request.app.state.servicios.para_vos.borrar_historial(user_id)
    except NoDisponible as error:
        raise _no_disponible(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
