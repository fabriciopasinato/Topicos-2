"""Carga datos de demo a través del gateway, con el stack levantado.

Uso: python3 scripts/cargar_datos_demo.py
     DEMO_FECHA=2026-12-10 python3 scripts/cargar_datos_demo.py   (dia de la demo; por defecto, hoy)

Va por la API y no por SQL para que cada evento publicado llegue también a ventas.
Se puede correr varias veces: los eventos que ya existen (por nombre) se saltean.
Si una corrida falla a mitad de camino, el evento que estaba armando queda incompleto
y las siguientes lo saltean: para empezar de cero, `docker compose down -v`.
"""

import json
import os
import subprocess
import sys
import time as reloj
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, unquote

RAIZ = Path(__file__).resolve().parent.parent


def _leer_env():
    valores = {}
    env = RAIZ / ".env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8").splitlines():
            linea = linea.strip().removeprefix("export ").strip()
            if "=" in linea and not linea.startswith("#"):
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip().strip("\"'")
    return valores


ENV = _leer_env()


def configuracion(clave, por_defecto=None):
    return os.environ.get(clave) or ENV.get(clave) or por_defecto


GATEWAY = (configuracion("GATEWAY_URL") or f"http://localhost:{configuracion('GATEWAY_PORT', '8000')}").rstrip("/")
OWNER = ("demo-owner@ticketera.local", "demo-owner-123")
CLIENTE = ("demo-cliente@ticketera.local", "demo-cliente-123")
PERFIL_CLIENTE = {
    "nombre": "Cliente", "apellido": "Demo", "dni": "30123456", "fecha_nacimiento": "1990-05-20",
    "telefono": "11 5555-0000", "calle": "Av. Siempre Viva", "numero": "742", "localidad": "La Plata",
    "provincia": "Buenos Aires", "codigo_postal": "1900",
}
ARGENTINA = timezone(timedelta(hours=-3))

# (nombre, direccion, localidad, provincia). Nombres ficticios.
RECINTOS = [
    ("Estadio del Bosque", "Av. Iraola y 60", "La Plata", "Buenos Aires"),
    ("Teatro Diagonal", "Diagonal 74 1200", "La Plata", "Buenos Aires"),
    ("Club Ribera", "Calle Nueva York 400", "Berisso", "Buenos Aires"),
    ("Predio Costanero", "Av. Costanera s/n", "Ensenada", "Buenos Aires"),
    ("Centro de Convenciones del Paraná", "Av. Belgrano 1000", "Rosario", "Santa Fe"),
]

PLATEA_Y_CAMPO = [
    ("Platea", [{"nombre": "Platea A", "tipo": "numerada", "precio": "45000", "filas": ["A", "B", "C"], "asientos_por_fila": 10}]),
    ("Campo", [{"nombre": "Campo general", "tipo": "general", "precio": "25000", "capacidad": 500}]),
]
SALA = [
    ("Platea", [{"nombre": "Platea baja", "tipo": "numerada", "precio": "30000", "filas": ["A", "B", "C", "D"], "asientos_por_fila": 12}]),
    ("Pullman", [{"nombre": "Pullman", "tipo": "numerada", "precio": "18000", "filas": ["E", "F"], "asientos_por_fila": 12}]),
]
SOLO_GENERAL = [
    ("General", [{"nombre": "Acceso general", "tipo": "general", "precio": "60000", "capacidad": 2000}]),
]


def chico(capacidad):
    """Una sola zona general chica: para mostrar "Agotado" y "Ultimas entradas"."""
    return [("General", [{"nombre": "General", "tipo": "general", "precio": "15000", "capacidad": capacidad}])]


def dia_de_la_demo():
    valor = configuracion("DEMO_FECHA")
    return date.fromisoformat(valor) if valor else datetime.now(ARGENTINA).date()


DEMO = dia_de_la_demo()

# final: borrador | publicado | reprogramado | cancelado. compras: el cliente demo compra al publicarse.
# vender: entradas generales que compra el cliente demo (para dejar el evento agotado o en ultimas).
# dias: desde hoy; demo: True -> el dia de la demo (DEMO_FECHA) a las 23:30.
EVENTOS = [
    {"nombre": f"Noche de Cumbia Platense ({DEMO.day}/{DEMO.month})", "tipo": "recital", "generos": ["cumbia"],
     "recinto": "Estadio del Bosque", "demo": True, "organizador": "Producciones Faro",
     "participantes": ["La Delio del Bosque", "Los Palmeritas"], "descripcion": "Una noche entera de cumbia.",
     "zonas": PLATEA_Y_CAMPO, "final": "publicado", "compras": True},
    {"nombre": "Cumbia en la Ribera", "tipo": "festival", "generos": ["cumbia", "cuarteto"], "recinto": "Club Ribera",
     "dias": 6, "organizador": "Producciones Faro", "participantes": ["Los Palmeritas", "La Banda del Puerto"],
     "descripcion": "Festival de cumbia y cuarteto frente al río.", "zonas": SOLO_GENERAL, "final": "publicado"},
    {"nombre": "Cumbia Íntima", "tipo": "recital", "generos": ["cumbia"], "recinto": "Teatro Diagonal", "dias": 9,
     "organizador": "Compañía Telón Rojo", "participantes": ["La Delio del Bosque"],
     "descripcion": "Formato acústico, pocas entradas.", "zonas": chico(10), "final": "publicado", "vender": 10},
    {"nombre": "Tango bajo las estrellas", "tipo": "recital", "generos": ["tango"], "recinto": "Predio Costanero",
     "dias": 3, "organizador": "Milonga del Río", "participantes": ["Orquesta Típica Costanera"],
     "zonas": chico(20), "final": "publicado", "vender": 18},
    {"nombre": "Humor en Berisso", "tipo": "teatro", "generos": ["stand-up"], "recinto": "Club Ribera", "dias": 5,
     "organizador": "Risas SRL", "participantes": ["Laura Gil", "Pato Ferreyra"], "zonas": SALA, "final": "publicado"},
    {"nombre": "Clásico del Río", "tipo": "deporte", "generos": ["basquet"], "recinto": "Club Ribera", "dias": 8,
     "organizador": "Liga Ribereña", "participantes": ["Club Ribera", "Atlético Costanero"],
     "zonas": SOLO_GENERAL, "final": "publicado"},
    {"nombre": "Los Pájaros Eléctricos - Gira 2027", "tipo": "recital", "generos": ["rock", "pop"],
     "recinto": "Estadio del Bosque", "dias": 20, "organizador": "Producciones Faro",
     "participantes": ["Los Pájaros Eléctricos", "Marea Baja"],
     "descripcion": "Presentación del nuevo disco.", "zonas": PLATEA_Y_CAMPO, "final": "publicado", "compras": True},
    {"nombre": "Hamlet", "tipo": "teatro", "generos": ["drama"], "recinto": "Teatro Diagonal", "dias": 10,
     "organizador": "Compañía Telón Rojo", "participantes": ["Elenco Telón Rojo"],
     "descripcion": "Versión clásica en dos actos.", "zonas": SALA, "final": "publicado", "compras": True},
    {"nombre": "Final de la Copa Regional", "tipo": "deporte", "generos": ["futbol"], "recinto": "Estadio del Bosque",
     "dias": 35, "organizador": "Liga Regional", "participantes": ["Club Atlético Norte", "Deportivo Sur"],
     "zonas": PLATEA_Y_CAMPO, "final": "publicado"},
    {"nombre": "Festival Primavera Sonora", "tipo": "festival", "generos": ["rock", "pop", "electronica"],
     "recinto": "Predio Costanero", "dias": 90, "organizador": "Producciones Faro",
     "participantes": ["Marea Baja", "Dúo Aurora", "Los Pájaros Eléctricos"],
     "descripcion": "Tres escenarios, dos días.", "zonas": SOLO_GENERAL, "final": "publicado"},
    {"nombre": "Jornada de Ingeniería de Software", "tipo": "conferencia", "generos": ["tecnologia"],
     "recinto": "Centro de Convenciones del Paraná", "dias": 45, "organizador": "Comunidad Dev Ribera",
     "participantes": ["Ana Ruiz", "Martín Sosa"], "zonas": SOLO_GENERAL, "final": "publicado"},
    {"nombre": "Stand-up de Fin de Año", "tipo": "teatro", "generos": ["stand-up", "comedia"],
     "recinto": "Teatro Diagonal", "dias": 25, "organizador": "Risas SRL", "participantes": ["Laura Gil"],
     "zonas": SALA, "final": "reprogramado"},
    {"nombre": "Dúo Aurora en vivo", "tipo": "recital", "generos": ["folklore"], "recinto": "Teatro Diagonal",
     "dias": 15, "organizador": "Compañía Telón Rojo", "participantes": ["Dúo Aurora"], "zonas": SALA,
     "final": "cancelado", "compras": True, "devoluciones": True},
    {"nombre": "Noche de Jazz (en preparación)", "tipo": "recital", "generos": ["jazz"],
     "recinto": "Centro de Convenciones del Paraná", "dias": 60, "organizador": "Comunidad Dev Ribera",
     "participantes": [], "zonas": SOLO_GENERAL, "final": "borrador"},
    {"nombre": "Obra sin título (borrador)", "tipo": "teatro", "generos": [], "recinto": "Teatro Diagonal", "dias": 70,
     "organizador": "Compañía Telón Rojo", "participantes": [], "zonas": [], "final": "borrador"},
]


class ErrorApi(Exception):
    def __init__(self, metodo, ruta, status, cuerpo, retry_after=None):
        super().__init__(f"{metodo} {ruta} -> {status}: {cuerpo}")
        self.status = status
        self.retry_after = retry_after


def pedir(metodo, ruta, cuerpo=None, token=None, headers=None):
    try:
        return _pedir(metodo, ruta, cuerpo, token, headers)
    except ErrorApi as error:
        if error.status != 429:
            raise
        espera = min(int(error.retry_after or 5), 60)
        print(f"… rate limit del gateway: espero {espera} s y reintento")
        reloj.sleep(espera)
        return _pedir(metodo, ruta, cuerpo, token, headers)


def _pedir(metodo, ruta, cuerpo, token, headers):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(f"{GATEWAY}{ruta}", data=datos, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for clave, valor in (headers or {}).items():
        req.add_header(clave, valor)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            texto = resp.read().decode()
            return json.loads(texto) if texto else None
    except urllib.error.HTTPError as error:
        raise ErrorApi(metodo, ruta, error.code, error.read().decode(), error.headers.get("Retry-After")) from None


def credenciales_admin():
    email, password = configuracion("ADMIN_EMAIL"), configuracion("ADMIN_PASSWORD")
    if not email or not password:
        sys.exit("Faltan ADMIN_EMAIL / ADMIN_PASSWORD (en el .env o como variables de entorno).")
    return email, password


def login(email, password):
    return pedir("POST", "/api/auth/login", {"email": email, "password": password})["access_token"]


def asegurar_usuario(ruta, credenciales, token=None, perfil=None):
    try:
        pedir("POST", ruta, {"email": credenciales[0], "password": credenciales[1], **(perfil or {})}, token)
    except ErrorApi as error:
        if error.status != 409:  # 409: ya existe
            raise


CONSULTA_MAILPIT = """
import json, re, sys, urllib.parse, urllib.request
base = "http://mailpit:8025/api/v1/"
leer = lambda ruta: json.load(urllib.request.urlopen(base + ruta, timeout=5))
for mensaje in leer("search?query=" + urllib.parse.quote("to:" + sys.argv[1]))["messages"]:
    link = re.search(r"verificar\\S*[?&]token=([^\\s&]+)", leer("message/" + mensaje["ID"])["Text"])
    if link:
        print(link.group(1))
        break
"""


def token_de_verificacion(email):
    # Mailpit no publica puertos: se lo consulta desde adentro del contenedor de auth.
    # Auth manda el email después de responder el registro, así que puede tardar unos segundos.
    for _ in range(10):
        try:
            resultado = subprocess.run(
                ["docker", "compose", "exec", "-T", "auth", "python", "-c", CONSULTA_MAILPIT, email],
                cwd=RAIZ, capture_output=True, text=True, timeout=30,
            )
        except FileNotFoundError:
            raise RuntimeError("no se encontró el comando docker para leer el email de verificación") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("mailpit no respondió a tiempo") from None
        if resultado.returncode != 0:
            raise RuntimeError(f"no se pudo consultar mailpit: {resultado.stderr.strip()}")
        if token := resultado.stdout.strip():
            return unquote(token)
        reloj.sleep(1)
    raise RuntimeError(f"no llegó el email de verificación de {email} a mailpit")


def login_verificando(email, password):
    try:
        return login(email, password)
    except ErrorApi as error:
        if error.status != 403:  # 403: email sin verificar
            raise
    pedir("POST", "/api/auth/verificar-email", {"token": token_de_verificacion(email)})
    return login(email, password)


def fecha_en(dias):
    hoy = datetime.now(ARGENTINA).date()
    return datetime.combine(hoy + timedelta(days=dias), time(20, 0), ARGENTINA).isoformat()


def fecha_de(spec):
    if spec.get("demo"):
        return datetime.combine(DEMO, time(23, 30), ARGENTINA).isoformat()
    return fecha_en(spec["dias"])


def asegurar_recintos(owner):
    existentes = {r["nombre"]: r["id"] for r in pedir("GET", "/api/eventos/recintos")}
    for nombre, direccion, localidad, provincia in RECINTOS:
        if nombre not in existentes:
            existentes[nombre] = pedir("POST", "/api/eventos/recintos", {
                "nombre": nombre, "direccion": direccion, "localidad": localidad, "provincia": provincia,
            }, owner)["id"]
    return existentes


def crear_evento(spec, recintos, owner):
    evento = pedir("POST", "/api/eventos", {
        "nombre": spec["nombre"], "fecha": fecha_de(spec), "recinto_id": recintos[spec["recinto"]],
        "tipo": spec["tipo"], "generos": spec.get("generos", []), "organizador": spec["organizador"],
        "participantes": spec["participantes"],
        "descripcion": spec.get("descripcion", ""),
    }, owner)
    for nombre_sector, zonas in spec["zonas"]:
        sector = pedir("POST", f"/api/eventos/{evento['id']}/sectores", {"nombre": nombre_sector}, owner)
        for zona in zonas:
            pedir("POST", f"/api/eventos/{evento['id']}/sectores/{sector['id']}/zonas", zona, owner)
    return evento["id"]


def comprar(evento_id, cliente):
    disponibilidad = pedir("GET", f"/api/ventas/eventos/{evento_id}/disponibilidad")
    asientos, generales = [], []
    for zona in disponibilidad["zonas"]:
        if zona["tipo"] == "numerada":
            asientos += [a["ticket_id"] for a in zona["asientos"] if a["disponible"]][:2]
        else:
            generales.append({"zona_id": zona["zona_id"], "cantidad": 3})
    reserva = pedir("POST", "/api/ventas/reservas", {"evento_id": evento_id, "asientos": asientos, "generales": generales},
                    cliente, {"Idempotency-Key": str(uuid.uuid4())})
    pedir("POST", f"/api/ventas/reservas/{reserva['id']}/pago", token=cliente)


def vender_generales(evento_id, cliente, cantidad):
    """Compra `cantidad` entradas generales en reservas de hasta RESERVA_MAX_TICKETS."""
    maximo = int(configuracion("RESERVA_MAX_TICKETS", "10"))
    zona = next(z for z in pedir("GET", f"/api/ventas/eventos/{evento_id}/disponibilidad")["zonas"] if z["tipo"] == "general")
    while cantidad > 0:
        lote = min(cantidad, maximo)
        reserva = pedir("POST", "/api/ventas/reservas", {
            "evento_id": evento_id, "asientos": [], "generales": [{"zona_id": zona["zona_id"], "cantidad": lote}],
        }, cliente, {"Idempotency-Key": str(uuid.uuid4())})
        pedir("POST", f"/api/ventas/reservas/{reserva['id']}/pago", token=cliente)
        cantidad -= lote


def pedir_devoluciones(evento_id, cliente, admin):
    """Deja una devolución en cada estado (pendiente, aprobada, rechazada) y un ticket sin pedir."""
    items = [t["orden_item_id"] for orden in pedir("GET", "/api/ventas/compras", token=cliente)
             for t in orden["tickets"] if t["evento_id"] == evento_id]
    _pendiente, aprobada, rechazada = (
        pedir("POST", "/api/ventas/devoluciones", {"orden_item_id": item, "motivo": "El evento se canceló"}, cliente)
        for item in items[:3]
    )
    pedir("POST", f"/api/ventas/devoluciones/{aprobada['id']}/aprobar", {"nota": "Reintegro aprobado"}, admin)
    pedir("POST", f"/api/ventas/devoluciones/{rechazada['id']}/rechazar",
          {"nota": "Solicitud duplicada, ya se reintegró por otro medio"}, admin)


# «Para vos»: ademas de sus compras, el cliente demo vio estos eventos y buscó esto.
VISTAS_DEMO = ["Cumbia en la Ribera", "Humor en Berisso", "Festival Primavera Sonora"]
BUSQUEDA_DEMO = "recitales de rock"
ESPERA_INDICE_S = 60


def sembrar_para_vos(cliente, ids_por_nombre):
    """Vistas y una búsqueda del cliente demo. descubrimiento solo registra vistas de eventos
    que ya están en su índice, y los recién publicados entran en el ciclo siguiente (10 s):
    se reintenta hasta ESPERA_INDICE_S. Corrido otra vez, no repite las vistas ya registradas."""
    ids = [ids_por_nombre[n] for n in VISTAS_DEMO if n in ids_por_nombre]
    limite = reloj.monotonic() + ESPERA_INDICE_S
    try:
        while True:
            historial = pedir("GET", "/api/descubrimiento/historial", token=cliente)
            vistos = {v["evento_id"] for v in historial["ultimas_vistas"]}
            faltan = [i for i in ids if i not in vistos]
            if not faltan:
                break
            if reloj.monotonic() > limite:
                print(f"! «Para vos»: {len(faltan)} vistas no se registraron (¿descubrimiento sincronizando?)")
                break
            for evento_id in faltan:
                pedir("POST", "/api/descubrimiento/vistas", {"evento_id": evento_id}, cliente)
            reloj.sleep(3)
        pedir("GET", f"/api/descubrimiento/buscar?q={quote(BUSQUEDA_DEMO)}", token=cliente)
        print(f"«Para vos»: el cliente demo vio {len(ids)} eventos y buscó «{BUSQUEDA_DEMO}».")
    except ErrorApi as error:
        print(f"! «Para vos»: no se pudieron cargar las vistas y la búsqueda ({error})")


def main():
    try:
        admin = login(*credenciales_admin())
    except urllib.error.URLError as error:
        sys.exit(f"No se pudo conectar con el gateway en {GATEWAY}. ¿Está levantado el stack? ({error.reason})")
    except ErrorApi as error:
        sys.exit(f"No se pudo entrar como admin: {error}")

    asegurar_usuario("/api/auth/event-owners", OWNER, admin)
    owner = login(*OWNER)
    asegurar_usuario("/api/auth/registro", CLIENTE, perfil=PERFIL_CLIENTE)
    try:
        cliente = login_verificando(*CLIENTE)
    except (ErrorApi, RuntimeError) as error:
        cliente = None
        print(f"! El cliente demo no pudo iniciar sesión; se saltean las compras ({error})")

    recintos = asegurar_recintos(owner)
    ya_cargados = {e["nombre"] for e in pedir("GET", "/api/eventos/mios", token=owner)}

    creados = 0
    for spec in EVENTOS:
        if spec["nombre"] in ya_cargados:
            print(f"= {spec['nombre']}: ya existe")
            continue
        evento_id = crear_evento(spec, recintos, owner)
        if spec["final"] != "borrador":
            pedir("POST", f"/api/eventos/{evento_id}/publicar", token=owner)
            if spec.get("compras") and cliente:
                comprar(evento_id, cliente)
            if spec.get("vender") and cliente:
                vender_generales(evento_id, cliente, spec["vender"])
        if spec["final"] == "reprogramado":
            pedir("POST", f"/api/eventos/{evento_id}/reprogramar", {"fecha": fecha_en(spec["dias"] + 14)}, owner)
        elif spec["final"] == "cancelado":
            pedir("POST", f"/api/eventos/{evento_id}/cancelar", token=owner)
        if spec.get("devoluciones") and cliente:
            pedir_devoluciones(evento_id, cliente, admin)
        creados += 1
        print(f"+ {spec['nombre']} ({spec['final']})")

    if cliente:
        sembrar_para_vos(cliente, {e["nombre"]: e["id"] for e in pedir("GET", "/api/eventos/mios", token=owner)})

    print(f"\n{creados} eventos creados, {len(EVENTOS) - creados} ya existían.")
    print(f"Recital de cumbia en La Plata para la demo: {DEMO.isoformat()} a las 23:30.")
    print('Probá en la cartelera: "qué eventos de cumbia hay hoy en la plata".')
    print(f"Event owner demo: {OWNER[0]} / {OWNER[1]}")
    if cliente:
        print(f"Cliente demo:     {CLIENTE[0]} / {CLIENTE[1]}")
    else:
        print("Cliente demo:     no disponible (no pudo iniciar sesión, ver el aviso de arriba)")


if __name__ == "__main__":
    main()
