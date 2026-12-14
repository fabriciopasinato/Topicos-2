import pytest
from pydantic import ValidationError

from app.config import Settings

URL = "postgresql+psycopg://localhost/ventas_db_test"


def test_valores_por_defecto_del_codigo_de_acceso():
    s = Settings(database_url=URL)
    assert (s.qr_ventana_segundos, s.qr_horas_tras_inicio) == (300, 6)


def test_valores_del_codigo_de_acceso_desde_el_entorno(monkeypatch):
    monkeypatch.setenv("QR_VENTANA_SEGUNDOS", "60")
    monkeypatch.setenv("QR_HORAS_TRAS_INICIO", "0")
    s = Settings(database_url=URL)
    assert (s.qr_ventana_segundos, s.qr_horas_tras_inicio) == (60, 0)


@pytest.mark.parametrize("variable, valor", [("QR_VENTANA_SEGUNDOS", "0"), ("QR_HORAS_TRAS_INICIO", "-1")])
def test_valores_invalidos_del_codigo_de_acceso(monkeypatch, variable, valor):
    monkeypatch.setenv(variable, valor)
    with pytest.raises(ValidationError):
        Settings(database_url=URL)
