"""Genera el PDF de mockups de Tik-quet y las miniaturas del indice.

Uso, desde la raiz del repo:
    python docs/mockups/fuente/generar_mockups.py
    python docs/mockups/fuente/generar_mockups.py --capturas DIR   (solo capturas, para revisar)

Necesita Python 3.10+, Playwright con Chromium y conexion para las Google Fonts.

Pasos:
1. Verifica que existan todos los enlaces y recursos locales de las paginas.
2. Abre cada pantalla a 1280x800 (escritorio) y 390x844 (celular), espera las
   fuentes y la captura en tramos que entran en una pagina A4 apaisada.
3. Arma una presentacion (portada, indice y paginas por pantalla) y la imprime
   a docs/mockups/mockups-tik-quet.pdf. Tambien guarda las miniaturas de
   docs/mockups/img/miniaturas/ que usa index.html.
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page, sync_playwright

AQUI = Path(__file__).resolve().parent
MOCKUPS = AQUI.parent
PANTALLAS = MOCKUPS / "pantallas"
PDF = MOCKUPS / "mockups-tik-quet.pdf"
MINIATURAS = MOCKUPS / "img" / "miniaturas"

ESCRITORIO = {"width": 1280, "height": 800}
CELULAR = {"width": 390, "height": 844}
# Tramos de captura: proporciones del area de imagen de cada pagina del PDF.
TRAMO_ESCRITORIO = 1040   # px de alto por tramo a 1280 de ancho (≈ 186 × 151 mm en la hoja)
TRAMO_CELULAR = 980       # px de alto por tramo a 390 de ancho (≈ 60 × 151 mm en la hoja)
FUENTES = ["Bricolage Grotesque", "DM Sans", "DM Mono"]


@dataclass(frozen=True)
class Pantalla:
    archivo: str
    rol: str
    titulo: str
    ruta: str
    componente: str
    nota: str


ROLES = {
    "publico": "Público",
    "cliente": "Cliente",
    "owner": "Event owner",
    "admin": "Administrador",
}

LISTA = [
    Pantalla("publico-cartelera.html", "publico", "Cartelera y Para vos", "/", "pages/Cartelera.jsx · components/ParaVos.jsx",
             "En escritorio, portada con buscador en lenguaje natural, sección «Para vos» con motivos para cliente "
             "con sesión y grilla con filtros por categoría y fechas. En celular, feed vertical «Descubrí» en oscuro."),
    Pantalla("publico-buscar.html", "publico", "Buscar eventos", "/buscar", "pages/Buscar.jsx · components/Buscador.jsx",
             "Búsqueda en lenguaje natural con pastillas removibles de filtros interpretados, resultados con chips "
             "de estado de venta (Últimas entradas y Agotado) y variante sin resultados."),
    Pantalla("publico-evento.html", "publico", "Detalle del evento y relacionados", "/eventos/:id",
             "pages/Evento.jsx · components/Relacionados.jsx",
             "Géneros, localidad y provincia, mapa de zona numerada, cantidad para zona general, sección «Relacionados» "
             "y variantes visitante sin sesión y evento cancelado."),
    Pantalla("publico-login.html", "publico", "Ingresar", "/login", "pages/Login.jsx",
             "Estados: credenciales incorrectas (también cuenta bloqueada, sin revelarlo), email sin verificar con "
             "reenvío, y aviso de sesión cerrada."),
    Pantalla("publico-registro.html", "publico", "Registro y verificación", "/registro · /verificar",
             "pages/Registro.jsx · Verificar.jsx",
             "Datos personales, dirección y contraseña con errores junto al campo. Después: aviso de revisar el "
             "email y las dos salidas del link de verificación."),
    Pantalla("publico-olvide.html", "publico", "Olvidé mi contraseña", "/olvide", "pages/Olvide.jsx",
             "Pedido del link y confirmación con el mismo mensaje exista o no la cuenta."),
    Pantalla("publico-restablecer.html", "publico", "Restablecer contraseña", "/restablecer", "pages/Restablecer.jsx",
             "Contraseña nueva, vuelta al ingreso con aviso y link vencido o ya usado."),
    Pantalla("cliente-reserva.html", "cliente", "Reserva y pago", "/reservas/:id", "pages/Reserva.jsx",
             "Reserva vigente con el tiempo restante y pago. Variantes: reserva vencida y compra confirmada con "
             "las entradas."),
    Pantalla("cliente-compras.html", "cliente", "Mis compras y devoluciones", "/compras", "pages/Compras.jsx",
             "Órdenes con sus entradas en el formato del manual: evento, recinto, sector y zona, y QR rotativo con "
             "cuenta regresiva. QR ampliado, error al cargar el QR o el evento, pedido de devolución con motivo y "
             "sus estados: pendiente, aprobada y rechazada."),
    Pantalla("cliente-perfil.html", "cliente", "Mi perfil y Tu historial", "/perfil",
             "pages/Perfil.jsx · components/TuHistorial.jsx",
             "Datos fijos y auditoría, formulario editable con error de campo, tarjeta «Tu historial» con conteos, "
             "últimos eventos vistos y borrado con confirmación, y variante de perfil incompleto."),
    Pantalla("cliente-contrasenia.html", "cliente", "Cambiar contraseña", "/perfil/contrasenia",
             "pages/CambiarContrasenia.jsx",
             "Contraseña actual incorrecta (error en el campo, la sesión sigue) y cambio exitoso."),
    Pantalla("owner-mis-eventos.html", "owner", "Mis eventos", "/owner", "pages/owner/MisEventos.jsx",
             "Eventos del owner por estado: borrador, publicado, finalizado y cancelado. Los reprogramados muestran "
             "la fecha nueva."),
    Pantalla("owner-evento-form.html", "owner", "Crear y editar evento", "/owner/eventos/nuevo",
             "pages/owner/NuevoEvento.jsx · FormularioEvento.jsx",
             "Datos del evento, categoría y géneros (hasta 5), recinto con alta en el momento (localidad y provincia), "
             "organizador, participantes y aviso al cambiar de categoría."),
    Pantalla("owner-zonas.html", "owner", "Sectores y zonas", "/owner/eventos/:id", "pages/owner/Zonas.jsx",
             "Sectores con zonas numeradas (filas y asientos por fila) y generales (capacidad), con precio."),
    Pantalla("owner-gestion.html", "owner", "Gestión del evento", "/owner/eventos/:id",
             "pages/owner/GestionEvento.jsx",
             "Acciones según el estado: publicar, reprogramar, cancelar y borrar borrador, con confirmación. "
             "Aviso de operación pendiente con ventas."),
    Pantalla("admin-cuentas.html", "admin", "Cuentas", "/admin/usuarios", "pages/admin/AdminUsuarios.jsx",
             "Búsqueda por email, apellido o DNI, filtro por estado y paginación."),
    Pantalla("admin-cuenta.html", "admin", "Detalle de una cuenta", "/admin/usuarios/:id",
             "pages/admin/AdminUsuario.jsx",
             "Datos, estado, intentos fallidos y auditoría. Restablecer contraseña con confirmación."),
    Pantalla("admin-event-owners.html", "admin", "Alta de organizador", "/admin/event-owners",
             "pages/admin/AdminEventOwners.jsx",
             "Alta con email y contraseña inicial, con error de email duplicado."),
    Pantalla("admin-devoluciones.html", "admin", "Devoluciones", "/admin/devoluciones",
             "pages/AdminDevoluciones.jsx",
             "Solicitudes filtradas por estado, con nota y acciones aprobar o rechazar."),
]


class ErrorMockups(Exception):
    pass


# --- 1. Verificacion de enlaces y recursos --------------------------------------

_REFERENCIAS = re.compile(r'(?:href|src)="([^"]+)"|url\(["\']?([^"\')]+)["\']?\)')


def verificar_enlaces(estricto: bool = True) -> None:
    """estricto=False (modo --capturas) solo revisa los recursos (css, logos,
    imagenes) y no exige que ya existan todas las pantallas enlazadas."""
    faltan = []
    archivos = sorted(PANTALLAS.glob("*.html")) + [MOCKUPS / "index.html"] + sorted((MOCKUPS / "css").glob("*.css"))
    for archivo in archivos:
        if not archivo.exists():
            if estricto:
                faltan.append(f"{archivo.relative_to(MOCKUPS)} (no existe)")
            continue
        texto = archivo.read_text(encoding="utf-8")
        for m in _REFERENCIAS.finditer(texto):
            ref = (m.group(1) or m.group(2)).split("#")[0].split("?")[0]
            if not ref or ref.startswith(("http:", "https:", "data:", "mailto:")):
                continue
            if ref.startswith("img/miniaturas/") or ref == PDF.name:  # los genera este mismo script
                continue
            if not estricto and ref.endswith(".html"):
                continue
            if not (archivo.parent / ref).resolve().exists():
                faltan.append(f"{archivo.relative_to(MOCKUPS)} -> {ref}")
    if not estricto:
        if faltan:
            raise ErrorMockups("Recursos que no existen:\n  " + "\n  ".join(faltan))
        return
    # Enlaces que arma js/mockup.js
    js = (MOCKUPS / "js" / "mockup.js").read_text(encoding="utf-8")
    for ref in set(re.findall(r'"([a-z-]+\.html)"', js)):
        if not (PANTALLAS / ref).exists():
            faltan.append(f"js/mockup.js -> {ref}")
    declaradas = {p.archivo for p in LISTA}
    for p in LISTA:
        if not (PANTALLAS / p.archivo).exists():
            faltan.append(f"pantalla declarada sin archivo: {p.archivo}")
    for archivo in sorted(PANTALLAS.glob("*.html")):
        if archivo.name != "_componentes.html" and archivo.name not in declaradas:
            faltan.append(f"pantalla HTML sin registrar en LISTA: {archivo.name}")
    if faltan:
        raise ErrorMockups("Enlaces o recursos que no existen:\n  " + "\n  ".join(faltan))


# --- 2. Capturas -------------------------------------------------------------------

def _esperar_fuentes(page: Page, nombre: str) -> None:
    """Pide cada familia explicitamente (las fuentes web se bajan recien cuando
    se usan) y falla si alguna no se pudo bajar, en vez de capturar con las de
    respaldo."""
    no_cargadas = page.evaluate(
        """async (fs) => {
            const r = await Promise.all(fs.map(f => document.fonts.load(`700 16px "${f}"`).then(l => l.length ? null : f)));
            await document.fonts.ready;
            return r.filter(Boolean);
        }""",
        FUENTES,
    )
    if no_cargadas:
        raise ErrorMockups(f"{nombre}: no cargaron las fuentes {no_cargadas}. ¿Hay conexión a Google Fonts?")


def capturar(page: Page, archivo: Path, salida: Path, tramo: int, calidad: int = 82) -> list[Path]:
    page.goto(archivo.as_uri(), wait_until="networkidle")
    _esperar_fuentes(page, archivo.name)
    page.wait_for_timeout(150)
    ancho, alto_ventana = page.viewport_size["width"], page.viewport_size["height"]
    alto = page.evaluate("Math.ceil(document.documentElement.scrollHeight)")
    # Ventana tan alta como la pagina: las barras fijas (inferior del celular,
    # barra de accion) quedan al final, como al terminar de scrollear.
    page.set_viewport_size({"width": ancho, "height": max(alto, alto_ventana)})
    page.wait_for_timeout(100)
    alto = page.evaluate("Math.ceil(document.documentElement.scrollHeight)")
    # Cortes cada `tramo` px; si el ultimo resto es corto (< 35 %), se suma al
    # tramo anterior para no gastar una hoja en un pedacito.
    cortes = list(range(0, alto, tramo)) + [alto]
    if len(cortes) > 2 and cortes[-1] - cortes[-2] < tramo * 0.35:
        del cortes[-2]
    rutas = []
    for i, (y, fin) in enumerate(zip(cortes, cortes[1:]), start=1):
        ruta = salida.with_name(f"{salida.stem}-{i}.jpg")
        page.screenshot(path=str(ruta), full_page=True, type="jpeg", quality=calidad,
                        clip={"x": 0, "y": y, "width": ancho, "height": fin - y})
        rutas.append(ruta)
    page.set_viewport_size({"width": ancho, "height": alto_ventana})
    return rutas


def capturar_todo(destino: Path, lista: list[Pantalla] = LISTA, miniaturas: bool = True) -> dict[str, dict[str, list[Path]]]:
    from playwright.sync_api import sync_playwright

    capturas: dict[str, dict[str, list[Path]]] = {}
    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        esc = navegador.new_page(viewport=ESCRITORIO, device_scale_factor=1)
        cel = navegador.new_page(viewport=CELULAR, device_scale_factor=2, is_mobile=True, has_touch=True)
        for p in lista:
            base = p.archivo.removesuffix(".html")
            capturas[p.archivo] = {
                "escritorio": capturar(esc, PANTALLAS / p.archivo, destino / f"{base}-esc.jpg", TRAMO_ESCRITORIO),
                "celular": capturar(cel, PANTALLAS / p.archivo, destino / f"{base}-cel.jpg", TRAMO_CELULAR, 78),
            }
            print(f"  capturada {p.archivo}: {len(capturas[p.archivo]['escritorio'])} + "
                  f"{len(capturas[p.archivo]['celular'])} tramos")
        if miniaturas:
            # Miniaturas del indice: la primera pantalla de escritorio, achicada.
            mini = navegador.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=0.3)
            MINIATURAS.mkdir(parents=True, exist_ok=True)
            for p in lista:
                mini.goto((PANTALLAS / p.archivo).as_uri(), wait_until="networkidle")
                _esperar_fuentes(mini, p.archivo)
                mini.screenshot(path=str(MINIATURAS / p.archivo.replace(".html", ".jpg")), type="jpeg", quality=80)
        navegador.close()
    return capturas


# --- 3. Presentacion y PDF ----------------------------------------------------------

CSS_PDF = """
@page { size: A4 landscape; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font: 400 10pt/1.4 'DM Sans', sans-serif; color: #1A1423; background: #FFF6EC; }
.hoja { width: 297mm; height: 210mm; padding: 11mm 13mm 9mm; page-break-after: always; position: relative; overflow: hidden;
  display: flex; flex-direction: column; }
.hoja:last-child { page-break-after: auto; }
.pie { position: absolute; left: 13mm; right: 13mm; bottom: 5mm; display: flex; justify-content: space-between;
  font-size: 7.5pt; color: #6B6275; }
h1, h2 { font-family: 'Bricolage Grotesque', sans-serif; margin: 0; letter-spacing: -.02em; }
.chip { display: inline-block; font: 700 7pt 'DM Sans'; letter-spacing: .08em; text-transform: uppercase;
  padding: .8mm 2.6mm; border-radius: 99mm; background: #C6F432; color: #1A1423; }
.portada { background: #1A1423; color: #FFF6EC; justify-content: flex-end; padding-bottom: 22mm; }
.portada .chip { align-self: flex-start; margin-bottom: 3mm; }
.portada::after { content: ""; position: absolute; right: -40mm; top: -30mm; width: 150mm; height: 150mm;
  border-radius: 50%; background: #6D3BEB; box-shadow: 0 0 0 18mm rgba(198,244,50,.12); }
.portada > *:not(.pie) { position: relative; z-index: 1; }
.portada .pie { z-index: 1; }
.portada img { width: 70mm; margin-bottom: 18mm; }
.portada h1 { font-size: 40pt; line-height: 1; }
.portada p { color: #B8AFC2; font-size: 12pt; margin: 4mm 0 0; max-width: 170mm; }
.portada .pie { color: #B8AFC2; }
.indice h1 { font-size: 24pt; margin-bottom: 6mm; }
.indice table { width: 100%; border-collapse: collapse; font-size: 8.6pt; }
.indice th { text-align: left; font: 700 7pt 'DM Sans'; letter-spacing: .08em; text-transform: uppercase; color: #6B6275;
  border-bottom: 1px solid #EADFD3; padding: 1.6mm 2mm; }
.indice td { border-bottom: 1px solid #EADFD3; padding: 1.5mm 2mm; }
.indice td.m { font-family: 'DM Mono', monospace; font-size: 7.8pt; }
.cab { display: flex; align-items: baseline; gap: 4mm; margin-bottom: 1.5mm; }
.cab h2 { font-size: 17pt; }
.cab .tramo { margin-left: auto; font: 500 8pt 'DM Mono', monospace; color: #6B6275; }
.ruta { font: 400 8pt 'DM Mono', monospace; color: #6B6275; margin-bottom: 2mm; }
.nota { font-size: 8.6pt; color: #3A3147; margin-bottom: 3mm; max-width: 230mm; }
.capturas { flex: 1; display: flex; gap: 7mm; min-height: 0; align-items: flex-start; }
.captura { display: flex; flex-direction: column; gap: 1.2mm; min-height: 0; height: 100%; }
.captura span { font: 700 6.8pt 'DM Sans'; letter-spacing: .1em; text-transform: uppercase; color: #6D3BEB; }
.captura img { display: block; width: auto; height: auto; max-width: 100%; max-height: calc(100% - 5mm);
  border: 1px solid #EADFD3; border-radius: 2mm; background: #fff; align-self: flex-start; }
.captura.esc { flex: 0 0 186mm; }
.captura.cel { flex: 0 0 60mm; }
.vacia { font-size: 8pt; color: #6B6275; font-style: italic; margin: 2mm 0 0; }
"""


def _img(ruta: Path | None) -> str:
    return f'<img src="{ruta.as_uri()}">' if ruta else '<p class="vacia">Esta versión terminó en la hoja anterior.</p>'


def armar_presentacion(capturas: dict, destino: Path) -> Path:
    logo = (MOCKUPS.parent / "marca" / "logo" / "tikquet-logo-principal-fondo-oscuro.svg").as_uri()
    fuentes = ("https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,700;12..96,800"
               "&family=DM+Mono:wght@400;500&family=DM+Sans:opsz,wght@9..40,400;9..40,700&display=swap")
    hojas = []
    total = 2 + sum(max(len(c["escritorio"]), len(c["celular"])) for c in capturas.values())
    n = 0

    def pie(texto: str) -> str:
        return f'<div class="pie"><span>Tik-quet · Mockups de pantallas · Tópicos II · UNLP</span><span>{texto}</span></div>'

    n += 1
    hojas.append(
        f'<section class="hoja portada"><img src="{logo}" alt="Tik-quet">'
        f'<span class="chip">Mockups · Tik-quet</span><h1>Mockups de pantallas</h1>'
        f'<p>Todas las pantallas de la ticketera con la marca Tik-quet aplicada, por rol, en escritorio (1280 px) '
        f'y celular (390 px). Datos, eventos y códigos ficticios.</p>{pie(f"{n} / {total}")}</section>'
    )
    filas = "".join(
        f"<tr><td>{ROLES[p.rol]}</td><td>{html.escape(p.titulo)}</td><td class='m'>{html.escape(p.ruta)}</td>"
        f"<td class='m'>{html.escape(p.componente)}</td><td class='m'>pantallas/{p.archivo}</td></tr>"
        for p in LISTA
    )
    n += 1
    hojas.append(
        f'<section class="hoja indice"><h1>Pantallas y correspondencia con la app</h1>'
        f'<table><tr><th>Rol</th><th>Pantalla</th><th>Ruta del frontend</th><th>Componente React</th>'
        f'<th>Mockup</th></tr>{filas}</table>{pie(f"{n} / {total}")}</section>'
    )
    for p in LISTA:
        esc, cel = capturas[p.archivo]["escritorio"], capturas[p.archivo]["celular"]
        partes = max(len(esc), len(cel))
        for i in range(partes):
            n += 1
            tramo = f"{i + 1} de {partes}" if partes > 1 else ""
            nota = f'<div class="nota">{html.escape(p.nota)}</div>' if i == 0 else ""
            hojas.append(
                f'<section class="hoja"><div class="cab"><span class="chip">{ROLES[p.rol]}</span>'
                f'<h2>{html.escape(p.titulo)}</h2><span class="tramo">{tramo}</span></div>'
                f'<div class="ruta">{html.escape(p.ruta)} · {html.escape(p.componente)} · pantallas/{p.archivo}</div>'
                f'{nota}<div class="capturas">'
                f'<div class="captura esc"><span>Escritorio · 1280 px</span>{_img(esc[i] if i < len(esc) else None)}</div>'
                f'<div class="captura cel"><span>Celular · 390 px</span>{_img(cel[i] if i < len(cel) else None)}</div>'
                f'</div>{pie(f"{n} / {total}")}</section>'
            )
    doc = (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><link rel="stylesheet" href="{fuentes}">'
           f'<style>{CSS_PDF}</style></head><body>{"".join(hojas)}</body></html>')
    ruta = destino / "presentacion.html"
    ruta.write_text(doc, encoding="utf-8")
    return ruta


def imprimir(presentacion: Path, revisar: Path | None = None) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        page = navegador.new_page()
        page.goto(presentacion.as_uri(), wait_until="networkidle")
        _esperar_fuentes(page, "presentación del PDF")
        page.pdf(path=str(PDF), format="A4", landscape=True, print_background=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
        if revisar:
            # Una imagen por pagina, de la misma presentacion que se imprimio.
            revisar.mkdir(parents=True, exist_ok=True)
            page.emulate_media(media="print")
            hojas = page.locator(".hoja")
            for i in range(hojas.count()):
                hojas.nth(i).screenshot(path=str(revisar / f"pagina-{i + 1:02d}.jpg"), type="jpeg", quality=70)
        navegador.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verificar", action="store_true", help="solo verificar enlaces, recursos y lista de pantallas")
    parser.add_argument("--capturas", type=Path, help="solo capturar las pantallas en este directorio (para revisar)")
    parser.add_argument("--solo", nargs="+", help="con --capturas: archivos de pantalla a capturar")
    parser.add_argument("--revisar", type=Path, help="además del PDF, guardar una imagen por página en este directorio")
    args = parser.parse_args()
    try:
        print("1/3 verificando enlaces y recursos...")
        verificar_enlaces(estricto=not args.capturas)
        if args.verificar:
            print(f"verificación OK ({len(LISTA)} pantallas registradas)")
            return 0
        if args.capturas:
            lista = [p for p in LISTA if not args.solo or p.archivo in args.solo]
            args.capturas.mkdir(parents=True, exist_ok=True)
            capturar_todo(args.capturas, lista, miniaturas=False)
            print(f"capturas en {args.capturas}")
            return 0
        tmp = Path(tempfile.mkdtemp(prefix="mockups-"))
        try:
            print("2/3 capturando pantallas...")
            capturas = capturar_todo(tmp)
            print("3/3 armando el PDF...")
            imprimir(armar_presentacion(capturas, tmp), args.revisar)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        print(f"listo: {PDF.relative_to(MOCKUPS.parent.parent)} ({PDF.stat().st_size / 1e6:.1f} MB)")
        return 0
    except ErrorMockups as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
