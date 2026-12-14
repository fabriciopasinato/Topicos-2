import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.routers import descubrimiento, health
from app.servicios import crear_servicios
from app.sync import bucle

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# Cada ciclo de sincronizacion hace varias llamadas HTTP: solo se registran sus fallas.
logging.getLogger("httpx").setLevel(logging.WARNING)


def create_app(servicios=None, sincronizar: bool | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s = servicios or crear_servicios(get_settings())
        app.state.servicios = s
        parar = threading.Event()
        activa = s.settings.sync_activa if sincronizar is None else sincronizar
        hilo = None
        if activa:
            # Sincronizacion periodica en segundo plano, desacoplada de las consultas.
            hilo = threading.Thread(target=bucle, args=(s.sincronizador, s.settings.sync_intervalo_s, parar),
                                    name="sync", daemon=True)
            hilo.start()
        yield
        parar.set()
        if hilo:
            hilo.join(timeout=5)
        for cerrar in s.cerrar:
            cerrar()

    app = FastAPI(title="descubrimiento", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(descubrimiento.router)
    return app


app = create_app()
