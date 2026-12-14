from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

Proveedor = Literal["local", "openai", "anthropic", "ninguno"]


class Settings(BaseSettings):
    """Configuracion del servicio, leida de variables de entorno."""

    model_config = SettingsConfigDict(extra="ignore")

    redis_url: str = "redis://redis:6379/0"

    # Base propia con las senales de cada cliente (vistas, busquedas y compras).
    # Sin valor por defecto con credenciales: la arma docker-compose desde el .env.
    database_url: str = Field(default="", repr=False)
    # Las senales de mas de estos dias no se usan y se borran una vez por dia.
    senales_dias: int = Field(default=180, gt=0)

    # Indice: Weaviate (HTTP y gRPC, red interna) y el contenedor de embeddings.
    weaviate_host: str = "weaviate"
    weaviate_http_port: int = 8080
    weaviate_grpc_port: int = 50051
    embeddings_url: str = "http://embeddings:8080"
    embeddings_modelo: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embeddings_timeout_s: float = 5.0

    # Fuentes del indice (feeds internos con cursor).
    eventos_url: str = "http://eventos:8002"
    ventas_url: str = "http://ventas:8003"
    fuentes_timeout_s: float = 5.0
    sync_intervalo_s: float = Field(default=10.0, gt=0)
    # Cada lectura vuelve a pedir este margen hacia atras: una transaccion que
    # empezo antes pero confirmo despues del ultimo cursor no se pierde.
    sync_margen_s: float = Field(default=30.0, ge=0)
    sync_lote: int = Field(default=200, ge=1, le=1000)
    sync_activa: bool = True

    # Modelo de lenguaje.
    llm_proveedor: Proveedor = "local"
    llm_modelo: str = ""
    llm_url: str = "http://llm:8080/v1"
    llm_api_key: str = Field(default="", repr=False)
    llm_timeout_s: float = Field(default=8.0, gt=0)

    zona_horaria: str = "America/Argentina/Buenos_Aires"

    def modelo_llm(self) -> str:
        if self.llm_modelo:
            return self.llm_modelo
        return {"anthropic": "claude-opus-5-5", "local": "qwen2.5-3b-instruct"}.get(self.llm_proveedor, "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
