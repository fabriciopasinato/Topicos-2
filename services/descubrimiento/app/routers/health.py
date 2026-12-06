from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/health")
def health(request: Request):
    """200 solo si el indice responde. El LLM, Redis y la base de senales se informan
    sin volverlo un error: la busqueda y los relacionados funcionan sin ellos."""
    s = request.app.state.servicios
    indice_ok = s.indice.listo()
    if s.interprete is None:
        llm = "no configurado"
    else:
        llm = "ok" if s.interprete.cliente.disponible() else "no responde"
    cuerpo = {
        "status": "ok" if indice_ok else "error",
        "indice": "ok" if indice_ok else "no responde",
        "llm": {"proveedor": s.settings.llm_proveedor,
                "modelo": s.settings.modelo_llm() if s.interprete is not None else "", "estado": llm},
        "redis": "ok" if s.cache.disponible() else "no responde",
        "base": "no configurada" if s.senales is None else ("ok" if s.senales.disponible() else "no responde"),
    }
    if indice_ok:
        en_indice = s.indice.modelo_embeddings()
        cuerpo["embeddings"] = {
            "modelo": s.embedder.modelo,
            "modelo_del_indice": en_indice,
            "reindexar": en_indice is not None and en_indice != s.embedder.modelo,
        }
    return JSONResponse(cuerpo, status_code=200 if indice_ok else 503)
