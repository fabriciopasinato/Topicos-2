"""Genera el manual de marca de Tik-quet (HTML + PDF).

Uso (desde la raiz del repo):
    python docs/marca/fuente/generar_marca.py    # SVG del logo
    python docs/marca/fuente/generar_manual.py   # manual.html y el PDF

Necesita Python 3.10+ y Playwright con Chromium
(pip install playwright && playwright install chromium). Las fuentes se
cargan desde Google Fonts al renderizar, asi que hace falta conexion.
"""
import random
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import generar_marca as gm  # noqa: E402

HTML = AQUI / "manual.html"
PDF = AQUI.parent / "manual-de-marca-tik-quet.pdf"
LOGO = "../logo/"

# ------------------------------------------------------------------ paleta
MARCA = [
    ("Naranja Pulso", "#FF5A1F", "Primario", "Isotipo, botones principales y destacados. Sobre él, el texto va en Tinta Noche."),
    ("Naranja Profundo", "#C2410C", "Primario para texto", "Enlaces y textos de acento sobre fondos claros."),
    ("Lima Neón", "#C6F432", "Acento", "Insignias, etiquetas de categoría y foco en modo oscuro. Siempre con texto Tinta."),
    ("Violeta Butaca", "#6D3BEB", "Secundario", "Ilustración, gráficos, foco en modo claro y enlaces sobre blanco."),
]
NEUTROS = [
    ("Tinta Noche", "#1A1423", "Texto principal en claro y fondo del modo oscuro."),
    ("Grafito", "#2A2233", "Superficies y tarjetas en modo oscuro."),
    ("Humo", "#6B6275", "Texto secundario sobre fondos claros."),
    ("Bruma", "#B8AFC2", "Texto secundario sobre fondos oscuros."),
    ("Arena", "#EADFD3", "Bordes, divisores y estados deshabilitados."),
    ("Crema Papel", "#FFF6EC", "Fondo claro principal."),
    ("Blanco", "#FFFFFF", "Tarjetas y superficies en modo claro."),
]
ESTADOS = [
    ("Éxito", "#15803D", "#4ADE80", "Compra confirmada, entrada validada."),
    ("Error", "#D12C2C", "#FF7B7B", "Pago rechazado, datos inválidos."),
    ("Aviso", "#A35A00", "#FFC23D", "Últimas entradas, reserva por vencer."),
    ("Información", "#2563EB", "#7EA8FF", "Novedades, ayudas y avisos neutros."),
]
C = {n: h for n, h, *_ in MARCA}
C.update({n: h for n, h, _ in NEUTROS})
TINTA, CREMA, NARANJA, LIMA = C["Tinta Noche"], C["Crema Papel"], C["Naranja Pulso"], C["Lima Neón"]


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def cmyk(h):
    r, g, b = (v / 255 for v in rgb(h))
    k = 1 - max(r, g, b)
    if k >= 1:
        return (0, 0, 0, 100)
    return tuple(round(v * 100) for v in ((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k))


def luminancia(h):
    canales = [v / 255 for v in rgb(h)]
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in canales]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contraste(a, b):
    la, lb = luminancia(a), luminancia(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def nivel(r):
    if r >= 7:
        return "AAA", "ok"
    if r >= 4.5:
        return "AA", "ok"
    if r >= 3:
        return "Solo ≥ 24 px y gráficos", "medio"
    return "No usar para texto", "mal"


# Los estados tienen que cumplir AA sobre los fondos donde se usan.
for _n, claro, oscuro, _u in ESTADOS:
    assert contraste(claro, CREMA) >= 4.5 and contraste(claro, "#FFFFFF") >= 4.5, _n
    assert contraste(oscuro, TINTA) >= 4.5 and contraste(oscuro, C["Grafito"]) >= 4.5, _n


# ------------------------------------------------------------ utilidades
def img(nombre, estilo="", alt="Logo de Tik-quet"):
    return f'<img src="{LOGO}{nombre}" style="{estilo}" alt="{alt}">'


def qr(semilla=7, celdas=25, tam=100, color=TINTA):
    """QR decorativo (no codifica nada): patron de ejemplo para maquetas."""
    rnd = random.Random(semilla)
    m = tam / celdas
    rects = []

    def buscador(cx, cy):
        return (
            f'<rect x="{cx*m}" y="{cy*m}" width="{7*m}" height="{7*m}" fill="{color}"/>'
            f'<rect x="{(cx+1)*m}" y="{(cy+1)*m}" width="{5*m}" height="{5*m}" fill="#fff"/>'
            f'<rect x="{(cx+2)*m}" y="{(cy+2)*m}" width="{3*m}" height="{3*m}" fill="{color}"/>'
        )

    for y in range(celdas):
        for x in range(celdas):
            en_buscador = (x < 8 and y < 8) or (x > celdas - 9 and y < 8) or (x < 8 and y > celdas - 9)
            if not en_buscador and rnd.random() < 0.48:
                rects.append(f'<rect x="{x*m:.2f}" y="{y*m:.2f}" width="{m:.2f}" height="{m:.2f}" fill="{color}"/>')
    return (
        f'<svg viewBox="0 0 {tam} {tam}" xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">'
        f'<rect width="{tam}" height="{tam}" fill="#fff"/>{"".join(rects)}'
        f'{buscador(0, 0)}{buscador(celdas - 7, 0)}{buscador(0, celdas - 7)}</svg>'
    )


def pagina(num, seccion, titulo, cuerpo, oscura=False, clase=""):
    return f"""
<section class="pag {'oscura' if oscura else ''} {clase}">
  <header class="cab"><span class="sec">{seccion}</span><span class="marca-cab">Tik-quet · Manual de marca</span></header>
  <h2>{titulo}</h2>
  {cuerpo}
  <footer class="pie"><span>{num:02d}</span></footer>
</section>"""


# Iconos de linea propios para la interfaz
ICONOS = {
    "guardar": '<path d="M6 3h12v18l-6-4-6 4z"/>',
    "compartir": '<path d="M12 3v12M7 8l5-5 5 5M5 13v7h14v-7"/>',
    "calendario": '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "volumen": '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 9l4 6M21 9l-4 6"/>',
    "buscar": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    "inicio": '<path d="M3 11l9-8 9 8v10h-6v-6H9v6H3z"/>',
    "entradas": '<path d="M3 7h18v3a2 2 0 0 0 0 4v3H3v-3a2 2 0 0 0 0-4z"/>',
    "perfil": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',
    "pin": '<path d="M12 21s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12z"/><circle cx="12" cy="9" r="2.5"/>',
}


def icono(nombre, tam=18, color="currentColor"):
    return (
        f'<svg class="ico" width="{tam}" height="{tam}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{ICONOS[nombre]}</svg>'
    )


# Afiches de ejemplo hechos con la paleta (sin fotos de terceros)
AFICHES = {
    "recital": "background: radial-gradient(circle at 72% 28%, #FF5A1F 0 18%, transparent 19%), "
               "radial-gradient(circle at 30% 75%, #C6F432 0 9%, transparent 10%), "
               "repeating-linear-gradient(-12deg, #6D3BEB 0 14px, #5A2FD0 14px 28px);",
    "deporte": "background: linear-gradient(160deg, transparent 55%, #1A1423 55% 62%, transparent 62%), "
               "radial-gradient(circle at 25% 30%, #FFF6EC 0 12%, transparent 13%), "
               "linear-gradient(135deg, #C6F432, #7FB21B);",
    "teatro": "background: radial-gradient(ellipse at 50% -10%, #FFC23D 0 30%, transparent 55%), "
              "repeating-linear-gradient(90deg, #8E1B1B 0 18px, #6E1414 18px 36px);",
    "festival": "background: radial-gradient(circle at 50% 110%, #FF5A1F 0 35%, transparent 36%), "
                "radial-gradient(circle at 50% 110%, #FFC23D 0 45%, transparent 46%), "
                "linear-gradient(180deg, #2A2233, #6D3BEB);",
    "charla": "background: radial-gradient(circle at 70% 40%, #FFF6EC 0 6%, transparent 7%), "
              "repeating-radial-gradient(circle at 70% 40%, #2563EB 0 10px, #1B4FC4 10px 20px);",
}

# ------------------------------------------------------------------- CSS
CSS = """
@page { size: 297mm 210mm; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: 'DM Sans', sans-serif; color: #1A1423; font-size: 10pt; line-height: 1.45;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.pag { width: 297mm; height: 210mm; position: relative; overflow: hidden; break-after: page;
  background: #FFF6EC; padding: 14mm 18mm 16mm; }
.pag.oscura { background: #1A1423; color: #FFF6EC; }
.cab { display: flex; justify-content: space-between; font-size: 7.5pt; letter-spacing: .12em;
  text-transform: uppercase; font-weight: 700; color: #6B6275; }
.oscura .cab { color: #B8AFC2; }
.cab .sec { color: #C2410C; }
.oscura .cab .sec { color: #FF5A1F; }
.pie { position: absolute; bottom: 9mm; right: 18mm; font: 500 8pt 'DM Mono', monospace; color: #6B6275; }
.oscura .pie { color: #B8AFC2; }
.pie::before { content: ''; position: absolute; right: 7mm; top: 50%; width: 30mm; border-top: 1.2pt dashed currentColor; opacity: .5; }
h1, h2, h3, h4 { font-family: 'Bricolage Grotesque', sans-serif; margin: 0; letter-spacing: -.02em; line-height: 1.05; }
h2 { font-size: 30pt; font-weight: 800; margin: 5mm 0 7mm; }
h3 { font-size: 14pt; font-weight: 700; margin: 0 0 2.5mm; }
h4 { font-size: 10.5pt; font-weight: 700; margin: 0 0 1.5mm; letter-spacing: -.01em; }
p { margin: 0 0 2.5mm; }
.tenue { color: #6B6275; }
.oscura .tenue { color: #B8AFC2; }
.mono { font-family: 'DM Mono', monospace; }
.over { font-size: 7.5pt; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
.grid { display: grid; gap: 8mm; }
.g2 { grid-template-columns: 1fr 1fr; }
.g3 { grid-template-columns: repeat(3, 1fr); }
.g4 { grid-template-columns: repeat(4, 1fr); }
.caja { border-radius: 4mm; padding: 6mm; }
.claro { background: #FFFFFF; }
.borde { border: 1pt solid #EADFD3; }
.fondo-tinta { background: #1A1423; color: #FFF6EC; }
.fondo-crema { background: #FFF6EC; }
.fondo-naranja { background: #FF5A1F; color: #1A1423; }
.centro { display: flex; align-items: center; justify-content: center; flex-direction: column; }
.etq { font-size: 7.5pt; color: #6B6275; margin-top: 2mm; }
.oscura .etq, .fondo-tinta .etq { color: #B8AFC2; }
ul.lista { margin: 0; padding-left: 4.5mm; }
ul.lista li { margin-bottom: 1.6mm; }
.chip { display: inline-block; font-size: 7pt; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
  padding: .8mm 2.6mm; border-radius: 99mm; background: #C6F432; color: #1A1423; }
.chip.violeta { background: #6D3BEB; color: #fff; }
.chip.borde-c { background: transparent; border: 1pt solid currentColor; color: inherit; }

/* portada */
.portada { padding: 0; display: flex; }
.portada .izq { flex: 1.25; padding: 18mm; display: flex; flex-direction: column; justify-content: space-between; }
.portada .der { flex: 1; background: #FF5A1F; position: relative; overflow: hidden; }
.portada h1 { font-size: 54pt; font-weight: 800; line-height: .95; }
.tira { position: absolute; width: 150mm; height: 52mm; border-radius: 6mm; transform: rotate(-10deg); }

/* color */
.muestra { border-radius: 4mm; overflow: hidden; background: #fff; border: 1pt solid #EADFD3; }
.muestra .tono { height: 30mm; padding: 3mm 4mm; display: flex; align-items: flex-end; font-weight: 700; font-size: 8pt; }
.muestra .datos { padding: 3mm 4mm 3.5mm; font-size: 7.6pt; }
.muestra .datos b { font-family: 'Bricolage Grotesque'; font-size: 10.5pt; display: block; margin-bottom: 1mm; }
.muestra .datos .mono { font-size: 7.2pt; line-height: 1.55; }
.neutro { display: flex; flex-direction: column; border-radius: 3mm; overflow: hidden; border: 1pt solid #EADFD3; background:#fff; }
.neutro .tono { height: 16mm; }
.neutro .datos { padding: 2mm 2.6mm; font-size: 6.8pt; line-height: 1.4; }
.neutro .datos b { font-size: 8pt; display: block; }
table { border-collapse: collapse; width: 100%; }
td, th { text-align: left; padding: 1.7mm 2mm; border-bottom: 1pt solid #EADFD3; vertical-align: middle; font-size: 8.4pt; }
th { font-size: 7pt; letter-spacing: .1em; text-transform: uppercase; color: #6B6275; }
.par { display: inline-flex; align-items: center; justify-content: center; width: 30mm; height: 8mm; border-radius: 2mm; font-weight: 700; font-size: 9pt; }
.nivel { font-size: 7.2pt; font-weight: 700; padding: .6mm 2.2mm; border-radius: 99mm; white-space: nowrap; }
.nivel.ok { background: #DCF5E3; color: #15803D; }
.nivel.medio { background: #FFF1CC; color: #7A4300; }
.nivel.mal { background: #FBE0E0; color: #B42323; }

/* tipografia */
.espec { border-radius: 4mm; padding: 6mm; background: #fff; border: 1pt solid #EADFD3; }
.espec .aa { font-size: 64pt; line-height: 1; margin: 2mm 0 3mm; }
.voz td { font-size: 10pt; padding: 4.2mm 2.5mm; }
.jer td { border-bottom: 1pt solid #EADFD3; padding: 2.2mm 2mm; }
.jer .muestra-t { color: #1A1423; }

/* botones */
.btn { display: inline-flex; align-items: center; justify-content: center; gap: 2mm; height: 11mm; padding: 0 5.5mm;
  border-radius: 99mm; font: 700 11pt 'DM Sans'; border: 0; white-space: nowrap; }
.btn.prim { background: #FF5A1F; color: #1A1423; }
.btn.sec { background: transparent; color: #1A1423; box-shadow: inset 0 0 0 1.6pt #1A1423; }
.btn.ter { background: transparent; color: #C2410C; text-decoration: underline; text-underline-offset: 1mm; padding: 0 3mm; }
.btn.des { background: #EADFD3; color: #6B6275; }
.btn.pel { background: #D12C2C; color: #fff; }
.btn.foco { outline: 2.2pt solid #6D3BEB; outline-offset: 1mm; }
.fondo-tinta .btn.sec { color: #FFF6EC; box-shadow: inset 0 0 0 1.6pt #FFF6EC; }
.fondo-tinta .btn.ter { color: #FF5A1F; }
.fondo-tinta .btn.des { background: #2A2233; color: #B8AFC2; }
.fondo-tinta .btn.pel { background: #FF7B7B; color: #1A1423; }
.fondo-tinta .btn.foco { outline-color: #C6F432; }

/* tarjeta de evento */
.tarjeta { width: 74mm; border-radius: 4.5mm; overflow: hidden; background: #fff; box-shadow: 0 1mm 4mm rgba(26,20,35,.12); }
.tarjeta .afiche { height: 40mm; position: relative; }
.tarjeta .afiche .chip { position: absolute; left: 3mm; top: 3mm; }
.tarjeta .fecha { position: absolute; right: 3mm; bottom: -6mm; width: 13mm; height: 14mm; border-radius: 3mm; background: #1A1423;
  color: #FFF6EC; text-align: center; font: 800 13pt/1 'Bricolage Grotesque'; padding-top: 2.2mm; }
.tarjeta .fecha small { display: block; font: 700 6pt 'DM Sans'; letter-spacing: .1em; margin-top: .6mm; color: #C6F432; }
.tarjeta .info { padding: 4mm 4mm 4.5mm; }
.tarjeta h4 { font-size: 13pt; margin: 0 0 1mm; max-width: 52mm; }
.tarjeta .lugar { font-size: 8pt; color: #6B6275; display: flex; align-items: center; gap: 1mm; }
.tarjeta .pie-t { display: flex; justify-content: space-between; align-items: center; margin-top: 3.5mm; }
.tarjeta .precio { font-size: 7.5pt; color: #6B6275; }
.tarjeta .precio b { display: block; font: 700 11pt 'DM Sans'; color: #1A1423; }
.tarjeta .btn { height: 9mm; font-size: 9pt; padding: 0 4.5mm; }
.tarjeta.osc { background: #2A2233; color: #FFF6EC; }
.tarjeta.osc .lugar, .tarjeta.osc .precio { color: #B8AFC2; }
.tarjeta.osc .precio b { color: #FFF6EC; }
.tarjeta.osc .fecha { background: #FF5A1F; color: #1A1423; }
.tarjeta.osc .fecha small { color: #1A1423; }

/* celulares */
.cel { width: 62mm; height: 128mm; border-radius: 9mm; background: #0E0A13; padding: 2mm; box-shadow: 0 2mm 6mm rgba(26,20,35,.25); flex: none; }
.pantalla { width: 100%; height: 100%; border-radius: 7.4mm; overflow: hidden; position: relative; background: #1A1423; color: #FFF6EC; }
.isla { position: absolute; top: 2.2mm; left: 50%; transform: translateX(-50%); width: 17mm; height: 4.4mm; border-radius: 99mm; background: #0E0A13; z-index: 5; }
.estado { position: absolute; top: 2.4mm; left: 6mm; right: 6mm; display: flex; justify-content: space-between; font: 700 6.5pt 'DM Sans'; z-index: 4; }
.slide { position: absolute; left: 0; right: 0; height: 100%; }
.slide .media { position: absolute; inset: 0; }
.slide .velo { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(26,20,35,.55) 0%, rgba(26,20,35,0) 22%, rgba(26,20,35,0) 45%, rgba(26,20,35,.92) 78%); }
.slide .textos { position: absolute; left: 4mm; right: 13mm; bottom: 19mm; }
.slide h4 { font-size: 15pt; line-height: 1; margin: 1.6mm 0 1.2mm; letter-spacing: -.02em; }
.slide .meta { font-size: 6.8pt; color: #E6DDEF; line-height: 1.35; }
.slide .compra { display: flex; align-items: center; gap: 2.5mm; margin-top: 2.6mm; }
.slide .compra .btn { height: 8mm; font-size: 8pt; padding: 0 4mm; }
.slide .compra span { font-size: 6.6pt; color: #E6DDEF; }
.slide .compra span b { display: block; font-size: 8.5pt; color: #fff; }
.riel { position: absolute; right: 2.6mm; bottom: 22mm; display: flex; flex-direction: column; gap: 3.4mm; align-items: center; }
.riel div { text-align: center; font-size: 5.6pt; font-weight: 700; }
.riel .boton-r { width: 8.6mm; height: 8.6mm; border-radius: 99mm; background: rgba(26,20,35,.55); display: flex; align-items: center; justify-content: center; margin-bottom: .6mm; }
.progreso { position: absolute; left: 4mm; right: 4mm; bottom: 15.5mm; height: .8mm; border-radius: 99mm; background: rgba(255,246,236,.3); }
.progreso i { display: block; height: 100%; width: 42%; background: #C6F432; border-radius: 99mm; }
.solapas { position: absolute; top: 9mm; left: 0; right: 0; display: flex; justify-content: center; gap: 4mm; font-size: 7.5pt; font-weight: 700; z-index: 3; }
.solapas span { opacity: .7; }
.solapas .act { opacity: 1; border-bottom: .8mm solid #FF5A1F; padding-bottom: .6mm; }
.navb { position: absolute; left: 0; right: 0; bottom: 0; height: 13mm; background: #1A1423; display: flex; justify-content: space-around; align-items: center; z-index: 3; border-top: .3mm solid #2A2233; }
.navb div { font-size: 5.4pt; text-align: center; color: #B8AFC2; display: flex; flex-direction: column; align-items: center; gap: .6mm; }
.navb .act { color: #FF5A1F; }
.hoja { position: absolute; left: 0; right: 0; bottom: 0; background: #FFF6EC; color: #1A1423; border-radius: 5mm 5mm 0 0; padding: 3mm 4mm 4mm; z-index: 6; }
.hoja .asa { width: 10mm; height: 1mm; border-radius: 99mm; background: #EADFD3; margin: 0 auto 3mm; }
.opcion { display: flex; justify-content: space-between; align-items: center; border: 1pt solid #EADFD3; border-radius: 3mm; padding: 2.2mm 3mm; margin-bottom: 2mm; font-size: 7.4pt; background: #fff; }
.opcion.sel { border: 1.4pt solid #1A1423; }
.opcion b { font-size: 8pt; }
.flecha { font: 700 7pt 'DM Sans'; display: flex; flex-direction: column; align-items: center; gap: 1mm; color: #6B6275; }

/* entrada */
.entrada { display: flex; width: 236mm; height: 84mm; filter: drop-shadow(0 1.5mm 3mm rgba(26,20,35,.18)); }
.entrada .cuerpo { flex: 1; background: #1A1423; color: #FFF6EC; border-radius: 5mm 0 0 5mm; position: relative; display: flex; overflow: hidden; }
.entrada .franja { width: 40mm; position: relative; }
.entrada .datos-e { flex: 1; padding: 6mm 7mm; display: flex; flex-direction: column; justify-content: space-between; }
.entrada .talon { width: 64mm; background: #FFFFFF; border-radius: 0 5mm 5mm 0; padding: 6mm; display: flex; flex-direction: column; align-items: center; justify-content: space-between; position: relative; }
.entrada .corte { width: 0; position: relative; border-left: 1.4pt dashed #B8AFC2; background: #1A1423; }
.muesca { position: absolute; width: 9mm; height: 9mm; border-radius: 99mm; background: #FFF6EC; left: 50%; transform: translateX(-50%); z-index: 3; }
.campo { font-family: 'DM Mono', monospace; }
.campo small { display: block; font: 700 6.4pt 'DM Sans'; letter-spacing: .12em; text-transform: uppercase; color: #B8AFC2; margin-bottom: .6mm; }
.campo span { font-size: 13pt; font-weight: 500; }
.anota { font-size: 7.6pt; color: #6B6275; display: flex; gap: 2mm; align-items: baseline; }
.anota b { font-family: 'DM Mono'; color: #C2410C; }
"""


# ----------------------------------------------------------------- paginas
def p_portada():
    return f"""
<section class="pag oscura portada">
  <div class="izq">
    <div>{img('tikquet-logo-horizontal-fondo-oscuro.svg', 'height:20mm')}</div>
    <div>
      <div class="over" style="color:#C6F432;margin-bottom:4mm">Manual de identidad visual</div>
      <h1>Tu entrada,<br>en un tik.</h1>
      <p class="tenue" style="margin-top:6mm;max-width:120mm;font-size:11pt">Cómo se ve, cómo suena y cómo se usa la marca de la ticketera para recitales, teatro, deporte, festivales y conferencias.</p>
    </div>
    <div class="mono tenue" style="font-size:8pt">v1.0 · Noviembre 2026 · Tópicos II · UNLP</div>
  </div>
  <div class="der">
    <div style="position:absolute;left:22mm;top:26mm;width:80mm;z-index:2">{img('tikquet-isotipo-mono-positivo.svg', 'width:100%')}</div>
    <div class="tira" style="background:#C6F432;left:40mm;top:118mm;width:120mm"></div>
    <div class="tira" style="background:#6D3BEB;left:-30mm;top:168mm;width:130mm"></div>
  </div>
</section>"""


def p_indice():
    items = [
        ("01", "Concepto y personalidad", "03"), ("02", "Logo y versiones", "05"),
        ("03", "Área de seguridad y tamaño mínimo", "08"), ("04", "Usos incorrectos", "09"),
        ("05", "Color", "10"), ("06", "Tipografía", "13"),
        ("07", "Aplicaciones", "15"), ("08", "Archivos", "19"),
    ]
    filas = "".join(
        f'<div style="display:flex;align-items:baseline;gap:4mm;padding:2.6mm 0;border-bottom:1pt solid #EADFD3">'
        f'<span class="mono" style="color:#C2410C;font-size:9pt">{n}</span>'
        f'<span style="font:700 14pt \'Bricolage Grotesque\';flex:1">{t}</span>'
        f'<span class="mono tenue">{p}</span></div>'
        for n, t, p in items
    )
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1.3fr 1fr;gap:16mm">
  <div>{filas}</div>
  <div>
    <h3>Para qué sirve este manual</h3>
    <p>Reúne las reglas para usar la identidad de Tik-quet de forma coherente en la app, en las entradas, en redes y en cualquier pieza impresa. Si algo no está contemplado, la pregunta guía es: <b>¿se lee rápido, se siente vivo y transmite confianza?</b></p>
    <p>Todos los archivos del logo están en <span class="mono">docs/marca/logo/</span> en formato SVG. No redibujes el logo: usá siempre esos archivos.</p>
    <div class="caja fondo-tinta" style="margin-top:6mm">
      <div class="over" style="color:#C6F432;margin-bottom:2mm">Sobre el nombre</div>
      <p style="margin:0">«Tik-quet» juega con <i>ticket</i> y con el <i>tick</i> ✓ de una entrada validada, y guiña a la cultura del video corto. La referencia vive <b>solo en el nombre y en el tono</b>: la identidad visual es propia y no usa logos, colores ni tipografías de otras marcas.</p>
    </div>
  </div>
</div>"""
    return pagina(2, "Contenido", "Índice", cuerpo)


def p_concepto():
    rubros = ["Recitales", "Teatro", "Deporte", "Festivales", "Conferencias"]
    chips = " ".join(f'<span class="chip" style="font-size:8pt;padding:1.2mm 3.4mm;margin:0 1.4mm 2mm 0">{r}</span>' for r in rubros)
    atributos = [
        ("Ágil", "Comprar una entrada lleva segundos. Pocos pasos, mensajes cortos, nada de esperas innecesarias."),
        ("Enérgica", "Transmite la previa del evento: color intenso, movimiento y ganas de ir."),
        ("Cercana", "Habla de vos, como un amigo que sabe dónde está la movida. Sin jerga corporativa."),
        ("Confiable", "Tu plata y tu lugar están seguros. Claridad en precios, comprobantes y validación."),
    ]
    tarjetas = "".join(
        f'<div class="caja claro borde"><div class="mono" style="color:#C2410C;font-size:8pt;margin-bottom:3mm">0{i+1}</div>'
        f'<h3>{t}</h3><p class="tenue" style="margin:0">{d}</p></div>'
        for i, (t, d) in enumerate(atributos)
    )
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1fr 1.5fr;gap:14mm">
  <div>
    <p style="font:700 19pt/1.15 'Bricolage Grotesque';letter-spacing:-.02em;margin-bottom:5mm">Tik-quet es la plataforma para descubrir eventos y conseguir tu entrada en un tik.</p>
    <p>Reúne en un solo lugar lo que pasa en la ciudad: del recital de la banda que seguís a la obra de teatro del finde, el partido, el festival del verano o la charla que te recomendaron.</p>
    <p><b>Público:</b> personas de 18 a 35 años, nativas digitales, que deciden sus planes desde el celular y descubren eventos mirando contenido en formato vertical.</p>
    <div style="margin-top:5mm">{chips}</div>
  </div>
  <div>
    <div class="over tenue" style="margin-bottom:3mm">Personalidad</div>
    <div class="grid g2" style="gap:5mm">{tarjetas}</div>
    <div class="grid g2" style="gap:5mm;margin-top:5mm">
      <div class="caja fondo-tinta" style="padding:4.5mm 6mm"><div class="over" style="color:#C6F432;margin-bottom:1.5mm">Es</div>Joven, directa, colorida, ágil y clara con la plata.</div>
      <div class="caja borde" style="padding:4.5mm 6mm"><div class="over" style="color:#D12C2C;margin-bottom:1.5mm">No es</div>Infantil, gritona, corporativa ni una copia de una red social.</div>
    </div>
  </div>
</div>"""
    return pagina(3, "01 · Concepto y personalidad", "Concepto", cuerpo)


def p_voz():
    filas = [
        ("Confirmación de compra", "¡Listo! Tus 2 entradas ya están en <b>Mis entradas</b>.", "Su transacción ha sido procesada exitosamente."),
        ("Error de pago", "No pudimos cobrar con esa tarjeta. Probá con otra o revisá los datos.", "Error 402: pago rechazado por la entidad emisora."),
        ("Pocas entradas", "Quedan pocas. Si vas, no lo dejes para mañana.", "¡¡¡ÚLTIMAS ENTRADAS!!! ¡¡COMPRÁ YA!!"),
        ("Evento cancelado", "El evento se canceló. Te devolvemos el total en 5 días hábiles.", "Lamentamos informarle que el evento no se realizará."),
    ]
    tabla = "".join(
        f'<tr><td style="width:44mm"><b>{s}</b></td><td><span style="color:#15803D;font-weight:700">✓</span> {si}</td>'
        f'<td class="tenue"><span style="color:#D12C2C;font-weight:700">✕</span> {no}</td></tr>'
        for s, si, no in filas
    )
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1fr 2fr;gap:14mm">
  <div>
    <h3>Cómo habla Tik-quet</h3>
    <ul class="lista">
      <li>Tuteo rioplatense: <i>vos, comprá, elegí</i>.</li>
      <li>Frases cortas, verbo primero. Un mensaje, una idea.</li>
      <li>Entusiasmo con medida: un signo de exclamación como máximo, sin mayúsculas sostenidas.</li>
      <li>Claridad ante todo en plata, fechas y lugares: números completos, sin letra chica.</li>
      <li>Ante un problema: qué pasó y qué hacer, sin culpar a la persona.</li>
    </ul>
    <div class="caja fondo-naranja" style="margin-top:6mm">
      <div class="over" style="margin-bottom:1.5mm">Frase de marca</div>
      <div style="font:800 20pt/1.05 'Bricolage Grotesque';letter-spacing:-.02em">Tu entrada, en un tik.</div>
    </div>
  </div>
  <div>
    <table class="voz">
      <tr><th>Situación</th><th>Así sí</th><th>Así no</th></tr>
      {tabla}
    </table>
  </div>
</div>"""
    return pagina(4, "01 · Concepto y personalidad", "Tono de voz", cuerpo)


def construccion_svg():
    """Plano del isotipo sin inclinar, con cotas."""
    cota = "#C2410C"
    return f"""
<svg viewBox="-30 -26 160 116" xmlns="http://www.w3.org/2000/svg" style="width:100%">
  <defs><pattern id="grilla" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M4 0H0V4" fill="none" stroke="#EADFD3" stroke-width=".3"/></pattern></defs>
  <rect x="-30" y="-26" width="160" height="116" fill="url(#grilla)"/>
  <path d="{gm.ISOTIPO_D}" fill="{NARANJA}" fill-rule="evenodd"/>
  <path d="{gm.TICK}" fill="none" stroke="{TINTA}" stroke-width=".5" stroke-dasharray="1.5 1"/>
  <circle cx="0" cy="32" r="10" fill="none" stroke="{TINTA}" stroke-width=".4" stroke-dasharray="1 1"/>
  <circle cx="100" cy="32" r="10" fill="none" stroke="{TINTA}" stroke-width=".4" stroke-dasharray="1 1"/>
  <g stroke="{cota}" stroke-width=".4" fill="{cota}" font-family="DM Mono" font-size="4">
    <path d="M0 -10 H100 M0 -13 V-7 M100 -13 V-7"/><text x="50" y="-13" text-anchor="middle" stroke="none">100</text>
    <path d="M-12 0 V64 M-15 0 H-9 M-15 64 H-9"/><text x="-14" y="34" text-anchor="end" stroke="none">64</text>
    <path d="M100 32 L118 32"/><text x="119" y="33.5" stroke="none">r 10</text>
    <path d="M88 0 L96 -6"/><text x="97" y="-6" stroke="none">r 12</text>
    <path d="M43 46 L43 78"/><text x="43" y="83" text-anchor="middle" stroke="none">tick · trazo 10</text>
  </g>
</svg>"""


def p_logo():
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1.1fr 1fr;gap:12mm">
  <div class="caja claro borde centro" style="height:132mm">
    {img('tikquet-logo-principal.svg', 'width:92mm')}
    <div class="etq" style="margin-top:6mm">Versión principal · uso preferido</div>
  </div>
  <div>
    <h3>Construcción</h3>
    <p>El <b>isotipo</b> es una entrada con muescas laterales y un <b>tick</b> calado: la entrada validada. Se inclina <b>−10°</b> para sumar movimiento, como una entrada que sale volando del celular.</p>
    <p>El <b>logotipo</b> está dibujado a medida con un trazo monolínea redondeado (no es una fuente). El guion en Naranja Pulso une <i>tik</i> y <i>quet</i>, y repite el color del isotipo.</p>
    <div class="caja claro borde" style="padding:3mm;margin-top:4mm">{construccion_svg()}</div>
    <p class="etq">Medidas en unidades del isotipo sin inclinar. El tick siempre es calado: deja ver el fondo.</p>
  </div>
</div>"""
    return pagina(5, "02 · Logo", "Logo principal", cuerpo)


def p_versiones():
    def bloque(fondo, archivo, estilo, etq, clase=""):
        return (f'<div class="caja centro {clase}" style="background:{fondo};height:58mm">'
                f'{img(archivo, estilo)}<div class="etq">{etq}</div></div>')
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1fr 1.5fr 0.8fr;gap:6mm">
  {bloque('#FFFFFF', 'tikquet-logo-principal.svg', 'height:34mm', 'Principal · fondo claro', 'borde')}
  {bloque('#FFFFFF', 'tikquet-logo-horizontal.svg', 'height:20mm', 'Horizontal · fondo claro', 'borde')}
  {bloque('#FFFFFF', 'tikquet-isotipo.svg', 'height:26mm', 'Isotipo', 'borde')}
  {bloque(TINTA, 'tikquet-logo-principal-fondo-oscuro.svg', 'height:34mm', 'Principal · fondo oscuro', 'fondo-tinta')}
  {bloque(TINTA, 'tikquet-logo-horizontal-fondo-oscuro.svg', 'height:20mm', 'Horizontal · fondo oscuro', 'fondo-tinta')}
  {bloque(TINTA, 'tikquet-isotipo.svg', 'height:26mm', 'Isotipo · fondo oscuro', 'fondo-tinta')}
</div>
<div class="grid g3" style="gap:6mm;margin-top:6mm">
  <p class="tenue"><b style="color:#1A1423">Principal (vertical).</b> Portadas, afiches, pantallas de bienvenida y piezas cuadradas.</p>
  <p class="tenue"><b style="color:#1A1423">Horizontal.</b> Encabezado de la app y la web, firmas de mail, entradas y espacios apaisados.</p>
  <p class="tenue"><b style="color:#1A1423">Isotipo.</b> Ícono de app, favicon, avatar en redes y sellos. Solo cuando la marca ya está presente o el espacio es chico.</p>
</div>"""
    return pagina(6, "02 · Logo", "Versiones", cuerpo)


def p_mono():
    cuerpo = f"""
<div class="grid g2" style="gap:6mm">
  <div class="caja claro borde centro" style="height:50mm">{img('tikquet-logo-mono-positivo.svg', 'height:20mm')}<div class="etq">Monocromática positiva · Tinta Noche</div></div>
  <div class="caja fondo-tinta centro" style="height:50mm">{img('tikquet-logo-mono-negativo.svg', 'height:20mm')}<div class="etq">Monocromática negativa · blanco</div></div>
</div>
<div class="grid g4" style="gap:6mm;margin-top:6mm">
  <div class="caja claro borde centro" style="height:46mm">{img('tikquet-logo-principal-mono-positivo.svg', 'height:28mm')}<div class="etq">Principal positiva</div></div>
  <div class="caja fondo-tinta centro" style="height:46mm">{img('tikquet-logo-principal-mono-negativo.svg', 'height:28mm')}<div class="etq">Principal negativa</div></div>
  <div class="caja fondo-naranja centro" style="height:46mm">{img('tikquet-logo-principal-mono-positivo.svg', 'height:28mm')}<div class="etq" style="color:#1A1423">Positiva sobre Naranja Pulso</div></div>
  <div class="caja centro" style="height:46mm;background:#6D3BEB">{img('tikquet-logo-principal-mono-negativo.svg', 'height:28mm')}<div class="etq" style="color:#fff">Negativa sobre Violeta Butaca</div></div>
</div>
<p class="tenue" style="margin-top:6mm;max-width:210mm">Usá las versiones de un solo color cuando la impresión es a una tinta (sellos, serigrafía, grabados, facturas) o cuando el logo va sobre un color de la paleta. Sobre Naranja Pulso o Lima Neón, el logo va siempre en Tinta Noche.</p>"""
    return pagina(7, "02 · Logo", "Versiones monocromáticas", cuerpo)


def p_seguridad():
    # en el SVG horizontal (alto 110 u.), la altura de la «u» es 47 u.
    alto = 26  # mm
    x = alto * 47 / 110
    cuadro = lambda pos: f'<div style="position:absolute;{pos};width:{x}mm;height:{x}mm;background:rgba(255,90,31,.18);border:.8pt solid #FF5A1F;display:flex;align-items:center;justify-content:center;font:700 9pt \'DM Mono\';color:#C2410C">x</div>'
    minimos = [
        ("tikquet-logo-horizontal.svg", "height:8mm", "Horizontal", "30 mm · 120 px de ancho"),
        ("tikquet-logo-principal.svg", "height:15mm", "Principal", "18 mm · 72 px de ancho"),
        ("tikquet-isotipo.svg", "width:6mm", "Isotipo", "6 mm · 24 px de ancho"),
    ]
    filas = "".join(
        f'<div style="display:flex;align-items:center;gap:6mm;padding:4mm 0;border-bottom:1pt solid #EADFD3">'
        f'<div style="width:36mm;display:flex;justify-content:center">{img(a, e)}</div>'
        f'<div><b>{n}</b><div class="tenue mono" style="font-size:8pt">{m}</div></div></div>'
        for a, e, n, m in minimos
    )
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1.35fr 1fr;gap:14mm">
  <div>
    <h3>Área de seguridad</h3>
    <p class="tenue">Alrededor del logo dejá siempre un espacio libre igual a <b style="color:#1A1423">x</b>, la altura de la letra «u» del logotipo. Ningún texto, borde o imagen puede entrar en esa zona.</p>
    <div class="caja claro borde centro" style="height:98mm;margin-top:4mm">
      <div style="position:relative;padding:{x}mm;border:1pt dashed #C2410C">
        {img('tikquet-logo-horizontal.svg', f'height:{alto}mm;display:block')}
        {cuadro('left:0;top:0')}{cuadro('right:0;top:0')}{cuadro('left:0;bottom:0')}{cuadro('right:0;bottom:0')}
      </div>
    </div>
  </div>
  <div>
    <h3>Tamaño mínimo</h3>
    <p class="tenue">Por debajo de estas medidas el logotipo pierde legibilidad. Las muestras están impresas al tamaño mínimo real.</p>
    {filas}
    <p class="etq" style="margin-top:4mm">Para 16 y 32 px usá el archivo <span class="mono">tikquet-favicon.svg</span>, que está optimizado para tamaños chicos.</p>
  </div>
</div>"""
    return pagina(8, "03 · Área de seguridad y tamaño mínimo", "Espacio y escala", cuerpo)


def p_incorrectos():
    h = "tikquet-logo-horizontal.svg"
    casos = [
        ("No deformar ni estirar.", f'<div class="centro" style="height:100%">{img(h, "height:10mm;transform:scale(1.25,.7)")}</div>'),
        ("No cambiar la inclinación ni rotar el logo.", f'<div class="centro" style="height:100%">{img(h, "height:9mm;transform:rotate(14deg)")}</div>'),
        ("No cambiar los colores.", f'<div class="centro" style="height:100%">{img(h, "height:12mm;filter:hue-rotate(150deg) saturate(1.4)")}</div>'),
        ("No aplicar efectos de desplazamiento de color (glitch) ni imitar otras marcas.",
         f'<div class="centro" style="height:100%;background:#000;border-radius:3mm">{img("tikquet-logo-mono-negativo.svg", "height:9mm;filter:drop-shadow(-1mm 0 #00E5FF) drop-shadow(1mm 0 #FF2D78)")}</div>'),
        ("No agregar sombras, brillos ni relieves.", f'<div class="centro" style="height:100%">{img(h, "height:12mm;filter:drop-shadow(1.5mm 1.5mm 1.2mm rgba(0,0,0,.55))")}</div>'),
        ("No usar sobre fondos sin contraste.", f'<div class="centro" style="height:100%;background:#FF7A45;border-radius:3mm">{img(h, "height:12mm")}</div>'),
        ("No reemplazar el logotipo por texto en otra fuente.",
         f'<div class="centro" style="height:100%;flex-direction:row;gap:2mm">{img("tikquet-isotipo.svg", "height:11mm")}<span style="font:italic 700 20pt Georgia,serif">Tik-Quet</span></div>'),
        ("No cambiar el orden ni la proporción de los elementos.",
         f'<div class="centro" style="height:100%;flex-direction:row;gap:2mm">{img("tikquet-logo-mono-positivo.svg", "height:9mm;clip-path:inset(0 0 0 31%);margin-left:-17mm")}{img("tikquet-isotipo.svg", "height:6mm")}</div>'),
    ]
    tiles = "".join(
        f'<div><div class="caja claro borde" style="height:34mm;padding:3mm;position:relative">{d}'
        f'<span style="position:absolute;right:2.5mm;top:2.5mm;width:6mm;height:6mm;border-radius:99mm;background:#D12C2C;color:#fff;font:700 9pt/6mm \'DM Sans\';text-align:center">✕</span></div>'
        f'<p class="etq" style="color:#1A1423">{t}</p></div>'
        for t, d in casos
    )
    return pagina(9, "04 · Usos incorrectos", "Así no", f'<div class="grid g4" style="gap:6mm 6mm">{tiles}</div>')


def p_paleta():
    grandes = "".join(
        f'<div class="muestra"><div class="tono" style="background:{h};color:{TINTA if n != "Violeta Butaca" and n != "Naranja Profundo" else "#fff"}">{rol}</div>'
        f'<div class="datos"><b>{n}</b><div class="mono">HEX {h}<br>RGB {", ".join(map(str, rgb(h)))}<br>CMYK {" ".join(map(str, cmyk(h)))}</div>'
        f'<div class="tenue" style="margin-top:1.5mm">{u}</div></div></div>'
        for n, h, rol, u in MARCA
    )
    chicos = "".join(
        f'<div class="neutro"><div class="tono" style="background:{h}"></div><div class="datos"><b>{n}</b>'
        f'<span class="mono">{h}<br>RGB {", ".join(map(str, rgb(h)))}<br>CMYK {" ".join(map(str, cmyk(h)))}</span>'
        f'<div class="tenue" style="margin-top:1mm">{u}</div></div></div>'
        for n, h, u in NEUTROS
    )
    cuerpo = f"""
<div class="grid g4" style="gap:5mm">{grandes}</div>
<div class="over tenue" style="margin:6mm 0 3mm">Neutros</div>
<div class="grid" style="grid-template-columns:repeat(7,1fr);gap:3mm">{chicos}</div>
<p class="etq" style="margin-top:5mm">Los valores CMYK son una conversión directa desde RGB y sirven como punto de partida: antes de imprimir, validalos con una prueba de color de la imprenta.</p>"""
    return pagina(10, "05 · Color", "Paleta", cuerpo)


def p_uso_color():
    estados = "".join(
        f'<div class="neutro"><div style="display:flex;height:16mm"><div style="flex:1;background:{c}"></div><div style="flex:1;background:{o}"></div></div>'
        f'<div class="datos"><b>{n}</b><div style="display:grid;grid-template-columns:1fr 1fr;gap:2mm"><span class="mono"><b style="font-size:7pt;display:block">Claro</b>{c}<br>RGB {", ".join(map(str, rgb(c)))}<br>CMYK {" ".join(map(str, cmyk(c)))}</span>'
        f'<span class="mono"><b style="font-size:7pt;display:block">Oscuro</b>{o}<br>RGB {", ".join(map(str, rgb(o)))}<br>CMYK {" ".join(map(str, cmyk(o)))}</span></div>'
        f'<div class="tenue" style="margin-top:1mm">{u}</div></div></div>'
        for n, c, o, u in ESTADOS
    )
    proporcion = [("Crema Papel / Tinta Noche", 60, CREMA, TINTA), ("Blanco / Grafito", 20, "#FFFFFF", TINTA),
                  ("Naranja Pulso", 12, NARANJA, TINTA), ("Lima Neón", 5, LIMA, TINTA), ("Violeta", 3, "#6D3BEB", "#fff")]
    barra = "".join(f'<div style="flex:{p};background:{f};color:{t};padding:2mm;font-size:7pt;font-weight:700;border-right:1pt solid #EADFD3">{p}%</div>' for _, p, f, t in proporcion)
    leyenda = " · ".join(f"{n} {p}%" for n, p, *_ in proporcion)
    alertas = "".join(
        f'<div style="border-radius:3mm;padding:3mm 4mm;margin-bottom:2.5mm;font-size:8.5pt;background:{bg};color:{tx};border-left:1.6mm solid {bd}"><b>{t}</b></div>'
        for t, bg, tx, bd in [
            ("¡Listo! Tu compra está confirmada.", "#E3F5E9", "#15803D", "#15803D"),
            ("No pudimos procesar el pago.", "#FBE4E4", "#B42323", "#D12C2C"),
        ]
    )
    alertas_osc = "".join(
        f'<div style="border-radius:3mm;padding:3mm 4mm;margin-bottom:2.5mm;font-size:8.5pt;background:#2A2233;color:{tx};border-left:1.6mm solid {tx}"><b>{t}</b></div>'
        for t, tx in [("Quedan 20 entradas.", "#FFC23D"), ("Entrada validada ✓", "#4ADE80")]
    )
    cuerpo = f"""
<div class="over tenue" style="margin-bottom:3mm">Colores de estado · versión para fondo claro y para fondo oscuro</div>
<div class="grid g4" style="gap:4mm">{estados}</div>
<div class="grid" style="grid-template-columns:1.4fr 1fr 1fr;gap:8mm;margin-top:7mm">
  <div>
    <h3>Proporción</h3>
    <p class="tenue">La marca se apoya en fondos neutros; el naranja marca la acción y la lima es un chispazo, no un fondo.</p>
    <div style="display:flex;height:14mm;border-radius:3mm;overflow:hidden;border:1pt solid #EADFD3">{barra}</div>
    <p class="etq">{leyenda}</p>
  </div>
  <div><h3>En claro</h3>{alertas}<p class="etq">El color nunca es la única señal: siempre va con texto o ícono.</p></div>
  <div class="caja fondo-tinta" style="padding:5mm"><h3>En oscuro</h3>{alertas_osc}</div>
</div>"""
    return pagina(11, "05 · Color", "Uso del color y estados", cuerpo)


def p_contraste():
    pares = [
        ("Tinta Noche", TINTA, "Crema Papel", CREMA, "Texto principal en claro"),
        ("Humo", "#6B6275", "Crema Papel", CREMA, "Texto secundario en claro"),
        ("Naranja Profundo", "#C2410C", "Blanco", "#FFFFFF", "Enlaces y acentos en claro"),
        ("Violeta Butaca", "#6D3BEB", "Blanco", "#FFFFFF", "Enlaces sobre tarjetas blancas"),
        ("Tinta Noche", TINTA, "Naranja Pulso", NARANJA, "Texto del botón primario"),
        ("Tinta Noche", TINTA, "Lima Neón", LIMA, "Insignias y etiquetas"),
        ("Crema Papel", CREMA, "Tinta Noche", TINTA, "Texto principal en oscuro"),
        ("Bruma", "#B8AFC2", "Grafito", "#2A2233", "Texto secundario en oscuro"),
        ("Naranja Pulso", NARANJA, "Tinta Noche", TINTA, "Acentos y enlaces en oscuro"),
        ("Blanco", "#FFFFFF", "Naranja Pulso", NARANJA, "Evitar en textos chicos"),
        ("Naranja Pulso", NARANJA, "Crema Papel", CREMA, "Solo formas, nunca texto"),
        ("Violeta Butaca", "#6D3BEB", "Tinta Noche", TINTA, "No usar"),
    ]
    filas = ""
    for a, ha, b, hb, uso in pares:
        r = contraste(ha, hb)
        etq, cls = nivel(r)
        filas += (f'<tr><td style="width:36mm;padding:1.1mm 2mm"><span class="par" style="background:{hb};color:{ha};border:1pt solid #EADFD3;height:6.4mm">Aa Tik</span></td>'
                  f'<td><b>{a}</b> sobre {b}</td><td class="mono">{r:.1f}:1</td>'
                  f'<td><span class="nivel {cls}">{etq}</span></td><td class="tenue">{uso}</td></tr>')
    enc = "<tr><th>Muestra</th><th>Combinación</th><th>Contraste</th><th>WCAG 2.2</th><th>Uso</th></tr>"
    cuerpo = f"""
<p class="tenue" style="max-width:220mm;margin-top:-3mm">Ratios calculados con la fórmula de WCAG 2.2. Texto normal: mínimo <b style="color:#1A1423">4,5:1</b> (AA). Títulos de 24 px o más y elementos gráficos: mínimo <b style="color:#1A1423">3:1</b>. Por eso el texto sobre Naranja Pulso va en Tinta Noche y no en blanco.</p>
<table style="margin-top:3mm">{enc}{filas}</table>"""
    return pagina(12, "05 · Color", "Contraste accesible", cuerpo)


def p_tipos():
    fams = [
        ("Bricolage Grotesque", "'Bricolage Grotesque'", 800, "Títulos y display", "Grotesca con carácter y ritmo irregular: aporta la energía de afiche de recital. Pesos 600 a 800.", "SemiBold 600 · Bold 700 · ExtraBold 800"),
        ("DM Sans", "'DM Sans'", 500, "Cuerpo, interfaz y botones", "Geométrica, clara y muy legible en pantallas chicas. Pesos 400, 500 y 700.", "Regular 400 · Medium 500 · Bold 700"),
        ("DM Mono", "'DM Mono'", 500, "Datos de la entrada", "Para códigos, fila, asiento, horarios y montos en la entrada: alinea números y evita confusiones.", "Regular 400 · Medium 500"),
    ]
    bloques = "".join(
        f'<div class="espec"><div class="over" style="color:#C2410C">{u}</div><div class="aa" style="font-family:{f};font-weight:{w}">Aa</div>'
        f'<h3 style="font-family:{f}">{n}</h3><p class="tenue" style="font-size:8.6pt">{d}</p>'
        f'<div style="font-family:{f};font-size:10.5pt;margin:3mm 0 2mm;line-height:1.35">ABCDEFGHIJKLMNÑOPQRSTUVWXYZ<br>abcdefghijklmnñopqrstuvwxyz<br>0123456789 $ % & ¿? ¡! @ →</div>'
        f'<div class="etq">{p}</div><div class="etq mono">fonts.google.com · licencia OFL</div></div>'
        for n, f, w, u, d, p in fams
    )
    return pagina(13, "06 · Tipografía", "Familias", f'<div class="grid g3" style="gap:6mm">{bloques}</div>'
                  '<div class="caja fondo-tinta" style="margin-top:6mm;display:flex;gap:10mm;align-items:center;padding:6mm 8mm">'
                  '<div style="flex:1"><div class="over" style="color:#C6F432">Combinación · etiqueta DM Sans</div>'
                  '<div style="font:800 24pt/1.05 Bricolage Grotesque;letter-spacing:-.02em;margin:2mm 0">Ola Sur Fest: tres días, cuarenta bandas</div>'
                  '<div style="color:#B8AFC2">Cuerpo en DM Sans: el line-up completo y los horarios, con lugar para leer tranquilo.</div></div>'
                  '<div class="campo" style="text-align:right"><small>Datos · DM Mono</small><span>VIE 05 → DOM 07 FEB</span></div></div>'
                  '<p class="etq" style="margin-top:4mm">Respaldo cuando no carguen las fuentes: <span class="mono">system-ui, -apple-system, "Segoe UI", Roboto, sans-serif</span> (y <span class="mono">ui-monospace, monospace</span> para DM Mono).</p>')


def p_jerarquia():
    niveles = [
        ("Display", "Bricolage Grotesque", "800", "48 / 52 px", "−2 %", "'Bricolage Grotesque'", 800, "28pt", "Tu entrada, en un tik."),
        ("Título 1", "Bricolage Grotesque", "700", "36 / 40 px", "−2 %", "'Bricolage Grotesque'", 700, "21pt", "Recitales este finde"),
        ("Título 2", "Bricolage Grotesque", "700", "28 / 32 px", "−1 %", "'Bricolage Grotesque'", 700, "16.5pt", "Elegí tu sector"),
        ("Título 3", "Bricolage Grotesque", "700", "20 / 26 px", "−1 %", "'Bricolage Grotesque'", 700, "12pt", "Datos de la compra"),
        ("Cuerpo", "DM Sans", "400", "16 / 24 px", "0", "'DM Sans'", 400, "9.5pt", "Las puertas abren a las 19 h. Llevá tu entrada en el celu."),
        ("Cuerpo chico", "DM Sans", "400", "14 / 20 px", "0", "'DM Sans'", 400, "8.3pt", "Te enviamos el comprobante por mail."),
        ("Botón", "DM Sans", "700", "16 / 20 px", "+1 %", "'DM Sans'", 700, "9.5pt", "Comprar entradas"),
        ("Etiqueta", "DM Sans", "700 · MAYÚS.", "12 / 16 px", "+12 %", "'DM Sans'", 700, "7pt", "ÚLTIMAS ENTRADAS"),
        ("Dato", "DM Mono", "500", "14 / 20 px", "0", "'DM Mono'", 500, "8.3pt", "FILA 12 · ASIENTO 08"),
    ]
    filas = "".join(
        f'<tr><td style="width:24mm"><b>{n}</b></td><td class="tenue" style="width:40mm">{fam}</td><td class="mono" style="width:20mm">{p}</td>'
        f'<td class="mono" style="width:22mm">{t}</td><td class="mono" style="width:14mm">{ls}</td>'
        f'<td class="muestra-t" style="font-family:{ff};font-weight:{fw};font-size:{fs};letter-spacing:{"-.02em" if fw >= 700 and "Bricolage" in ff else (".12em" if n == "Etiqueta" else "0")};line-height:1.1">{ej}</td></tr>'
        for n, fam, p, t, ls, ff, fw, fs, ej in niveles
    )
    cuerpo = f"""
<table class="jer"><tr><th>Nivel</th><th>Familia</th><th>Peso</th><th>Tamaño / interlínea</th><th>Tracking</th><th>Ejemplo</th></tr>{filas}</table>
<p class="etq" style="margin-top:4mm">Tamaños para pantalla (1 rem = 16 px). En móvil, Display baja a 36 px y Título 1 a 28 px. Las muestras están reducidas para impresión, manteniendo la proporción entre niveles. Usá sentence case: solo la primera letra en mayúscula.</p>"""
    return pagina(14, "06 · Tipografía", "Jerarquía", cuerpo)


def p_entrada():
    campos = [("Sector", "Campo"), ("Fila", "—"), ("Puerta", "4"), ("Precio", "$ 32.000")]
    datos = "".join(f'<div class="campo"><small>{a}</small><span>{b}</span></div>' for a, b in campos)
    cuerpo = f"""
<div class="centro" style="margin-top:2mm">
  <div class="entrada">
    <div class="cuerpo">
      <div class="franja" style="{AFICHES['recital']}"></div>
      <div class="datos-e">
        <div style="display:flex;justify-content:space-between;align-items:flex-start">
          {img('tikquet-logo-horizontal-fondo-oscuro.svg', 'height:8mm')}
          <span class="chip">Recital</span>
        </div>
        <div>
          <div class="over" style="color:#FF5A1F;margin-bottom:1.5mm">Entrada general</div>
          <div style="font:800 28pt/1 'Bricolage Grotesque';letter-spacing:-.02em">Marea Alta en vivo</div>
          <div style="margin-top:2mm;font-size:9.5pt;color:#E6DDEF">Sábado 14 de marzo de 2027 · 21:00 h · Anfiteatro del Lago, La Plata</div>
        </div>
        <div style="display:flex;gap:9mm">{datos}</div>
      </div>
    </div>
    <div class="corte"><div class="muesca" style="top:-4.5mm"></div><div class="muesca" style="bottom:-4.5mm"></div></div>
    <div class="talon">
      <div class="over tenue" style="font-size:6.5pt">Escaneá en la puerta</div>
      <div style="width:36mm;height:36mm">{qr()}</div>
      <div class="mono" style="font-size:9pt;font-weight:500;text-align:center">TQ-7F3K-29QX<br><span class="tenue" style="font-size:7pt">Orden 004218 · 1 de 2</span></div>
    </div>
  </div>
</div>
<div class="grid g4" style="gap:6mm;margin-top:9mm">
  <div class="anota"><b>1</b><span><b style="font-family:'DM Sans';color:#1A1423">Forma de entrada:</b> las muescas y el corte punteado repiten el isotipo.</span></div>
  <div class="anota"><b>2</b><span><b style="font-family:'DM Sans';color:#1A1423">Franja de afiche:</b> imagen del evento o, si no hay, un patrón de la paleta.</span></div>
  <div class="anota"><b>3</b><span><b style="font-family:'DM Sans';color:#1A1423">Datos en DM Mono:</b> sector, fila, puerta y precio con etiqueta en mayúsculas.</span></div>
  <div class="anota"><b>4</b><span><b style="font-family:'DM Sans';color:#1A1423">Talón claro:</b> QR negro sobre blanco con zona de silencio, para que los lectores lo tomen rápido.</span></div>
</div>
<p class="etq">Evento, lugar y código ficticios. El QR es decorativo.</p>"""
    return pagina(15, "07 · Aplicaciones", "Entrada", cuerpo)


def tarjeta(oscura=False):
    return f"""
<div class="tarjeta {'osc' if oscura else ''}">
  <div class="afiche" style="{AFICHES['festival']}"><span class="chip">Festival</span><div class="fecha">07<small>FEB</small></div></div>
  <div class="info">
    <h4>Ola Sur Fest 2027</h4>
    <div class="lugar">{icono('pin', 11)} Predio Costa Este · La Plata</div>
    <div class="pie-t"><div class="precio">Desde<b>$ 25.000</b></div><span class="btn prim">Comprar</span></div>
  </div>
</div>"""


def p_app():
    botones = '<span class="btn prim">Comprar entradas</span><span class="btn sec">Ver detalles</span><span class="btn ter">Más info</span><span class="btn des">Agotado</span><span class="btn pel">Cancelar compra</span><span class="btn prim foco">Con foco</span>'
    cuerpo = f"""
<h3>Botones</h3>
<div class="grid g2" style="gap:5mm">
  <div class="caja claro borde" style="display:flex;flex-wrap:wrap;gap:3.5mm;padding:5mm">{botones}</div>
  <div class="caja fondo-tinta" style="display:flex;flex-wrap:wrap;gap:3.5mm;padding:5mm">{botones}</div>
</div>
<div class="grid" style="grid-template-columns:1fr 1.7fr;gap:10mm;margin-top:6mm">
  <div>
    <h3>Reglas</h3>
    <ul class="lista tenue" style="font-size:8.4pt">
      <li><b style="color:#1A1423">Forma de píldora</b>, alto 48 px (40 px en tarjetas), padding horizontal 24 px, DM Sans Bold 16 px.</li>
      <li><b style="color:#1A1423">Un solo botón primario por pantalla.</b> Texto Tinta sobre Naranja Pulso (5,8:1).</li>
      <li><b style="color:#1A1423">Foco visible:</b> contorno de 3 px en Violeta Butaca en claro y Lima Neón en oscuro.</li>
    </ul>
  </div>
  <div>
    <h3>Tarjeta de evento</h3>
    <div style="display:flex;gap:5mm">
      <div class="caja" style="background:#FFF6EC;border:1pt solid #EADFD3;padding:4mm">{tarjeta()}</div>
      <div class="caja fondo-tinta" style="padding:4mm">{tarjeta(True)}</div>
    </div>
    <p class="etq" style="margin-top:3mm">Afiche 16:9 con categoría en Lima Neón, fecha en bloque, título en Bricolage, lugar con ícono, precio "desde" y la acción principal. Radio de 18 px.</p>
  </div>
</div>"""
    return pagina(16, "07 · Aplicaciones", "Interfaz: botones y tarjetas", cuerpo)


def slide(top, afiche, chip, titulo, meta, precio, progreso=True, riel=True):
    riel_html = ""
    if riel:
        riel_html = ('<div class="riel">'
                     f'<div><div class="boton-r">{icono("guardar", 14)}</div>Guardar</div>'
                     f'<div><div class="boton-r">{icono("calendario", 14)}</div>Agendar</div>'
                     f'<div><div class="boton-r">{icono("compartir", 14)}</div>Compartir</div>'
                     f'<div><div class="boton-r">{icono("volumen", 14)}</div>Sonido</div></div>')
    return f"""
<div class="slide" style="top:{top}">
  <div class="media" style="{AFICHES[afiche]}"></div><div class="velo"></div>
  {riel_html}
  <div class="textos">
    <span class="chip">{chip}</span>
    <h4>{titulo}</h4>
    <div class="meta">{meta}</div>
    <div class="compra"><span class="btn prim">Comprar</span><span>Desde<b>{precio}</b></span></div>
  </div>
  {'<div class="progreso"><i></i></div>' if progreso else ''}
</div>"""


def navb():
    items = [("inicio", "Descubrí", True), ("buscar", "Buscar", False), ("entradas", "Mis entradas", False), ("perfil", "Perfil", False)]
    return '<div class="navb">' + "".join(
        f'<div class="{"act" if a else ""}">{icono(i, 13)}{t}</div>' for i, t, a in items) + "</div>"


def celular(contenido, solapas=True):
    s = ('<div class="solapas"><span>Cerca tuyo</span><span class="act">Para vos</span><span>Siguiendo</span></div>' if solapas else "")
    return (f'<div class="cel"><div class="pantalla"><div class="isla"></div>'
            f'<div class="estado"><span>21:04</span><span>5G ▮</span></div>{s}{contenido}{navb()}</div></div>')


def p_feed():
    tel1 = celular(slide("0", "recital", "Recital · Sáb 14/3", "Marea Alta en vivo", "Anfiteatro del Lago · La Plata<br>21:00 h · 1,2 k personas lo guardaron", "$ 32.000"))
    tel2 = celular(
        '<div class="slide" style="top:-55%"><div class="media" style="' + AFICHES['recital'] + '"></div></div>'
        + '<div class="slide" style="top:45%"><div class="media" style="' + AFICHES['deporte'] + '"></div></div>'
        + '<div style="position:absolute;left:0;right:0;top:45%;border-top:1.2pt solid #C6F432;z-index:2"></div>'
        + '<div style="position:absolute;left:50%;top:45%;transform:translate(-50%,-50%);z-index:3;white-space:nowrap" class="chip">↑ Sigue: Final Liga Sur · Dom 15/3</div>'
        + '<div style="position:absolute;left:0;right:0;top:20%;text-align:center;font:700 7pt DM Sans;z-index:3">Marea Alta en vivo</div>',
        solapas=False)
    hoja = """
<div class="hoja">
  <div class="asa"></div>
  <div style="font:700 11pt 'Bricolage Grotesque';margin-bottom:.6mm">Elegí tu entrada</div>
  <div style="font-size:6.6pt;color:#6B6275;margin-bottom:2.6mm">Marea Alta · Sáb 14/3 · 21:00 h</div>
  <div class="opcion sel"><span><b>Campo</b><br><span style="color:#6B6275">De pie</span></span><b class="mono">$ 32.000</b></div>
  <div class="opcion"><span><b>Platea</b><br><span style="color:#A35A00;font-weight:700">Quedan 20</span></span><b class="mono">$ 45.000</b></div>
  <div class="opcion" style="opacity:.55"><span><b>VIP</b><br><span>Agotado</span></span><b class="mono">—</b></div>
  <span class="btn prim" style="width:100%;height:9mm;font-size:8.5pt;margin-top:1mm">Continuar · $ 32.000</span>
</div>"""
    tel3 = celular(slide("0", "recital", "Recital · Sáb 14/3", "Marea Alta en vivo", "Anfiteatro del Lago · La Plata", "$ 32.000", riel=False) +
                   '<div style="position:absolute;inset:0;background:rgba(14,10,19,.55);z-index:5"></div>' + hoja)
    reglas = [
        ("Un evento por pantalla.", "Vertical 9:16 a pantalla completa. Deslizás hacia arriba y el scroll se ancla en el siguiente."),
        ("Video o imagen de presentación.", "Video de 6 a 15 s en loop, sin sonido hasta que se active. Sin video, va el afiche fijo con un zoom lento."),
        ("La información siempre se lee.", "Degradé de Tinta Noche detrás del texto; categoría en Lima Neón y precio «desde»."),
        ("Comprar está a un toque.", "Abre una hoja inferior para elegir sector sin salir del feed."),
        ("Acciones propias.", "Guardar, Agendar, Compartir y Sonido, con íconos de línea propios."),
        ("Accesible.", "Con «reducir movimiento» no hay autoplay; videos subtitulados; navegación con teclado (↑ ↓)."),
    ]
    lista = "".join(f'<div style="margin-bottom:2.6mm"><b>{t}</b> <span class="tenue">{d}</span></div>' for t, d in reglas)
    cuerpo = f"""
<div style="display:flex;gap:7mm;align-items:flex-start">
  <div style="display:flex;gap:5mm;align-items:center">
    {tel1}
    <div class="flecha">↑<span>deslizá</span></div>
    {tel2}
    {tel3}
  </div>
  <div style="font-size:7.9pt;line-height:1.38">
    <p style="font:700 12pt/1.2 'Bricolage Grotesque';margin-bottom:3mm">Descubrí eventos como mirás videos: deslizando.</p>
    {lista}
  </div>
</div>"""
    return pagina(17, "07 · Aplicaciones", "Feed de eventos «Descubrí»", cuerpo, clase="feed")


def p_iconos():
    tamanos = [(48, "48 mm"), (24, "24 mm"), (12, "12 mm")]
    iconos = "".join(f'<div class="centro">{img("tikquet-icono-app.svg", f"width:{t}mm")}<div class="etq">{e}</div></div>' for t, e in tamanos)
    pestana = f"""
<div style="background:#E8E1EC;border-radius:3mm 3mm 0 0;padding:2.2mm 3mm 0">
  <div style="display:flex;gap:1.5mm">
    <div style="background:#fff;border-radius:2.5mm 2.5mm 0 0;padding:2mm 3mm;display:flex;gap:2mm;align-items:center;font-size:8pt;flex:1;white-space:nowrap">{img('tikquet-favicon.svg', 'width:4.2mm')} Tik-quet · Tus entradas <span class="tenue" style="margin-left:auto">✕</span></div>
    <div style="padding:2mm 3mm;font-size:8pt;color:#6B6275;white-space:nowrap">Otra</div>
  </div>
  <div style="background:#fff;padding:2mm 3mm;font-size:7.5pt;color:#6B6275" class="mono">tik-quet.app/eventos</div>
</div>"""
    favs = "".join(f'<div class="centro">{img("tikquet-favicon.svg", f"width:{px}px;image-rendering:auto")}<div class="etq mono">{px} px</div></div>' for px in (16, 32, 48))
    inicio = "".join(
        f'<div class="centro" style="gap:1mm"><div style="width:13mm;height:13mm;border-radius:3.2mm;background:{c}"></div><div style="font-size:6pt;color:#fff">{n}</div></div>'
        for c, n in [("#4B8BF5", "Mapas"), ("#2DBE6C", "Mensajes"), ("#F5B83D", "Notas")]
    )
    cuerpo = f"""
<div class="grid" style="grid-template-columns:minmax(0,1.1fr) minmax(0,1fr) minmax(0,.8fr);gap:9mm">
  <div>
    <h3>Ícono de app</h3>
    <div class="caja claro borde" style="display:flex;justify-content:space-around;align-items:flex-end;padding:8mm 5mm;height:80mm">{iconos}</div>
    <p class="etq">Archivo <span class="mono">tikquet-icono-app.svg</span> (512 × 512). Fondo Tinta Noche, isotipo Naranja Pulso al 66 % del ancho. Las tiendas aplican su propia máscara: no agregues bordes ni sombras.</p>
  </div>
  <div>
    <h3>Favicon</h3>
    <div class="caja claro borde" style="padding:6mm 5mm">
      {pestana}
      <div style="display:flex;justify-content:space-around;align-items:flex-end;margin-top:8mm">{favs}</div>
    </div>
    <p class="etq">Archivo <span class="mono">tikquet-favicon.svg</span>: el isotipo ocupa casi todo el cuadro para leerse a 16 px.</p>
  </div>
  <div>
    <h3>Pantalla de inicio</h3>
    <div style="border-radius:7mm;padding:8mm 6mm;height:80mm;background:linear-gradient(160deg,#6D3BEB,#2A2233 70%)">
      <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:6mm">
        <div class="centro" style="gap:1mm">{img('tikquet-icono-app.svg', 'width:13mm')}<div style="font-size:6pt;color:#fff">Tik-quet</div></div>
        {inicio}
      </div>
    </div>
  </div>
</div>"""
    return pagina(18, "07 · Aplicaciones", "Favicon e ícono de app", cuerpo)


def p_archivos():
    archivos = [
        ("tikquet-logo-principal.svg", "Principal, fondo claro"),
        ("tikquet-logo-principal-fondo-oscuro.svg", "Principal, fondo oscuro"),
        ("tikquet-logo-horizontal.svg", "Horizontal, fondo claro"),
        ("tikquet-logo-horizontal-fondo-oscuro.svg", "Horizontal, fondo oscuro"),
        ("tikquet-logo-mono-positivo.svg", "Horizontal, una tinta (Tinta Noche)"),
        ("tikquet-logo-mono-negativo.svg", "Horizontal, una tinta (blanco)"),
        ("tikquet-logo-principal-mono-positivo.svg", "Principal, una tinta (Tinta Noche)"),
        ("tikquet-logo-principal-mono-negativo.svg", "Principal, una tinta (blanco)"),
        ("tikquet-isotipo.svg", "Isotipo a color"),
        ("tikquet-isotipo-mono-positivo.svg", "Isotipo, Tinta Noche"),
        ("tikquet-isotipo-mono-negativo.svg", "Isotipo, blanco"),
        ("tikquet-icono-app.svg", "Ícono de app 512 × 512"),
        ("tikquet-favicon.svg", "Favicon 32 × 32"),
    ]
    filas = "".join(f'<tr><td class="mono" style="color:#FFF6EC;border-color:#2A2233">{a}</td><td class="tenue" style="border-color:#2A2233">{d}</td></tr>' for a, d in archivos)
    cuerpo = f"""
<div class="grid" style="grid-template-columns:1.5fr 1fr;gap:14mm">
  <div>
    <p class="tenue">Carpeta <span class="mono" style="color:#FFF6EC">docs/marca/logo/</span></p>
    <table>{filas}</table>
  </div>
  <div style="display:flex;flex-direction:column;justify-content:space-between;height:150mm">
    <div>
      <h3>Fuentes del manual</h3>
      <p class="tenue">Los SVG y este PDF se generan con los scripts de <span class="mono" style="color:#FFF6EC">docs/marca/fuente/</span>. Si cambia un color o una medida, editá el script y volvé a generar todo para que el manual y los archivos sigan iguales.</p>
      <h3 style="margin-top:6mm">Tipografías</h3>
      <p class="tenue">Bricolage Grotesque, DM Sans y DM Mono, de Google Fonts, con licencia SIL Open Font License.</p>
    </div>
    <div>{img('tikquet-logo-horizontal-fondo-oscuro.svg', 'height:15mm')}<p class="tenue" style="margin-top:3mm">Tu entrada, en un tik.</p></div>
  </div>
</div>"""
    return pagina(19, "08 · Archivos", "Archivos del logo", cuerpo, oscura=True)


def armar_html():
    paginas = [p_portada(), p_indice(), p_concepto(), p_voz(), p_logo(), p_versiones(), p_mono(), p_seguridad(),
               p_incorrectos(), p_paleta(), p_uso_color(), p_contraste(), p_tipos(), p_jerarquia(), p_entrada(),
               p_app(), p_feed(), p_iconos(), p_archivos()]
    fuentes = ("https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600..800"
               "&family=DM+Sans:ital,opsz,wght@0,9..40,400..700;1,9..40,400&family=DM+Mono:wght@400;500&display=block")
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Tik-quet · Manual de marca</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{fuentes}" rel="stylesheet">
<style>{CSS}</style></head><body>{''.join(paginas)}</body></html>"""


def main():
    HTML.write_text(armar_html(), encoding="utf-8")
    print("escrito", HTML)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pag = nav.new_page()
        pag.goto(HTML.as_uri(), wait_until="networkidle")
        pag.evaluate("document.fonts.ready")
        faltan = pag.evaluate("['Bricolage Grotesque','DM Sans','DM Mono'].filter(f => !document.fonts.check('16px \"' + f + '\"'))")
        if faltan:
            raise SystemExit(f"No cargaron las fuentes: {faltan}")
        pag.pdf(path=str(PDF), prefer_css_page_size=True, print_background=True)
        if len(sys.argv) > 1:  # vista previa: captura de cada pagina
            destino = Path(sys.argv[1])
            destino.mkdir(parents=True, exist_ok=True)
            pag.emulate_media(media="print")
            pag.set_viewport_size({"width": 1123, "height": 794})
            for i, sec in enumerate(pag.query_selector_all("section.pag"), 1):
                sec.screenshot(path=str(destino / f"pag-{i:02d}.png"))
        nav.close()
    print("escrito", PDF)


if __name__ == "__main__":
    main()
