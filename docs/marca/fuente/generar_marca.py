"""Genera los SVG del logo de Tik-quet en docs/marca/logo/.

Todo el logo esta dibujado con trazos y formas propias (no depende de
ninguna fuente instalada), asi que los SVG se ven igual en cualquier lado.

Uso:  python docs/marca/fuente/generar_marca.py
"""
from pathlib import Path

SALIDA = Path(__file__).resolve().parent.parent / "logo"

# Paleta principal (ver manual)
NARANJA = "#FF5A1F"   # Naranja Pulso
TINTA = "#1A1423"     # Tinta Noche
CREMA = "#FFF6EC"     # Crema Papel

# ---------------------------------------------------------------- isotipo
# Entrada de 100 x 64 con muescas a los costados y un "tick" (visto bueno)
# calado. Se inclina -10 grados para dar movimiento.
ENTRADA = (
    "M12,0 H88 A12,12 0 0 1 100,12 V22 A10,10 0 0 0 100,42 V52 "
    "A12,12 0 0 1 88,64 H12 A12,12 0 0 1 0,52 V42 A10,10 0 0 0 0,22 "
    "V12 A12,12 0 0 1 12,0 Z"
)
TICK = "M29,33 L43,46 L71,19"
TICK_PUNTOS = ((29, 33), (43, 46), (71, 19))
TICK_GROSOR = 10
INCLINACION = -10


def _contorno_tick():
    """Contorno cerrado del tick (trazo de 10 con puntas y union redondeadas).

    Se calcula como figura para calarlo con fill-rule="evenodd" en lugar de
    usar una mascara: las mascaras dejan filetes finos al exportar a PDF.
    """
    import math

    (ax, ay), (bx, by), (cx, cy) = TICK_PUNTOS
    w = TICK_GROSOR / 2

    def unit(x, y):
        n = math.hypot(x, y)
        return x / n, y / n

    d1 = unit(bx - ax, by - ay)
    d2 = unit(cx - bx, cy - by)
    izq = lambda d: (d[1], -d[0])   # lado interior de la V (arriba)
    der = lambda d: (-d[1], d[0])   # lado exterior (abajo)
    l1, r1, l2, r2 = izq(d1), der(d1), izq(d2), der(d2)
    p = lambda x, y, v: (x + w * v[0], y + w * v[1])
    # vertice interior: interseccion de los dos bordes izquierdos
    bis = unit(l1[0] + l2[0], l1[1] + l2[1])
    seno = math.sqrt((1 - (l1[0] * l2[0] + l1[1] * l2[1])) / 2)  # sin(theta/2)
    cos_medio = math.sqrt(1 - seno * seno)
    interior = (bx + bis[0] * w / cos_medio, by + bis[1] * w / cos_medio)
    f = lambda q: f"{q[0]:.3f},{q[1]:.3f}"
    # Arcos: sweep=1 avanza en sentido horario en pantalla.
    return (
        f"M{f(p(ax, ay, r1))} L{f(p(bx, by, r1))} "
        f"A{w},{w} 0 0 0 {f(p(bx, by, r2))} "      # union redondeada (exterior)
        f"L{f(p(cx, cy, r2))} "
        f"A{w},{w} 0 0 0 {f(p(cx, cy, l2))} "      # punta en C
        f"L{f(interior)} L{f(p(ax, ay, l1))} "
        f"A{w},{w} 0 0 0 {f(p(ax, ay, r1))} Z"     # punta en A
    )


TICK_CONTORNO = _contorno_tick()
ISOTIPO_D = ENTRADA + " " + TICK_CONTORNO


def isotipo(color, id_mascara=None, x=0, y=0, escala=1.0):
    """Grupo del isotipo; caja util aprox. 112 x 82 a escala 1.
    (id_mascara se conserva por compatibilidad; ya no se usan mascaras.)"""
    return f"""
  <g transform="translate({x},{y}) scale({escala}) translate(56,41) rotate({INCLINACION}) translate(-50,-32)">
    <path d="{ISOTIPO_D}" fill="{color}" fill-rule="evenodd"/>
  </g>"""


# --------------------------------------------------------------- logotipo
# Letras monolinea de trazo redondeado, construidas sobre una grilla:
# linea de base y=0, altura x = 36 (eje del trazo), trazo de 11.
TRAZO = 11
ESPACIO = 9  # aire entre letras (de tinta a tinta)
MEDIO = TRAZO / 2


def letra_t(x):
    return (
        f'<path d="M{x+8},-52 V-12 A12,12 0 0 0 {x+20},0 M{x},-34 H{x+21}"/>',
        -MEDIO, 21 + MEDIO,
    )


def letra_i(x, color_punto):
    return (
        f'<path d="M{x},-36 V0"/><circle cx="{x}" cy="-54" r="6.6" fill="{color_punto}" stroke="none"/>',
        -MEDIO, MEDIO,
    )


def letra_k(x):
    return (
        f'<path d="M{x},-58 V0 M{x+23},-36 L{x+3},-17 M{x+9},-22 L{x+25},0"/>',
        -MEDIO, 25 + MEDIO,
    )


def guion(x, color):
    return (
        f'<path d="M{x},-18 H{x+13}" stroke="{color}"/>',
        -MEDIO, 13 + MEDIO,
    )


def letra_q(x):
    return (
        f'<circle cx="{x+18}" cy="-18" r="18"/><path d="M{x+36},-36 V20"/>',
        -MEDIO, 36 + MEDIO,
    )


def letra_u(x):
    return (
        f'<path d="M{x},-36 V-17 A16,16 0 0 0 {x+32},-17 M{x+32},-36 V0"/>',
        -MEDIO, 32 + MEDIO,
    )


def letra_e(x):
    # barra horizontal y arco abierto abajo a la derecha
    return (
        f'<path d="M{x+0.5},-19.5 H{x+35.94} A18,18 0 1 0 {x+27.54},-2.73"/>',
        -MEDIO + 0.5, 36 + MEDIO,
    )


def logotipo(color, color_guion):
    """Devuelve (svg_interno, ancho, alto_arriba, alto_abajo) con origen en
    la linea de base y el borde izquierdo de la tinta en x=0."""
    piezas = []
    cursor = 0.0  # borde derecho de la tinta acumulada

    def poner(fabrica, *args):
        nonlocal cursor
        # primero medimos con x=0 para saber el borde izquierdo
        _, izq, _ = fabrica(0, *args)
        x = (cursor + (ESPACIO if piezas else 0)) - izq
        svg, izq, der = fabrica(x, *args)
        piezas.append(svg)
        cursor = x + der

    poner(letra_t)
    poner(letra_i, color)
    poner(letra_k)
    poner(guion, color_guion)
    poner(letra_q)
    poner(letra_u)
    poner(letra_e)
    poner(letra_t)

    interno = (
        f'<g fill="none" stroke="{color}" stroke-width="{TRAZO}" '
        f'stroke-linecap="round" stroke-linejoin="round" transform="translate({MEDIO},0)">'
        + "".join(piezas)
        + "</g>"
    )
    return interno, cursor + MEDIO, 58 + MEDIO + 3, 20 + MEDIO


def svg(ancho, alto, cuerpo, titulo, fondo=None):
    rect = f'<rect width="{ancho}" height="{alto}" fill="{fondo}"/>' if fondo else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho:.0f} {alto:.0f}" '
        f'width="{ancho:.0f}" height="{alto:.0f}" role="img" aria-label="{titulo}">\n'
        f"  <title>{titulo}</title>{rect}{cuerpo}\n</svg>\n"
    )


def horizontal(color_iso, color_letras, color_guion, id_mascara):
    letras, ancho, arriba, abajo = logotipo(color_letras, color_guion)
    margen = 4
    alto_iso = 82
    escala_iso = 1.25
    alto = max(alto_iso * escala_iso, arriba + abajo) + margen * 2
    ancho_iso = 112 * escala_iso
    sep = 18
    base = margen + (alto - 2 * margen) / 2 + (arriba - abajo) / 2 + 2
    cuerpo = isotipo(color_iso, id_mascara, margen, (alto - alto_iso * escala_iso) / 2, escala_iso)
    cuerpo += f'\n  <g transform="translate({margen + ancho_iso + sep},{base})">{letras}</g>'
    return svg(margen * 2 + ancho_iso + sep + ancho, alto, cuerpo, "Tik-quet")


def principal(color_iso, color_letras, color_guion, id_mascara):
    letras, ancho, arriba, abajo = logotipo(color_letras, color_guion)
    margen = 4
    escala_iso = 1.6
    ancho_iso, alto_iso = 112 * escala_iso, 82 * escala_iso
    ancho_total = max(ancho, ancho_iso) + margen * 2
    sep = 14
    alto_total = margen + alto_iso + sep + arriba + abajo + margen
    cuerpo = isotipo(color_iso, id_mascara, (ancho_total - ancho_iso) / 2, margen, escala_iso)
    cuerpo += (
        f'\n  <g transform="translate({(ancho_total - ancho) / 2},'
        f'{margen + alto_iso + sep + arriba})">{letras}</g>'
    )
    return svg(ancho_total, alto_total, cuerpo, "Tik-quet")


def solo_isotipo(color, id_mascara, fondo=None):
    return svg(112, 82, isotipo(color, id_mascara), "Tik-quet", fondo)


def icono_app(tam=512):
    """Icono cuadrado: fondo Tinta con esquinas redondeadas e isotipo naranja."""
    escala = tam * 0.66 / 112
    x = (tam - 112 * escala) / 2
    y = (tam - 82 * escala) / 2
    cuerpo = (
        f'\n  <rect width="{tam}" height="{tam}" rx="{tam * 0.225}" fill="{TINTA}"/>'
        + isotipo(NARANJA, "m-app", x, y, escala)
    )
    return svg(tam, tam, cuerpo, "Tik-quet")


def favicon():
    """Favicon 32x32: isotipo grande sobre cuadrado naranja, tick calado en Tinta."""
    escala = 32 * 0.86 / 112
    cuerpo = (
        f'\n  <rect width="32" height="32" rx="7" fill="{TINTA}"/>'
        + isotipo(NARANJA, "m-fav", (32 - 112 * escala) / 2, (32 - 82 * escala) / 2, escala)
    )
    return svg(32, 32, cuerpo, "Tik-quet")


ARCHIVOS = {
    "tikquet-logo-principal.svg": lambda: principal(NARANJA, TINTA, NARANJA, "m1"),
    "tikquet-logo-principal-fondo-oscuro.svg": lambda: principal(NARANJA, CREMA, NARANJA, "m2"),
    "tikquet-logo-horizontal.svg": lambda: horizontal(NARANJA, TINTA, NARANJA, "m3"),
    "tikquet-logo-horizontal-fondo-oscuro.svg": lambda: horizontal(NARANJA, CREMA, NARANJA, "m4"),
    "tikquet-logo-mono-positivo.svg": lambda: horizontal(TINTA, TINTA, TINTA, "m5"),
    "tikquet-logo-mono-negativo.svg": lambda: horizontal("#FFFFFF", "#FFFFFF", "#FFFFFF", "m6"),
    "tikquet-logo-principal-mono-positivo.svg": lambda: principal(TINTA, TINTA, TINTA, "m7"),
    "tikquet-logo-principal-mono-negativo.svg": lambda: principal("#FFFFFF", "#FFFFFF", "#FFFFFF", "m8"),
    "tikquet-isotipo.svg": lambda: solo_isotipo(NARANJA, "m9"),
    "tikquet-isotipo-mono-positivo.svg": lambda: solo_isotipo(TINTA, "m10"),
    "tikquet-isotipo-mono-negativo.svg": lambda: solo_isotipo("#FFFFFF", "m11"),
    "tikquet-icono-app.svg": icono_app,
    "tikquet-favicon.svg": favicon,
}


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    for nombre, fabrica in ARCHIVOS.items():
        (SALIDA / nombre).write_text(fabrica(), encoding="utf-8")
        print("escrito", nombre)


if __name__ == "__main__":
    main()
