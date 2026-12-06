"""Fechas relativas -> rango concreto. Lo resuelve el codigo, nunca el modelo de lenguaje."""

import calendar
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

CUANDOS = ("hoy", "manana", "este_finde", "esta_semana", "proximo_finde", "este_mes", "fecha")
SABADO, DOMINGO = 5, 6


def _finde(hoy: date) -> tuple[date, date]:
    """Sabado a domingo de este fin de semana; si ya es domingo, solo hoy."""
    if hoy.weekday() == DOMINGO:
        return hoy, hoy
    sabado = hoy + timedelta(days=SABADO - hoy.weekday())
    return sabado, sabado + timedelta(days=1)


def rango_de_dias(cuando: str | None, hoy: date, fecha: date | None = None) -> tuple[date, date] | None:
    """Primer y ultimo dia (inclusive) del rango, o None si no hay filtro de fecha."""
    if cuando == "hoy":
        return hoy, hoy
    if cuando == "manana":
        return hoy + timedelta(days=1), hoy + timedelta(days=1)
    if cuando == "este_finde":
        return _finde(hoy)
    if cuando == "proximo_finde":
        sabado, _ = _finde(hoy)
        if hoy.weekday() == DOMINGO:
            sabado = hoy + timedelta(days=6)
        else:
            sabado += timedelta(days=7)
        return sabado, sabado + timedelta(days=1)
    if cuando == "esta_semana":
        return hoy, hoy + timedelta(days=DOMINGO - hoy.weekday())
    if cuando == "este_mes":
        return hoy, hoy.replace(day=calendar.monthrange(hoy.year, hoy.month)[1])
    if cuando == "fecha" and fecha is not None:
        return fecha, fecha
    return None


def a_instantes(dias: tuple[date, date], zona: str) -> tuple[datetime, datetime]:
    """[desde, hasta) en la zona horaria del negocio: hasta es el inicio del dia siguiente."""
    tz = ZoneInfo(zona)
    primero, ultimo = dias
    return (
        datetime.combine(primero, time.min, tzinfo=tz),
        datetime.combine(ultimo + timedelta(days=1), time.min, tzinfo=tz),
    )


def hoy_en(zona: str, ahora: datetime | None = None) -> date:
    return (ahora or datetime.now(ZoneInfo(zona))).astimezone(ZoneInfo(zona)).date()


def parsear_fecha(valor: str | None) -> date | None:
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        return None
