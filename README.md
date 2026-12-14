# Topicos-2 - Ticketera de eventos

Trabajo final de Tópicos II (UNLP). Plataforma de venta de entradas con arquitectura de microservicios.

## Componentes

| Contenedor | Qué hace | Puerto en el host |
|---|---|---|
| `frontend` | SPA React | `3000` |
| `gateway` | Único punto de entrada: JWT, rate limit, bitácora | `8000` |
| `auth` | Usuarios, roles y tokens | (solo red interna, 8001) |
| `eventos` | Eventos, recintos y zonas | (solo red interna, 8002) |
| `eventos-cron` | Reintenta las reprogramaciones y cancelaciones pendientes hacia ventas | (ninguno) |
| `ventas` | Inventario, reservas y compras | (solo red interna, 8003) |
| `descubrimiento` | Búsqueda en lenguaje natural, eventos relacionados y recomendaciones «Para vos»; mantiene el índice leyendo los cambios de eventos y ventas, y guarda las señales de cada cliente en `descubrimiento_db` | (solo red interna, 8004) |
| `weaviate` | Base vectorial: el índice de búsqueda (se puede reconstruir) | (solo red interna, 8080 y 50051) |
| `embeddings` | Convierte texto en vectores (modelo multilingüe MiniLM) | (solo red interna, 8080) |
| `llm` | Modelo de lenguaje local (llama.cpp + Qwen2.5-3B). Solo con el perfil `llm-local` | (solo red interna, 8080) |
| `postgres` | Una base y un usuario por servicio | (solo red interna, 5432) |
| `redis` | Contadores del rate limit, revocación de sesiones y cache de la búsqueda | (solo red interna, 6379) |
| `mailpit` | Servidor de email **de desarrollo**: recibe los emails y no los entrega a nadie | (solo red interna, 1025 y 8025) |

Solo `frontend` y `gateway` publican puertos. El resto se accede por nombre dentro de la red de Compose (`postgres:5432`, `auth:8001`, ...).

## Requisitos

- Docker Desktop (o Docker Engine) con Docker Compose v2.
- Python 3.9 o superior, solo para el script de datos de demo (en Windows se corre con `python` o `py`, en vez de `python3`).

## Primer arranque

```bash
cp .env.example .env
docker compose up -d
```

`.env` tiene las credenciales locales y **no se commitea**. Los valores de `.env.example` sirven para desarrollo.

Con eso:

- Frontend: http://localhost:3000
- Gateway: http://localhost:8000 (estado en http://localhost:8000/health)
- Administrador inicial: el `ADMIN_EMAIL` / `ADMIN_PASSWORD` del `.env`

Con el `.env` de ejemplo se levanta todo, incluidos:

- **El modelo de lenguaje local** (`llm`), porque `.env.example` trae `COMPOSE_PROFILES=llm-local`. La primera vez descarga ~2 GB y tarda de 5 a 20 minutos en quedar sano. El resto del sistema no lo espera: mientras tanto, la búsqueda anda solo con el diccionario. Para levantar sin él, ver [Levantar con o sin el modelo local](#levantar-con-o-sin-el-modelo-local).
- **Mailpit** (`mailpit`), el buzón de los emails de desarrollo. Arranca siempre, sin configurar nada. Para ver los emails, ver [Emails](#emails-verificación-y-recuperación-de-cuenta).

`docker compose up -d` es idempotente: crea lo que falta (red, volúmenes, imágenes, contenedores) y reutiliza lo que ya existe. Los contenedores arrancan en orden según su estado de salud: `postgres` y `redis`, luego `auth`, `eventos` y `ventas`, luego `gateway` y `eventos-cron`, luego `frontend`. `descubrimiento` espera a `postgres`, `redis`, `weaviate`, `embeddings` y, si está activo, a `llm`; el resto del sistema no lo espera (sin él, solo la búsqueda y «Para vos» responden 503). `eventos-cron` espera solo a `eventos` (que aplica las migraciones de su base), no a `ventas`. Si un servicio se cae, Docker lo reinicia solo.

### Datos de demo

Con el stack levantado:

```bash
python3 scripts/cargar_datos_demo.py
```

Carga por la API un event owner y un cliente de demo, 5 recintos en distintas localidades y 15 eventos de todas las categorías y estados (publicados con géneros, con entradas vendidas, uno agotado, uno con últimas entradas, reprogramado, cancelado y borradores). Uno de los eventos es "Noche de Cumbia Platense", en La Plata, el día de la corrida (o el de `DEMO_FECHA=AAAA-MM-DD`), para probar la búsqueda "qué eventos de cumbia hay hoy en la plata". En el evento cancelado deja una devolución pendiente, una aprobada y una rechazada, para ver "Mis compras" y `/admin/devoluciones` con datos. Al final muestra el email y la contraseña de los dos usuarios de demo, para entrar con ellos al front. Son usuarios de prueba con contraseñas fijas, solo para el ambiente local. Va por el gateway y no por SQL para que los eventos publicados lleguen también a ventas. Se puede correr las veces que quieras: los eventos que ya existen se saltean. Si una corrida falla a mitad de camino, el evento que estaba armando queda incompleto y las siguientes lo saltean; en ese caso, empezá de cero con `docker compose down -v` (borra las bases).

### eventos-cron

Cuando un owner reprograma o cancela un evento publicado, eventos guarda la operación antes de avisarle a ventas (*transactional outbox*). Si ventas no responde, la operación queda pendiente y `eventos-cron` la reintenta sola, con espera creciente (5 s, 10 s, 20 s... hasta 60 s), hasta que ventas la confirme.

- Ver qué está reintentando: `docker compose logs -f eventos-cron` (cada fallo muestra la operación, el evento y el número de intento).
- Configuración en `.env`: `CRON_INTERVALO_SEGUNDOS` (cada cuánto revisa, 5 por defecto) y `CRON_LOTE` (operaciones como máximo por ciclo, 20 por defecto).
- Salud: el healthcheck falla si el proceso no completa un ciclo en 3 intervalos (`python -m app.cron --salud`).

### Búsqueda y relacionados (`descubrimiento`)

El buscador del front interpreta frases como "recitales de rock este finde en Rosario" y las convierte en filtros (localidad, fecha, categoría, género) que se ven como etiquetas y se pueden quitar. El detalle de un evento muestra eventos relacionados. El índice se actualiza solo cada 10 s (`SYNC_INTERVALO_S`) leyendo los cambios de eventos y ventas; un evento agotado sale de relacionados y va al final de la búsqueda. Diseño completo en [el design del change](openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md).

**Quién interpreta la búsqueda.** Siempre interpreta primero un diccionario (localidades, categorías, géneros con algunos sinónimos y fechas como "hoy", "este finde", "el sábado" o "el 5 de enero"). Si quedan palabras que no conoce ("algo para reírme"), se consulta al modelo de lenguaje, y de su respuesta se usa solo lo que se apoya en esas palabras: no puede cambiar lo que encontró el diccionario ni inventar una fecha que la búsqueda no dice. El modelo se elige con `LLM_PROVEEDOR` en `.env`:

| Modo | Configuración | Notas |
|---|---|---|
| `local` (por defecto) | `COMPOSE_PROFILES=llm-local`, `LLM_PROVEEDOR=local` | Levanta el contenedor `llm`. Sin costo ni claves. La primera vez descarga el modelo (~2 GB) al volumen `llm_modelos`: según la conexión, el contenedor tarda de 5 a 20 minutos en quedar sano. Las búsquedas que el diccionario entiende son instantáneas; las demás tardan de 4 a 6 s (después quedan en cache). La primera consulta después de arrancar `llm` tarda ~17 s: pasa el timeout y se responde con el diccionario |
| `anthropic` / `openai` | `LLM_PROVEEDOR=anthropic`, `LLM_MODELO=...`, `LLM_API_KEY=...` y sacar `llm-local` de `COMPOSE_PROFILES` | La clave va solo en `.env`, nunca en el código |
| `ninguno` | `LLM_PROVEEDOR=ninguno` y sacar `llm-local` de `COMPOSE_PROFILES` | Solo el diccionario. Instantáneo, no entiende frases libres |

Con las 30 búsquedas de ejemplo, el diccionario solo acierta todos los filtros en 22, el modo local con Qwen2.5-3B (por defecto) en 25 y con Qwen2.5-1.5B en 23. En una máquina con poca RAM, el de 1.5B usa ~1 GB en vez de ~2 GB y tarda unos 3,6 s en vez de 5,5 s: `LLM_LOCAL_REPO=Qwen/Qwen2.5-1.5B-Instruct-GGUF`, `LLM_LOCAL_ARCHIVO=qwen2.5-1.5b-instruct-q4_k_m.gguf` y `LLM_MODELO=qwen2.5-1.5b-instruct`. Cualquier cambio de modelo se mide con `app.evaluar` (resultados en el [design](openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md#10-evaluación-de-la-interpretación)).

Si el LLM falla o tarda más de `LLM_TIMEOUT_S`, se usa el diccionario y la búsqueda sigue andando. Para usar otro modelo local, cambiar `LLM_LOCAL_REPO` y `LLM_LOCAL_ARCHIVO` (un GGUF de Hugging Face) y `LLM_MODELO`, y `docker compose up -d llm descubrimiento`.

**Memoria:** el modo local suma unos 2,9 GB de RAM (embeddings ~650 MB, llm ~2 GB, weaviate ~100 MB, descubrimiento ~70 MB). Sin `llm`, unos 850 MB. El modelo de embeddings viene dentro de la imagen (se descarga al construirla).

#### Levantar con o sin el modelo local

El contenedor `llm` solo existe con el perfil `llm-local` de Compose. El perfil se activa con `COMPOSE_PROFILES` en el `.env`, así que **no hace falta pasar `--profile` en cada comando**: `docker compose up -d` lee el `.env` y decide solo. `embeddings` y `weaviate` se levantan siempre, con o sin modelo de lenguaje: los necesitan la búsqueda, los relacionados y «Para vos».

Ver cuál está activo:

```bash
docker compose config --services   # aparece llm solo si el perfil está activo
docker compose ps llm               # el contenedor, si está corriendo
```

**Con el modelo local (por defecto).** En el `.env`:

```env
COMPOSE_PROFILES=llm-local
LLM_PROVEEDOR=local
```

Después `docker compose up -d`. La primera vez el contenedor `llm` descarga el modelo al volumen `llm_modelos` (5 a 20 minutos, según la conexión); las siguientes arranca en segundos. Para seguir la descarga: `docker compose logs -f llm`. Está listo cuando `docker compose ps llm` dice `healthy`.

**Sin el modelo local** (máquina con poca RAM, o para arrancar más rápido). En el `.env`, dejar `COMPOSE_PROFILES` vacío y elegir otro proveedor:

```env
COMPOSE_PROFILES=
LLM_PROVEEDOR=ninguno      # solo el diccionario
# o LLM_PROVEEDOR=anthropic / openai, con LLM_MODELO y LLM_API_KEY (ver la tabla de arriba)
```

Después:

```bash
docker compose up -d          # recrea descubrimiento con el proveedor nuevo
docker compose rm -sf llm     # baja el llm que ya estaba corriendo
```

El segundo comando hace falta porque, sin el perfil, `docker compose up -d` ignora el contenedor `llm` pero **no lo apaga** si ya estaba levantado. El modelo descargado queda en el volumen, así que volver al modo local no lo descarga de nuevo. Para recuperar esos ~2 GB de disco: `docker volume rm ticketera_llm_modelos`.

**Volver al modo local:** poner otra vez `COMPOSE_PROFILES=llm-local` y `LLM_PROVEEDOR=local`, y `docker compose up -d`.

Comandos:

```bash
# Comparar la interpretación del LLM contra las búsquedas de ejemplo (evaluacion/busquedas.yaml)
docker compose exec descubrimiento python -m app.evaluar
docker compose exec descubrimiento python -m app.evaluar --proveedor diccionario

# Reconstruir el índice desde cero (por ejemplo, después de cambiar el modelo de embeddings)
docker compose exec descubrimiento python -m app.reindexar
```

### Recomendaciones «Para vos»

Un cliente con sesión ve arriba de la cartelera hasta 6 eventos recomendados según lo que compró, vio y buscó, cada uno con su motivo ("Porque compraste entradas para…", "Porque viste…", "Por tus búsquedas de Jazz"). Solo recomienda eventos publicados que todavía no empezaron y no están agotados, nunca lo que ya compró ni lo que ya vio. Sin señales, la sección no aparece. Lo calcula `descubrimiento` sin modelo de lenguaje, con los mismos vectores del índice: una compra pesa más que una vista y lo reciente más que lo viejo. Una compra nueva se tiene en cuenta en menos de 30 s y un recomendado que se agota sale en el ciclo siguiente. Diseño completo en [el design del change](openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md).

**Privacidad del historial.**

- Se guarda solo lo necesario, en `descubrimiento_db`: qué eventos vio el cliente (cuántas veces y la última), los filtros que el buscador entendió (categorías, géneros y localidad, **nunca el texto escrito**) y sus compras y devoluciones.
- Las vistas y búsquedas de event owners y administradores no se guardan.
- En «Mi perfil», el bloque «Tu historial» muestra cuántos eventos vio y cuántas búsquedas hizo, con los últimos eventos vistos. «Borrar mi historial» elimina vistas y búsquedas, y hace que las compras anteriores dejen de usarse para recomendar.
- Las señales de más de 180 días se borran solas una vez por día.
- Ninguna ruta acepta un id de cliente: la identidad sale del token, así que cada cliente solo ve y borra lo suyo.

Si la base de `descubrimiento` no responde, la cartelera, el detalle y la búsqueda funcionan igual, sin «Para vos». El cliente de los datos de demo ya tiene compras, vistas y una búsqueda, así que ve la sección al entrar.

### Entradas con QR

En «Mis compras», cada entrada muestra el evento, el recinto con su localidad y el sector y la zona, que el frontend pide a `eventos` una vez por evento (si no responde, la entrada dice «Evento #id»). Las entradas vigentes llevan un QR que cambia cada 5 minutos, con una cuenta regresiva; al tocarlo se abre en grande para escanear.

- El QR lo entrega `GET /api/ventas/compras/qr`, una sola consulta para todas las entradas del cliente, con `Cache-Control: no-store`:

  ```json
  {
    "ventana_segundos": 300,
    "vence_at": "2026-12-20T21:05:00Z",
    "segundos_restantes": 183,
    "codigos": [{ "orden_item_id": 501, "contenido": "TQ1.501.5992668.K7Q2M4ZXB3LP9WRT5NDHC6YA" }]
  }
  ```

- El contenido es `TQ1.<orden_item_id>.<ventana>.<firma>`: la firma es un HMAC-SHA256 del secreto de esa compra y del número de ventana. Cada compra tiene su propio secreto, que nunca sale de `ventas`, y los códigos no se guardan: se recalculan. Así se pueden verificar más adelante en el acceso.
- Una entrada tiene QR mientras su devolución no esté aprobada, el evento no esté cancelado y no hayan pasado más horas desde el inicio que las configuradas. Con una devolución pendiente conserva el QR.
- Configuración en `.env`: `QR_VENTANA_SEGUNDOS` (cada cuánto cambia, 300 por defecto) y `QR_HORAS_TRAS_INICIO` (hasta cuántas horas después del inicio sigue habiendo QR, 6 por defecto).
- Validar el QR en la puerta todavía no está implementado.

## Comandos habituales

| Quiero... | Comando | ¿Y los datos? |
|---|---|---|
| Levantar todo (primera vez o cualquier vez) | `docker compose up -d` | Se mantienen |
| Levantar con mi código nuevo | `docker compose up -d --build` | Se mantienen |
| Pausar todo | `docker compose stop` | Se mantienen |
| Bajar y borrar contenedores | `docker compose down` | Se mantienen (los volúmenes quedan) |
| Empezar de cero | `docker compose down -v` | **Se borran** (bases, Redis, el índice de búsqueda y el modelo local descargado, que se vuelve a bajar) |
| Ver el estado | `docker compose ps` | - |
| Ver los logs de un servicio | `docker compose logs -f ventas` | - |
| Levantar sin el modelo local | `COMPOSE_PROFILES=` y `LLM_PROVEEDOR=ninguno` en el `.env`, después `docker compose up -d` y `docker compose rm -sf llm` ([detalle](#levantar-con-o-sin-el-modelo-local)) | Se mantienen |
| Ver los emails de desarrollo | Túnel a Mailpit y http://localhost:8025 ([detalle](#cómo-controlar-los-emails)) | - |

## Emails (verificación y recuperación de cuenta)

Auth envía emails para verificar la cuenta, restablecer la contraseña y avisar bloqueos. En desarrollo van al contenedor `mailpit`, que **no los entrega a nadie** y, como el resto de los servicios internos, **no publica puertos**: la bandeja no es accesible desde otras máquinas de tu red (los emails tienen links de restablecimiento).

### Levantar Mailpit

Mailpit **se levanta solo** con el resto del stack: no tiene perfil ni variables que activar. Con el `.env` de ejemplo, auth ya le manda los emails (`SMTP_HOST=mailpit`, `SMTP_PORT=1025`).

```bash
docker compose up -d            # levanta todo, Mailpit incluido
docker compose ps mailpit       # tiene que decir "healthy"
docker compose up -d mailpit    # levantar solo Mailpit (por ejemplo, si lo paraste)
docker compose restart mailpit  # reiniciarlo (vacía la bandeja)
```

Como no publica puertos, la bandeja **no** está en http://localhost:8025 por sí sola: para verla hay que abrir el túnel de la opción A, o usar la consola (opción B).

### Cómo controlar los emails

Mailpit es un **buzón de pruebas**: guarda todos los emails que manda el sistema (a cualquier destinatario) y no los entrega a nadie. Hay dos formas de mirarlo. En ambas, el stack tiene que estar levantado (`docker compose up -d`).

**Opción A: en el navegador** (la más cómoda, ideal para la defensa)

1. En una terminal, abrí un túnel temporal que escucha **solo en tu máquina**:

   ```bash
   docker run --rm --network ticketera_net -p 127.0.0.1:8025:8025 alpine/socat TCP-LISTEN:8025,fork TCP:mailpit:8025
   ```

2. Dejá esa terminal abierta y entrá a http://localhost:8025. Vas a ver la bandeja con todos los emails: hacé click en uno para leerlo y abrir su link.
3. Cuando termines, cortá el túnel con **Ctrl+C**. Mientras está abierto no es accesible desde otras máquinas de la red.

**Opción B: por consola** (sin abrir nada)

Listar todos los emails (fecha, destinatario y asunto):

```bash
docker compose exec auth python -c "import urllib.request,json; [print(m['Created'][:19], '|', m['To'][0]['Address'], '|', m['Subject']) for m in json.load(urllib.request.urlopen('http://mailpit:8025/api/v1/messages'))['messages']]"
```

Leer el último email completo (con el link para verificar o restablecer):

```bash
docker compose exec auth python -c "import urllib.request,json; print(json.load(urllib.request.urlopen('http://mailpit:8025/api/v1/message/latest'))['Text'])"
```

Ver solo los emails de un usuario (cambiá el email al final de la URL):

```bash
docker compose exec auth python -c "import urllib.request,json; [print(m['Created'][:19], '|', m['Subject']) for m in json.load(urllib.request.urlopen('http://mailpit:8025/api/v1/search?query=to:ana@example.com'))['messages']]"
```

Vaciar la bandeja:

```bash
docker compose exec auth python -c "import urllib.request; urllib.request.urlopen(urllib.request.Request('http://mailpit:8025/api/v1/messages', method='DELETE')); print('bandeja vacia')"
```

Mailpit no guarda los emails en disco: **al reiniciar Docker o el contenedor, la bandeja queda vacía**. Si "leer el último" da `HTTP Error 404`, es porque no hay ningún email.

Los links de los emails vencen: el de verificación a las 24 horas y el de restablecimiento a los 30 minutos (y solo sirve el último pedido). Si venció, pedí otro desde la app ("Reenviar email de verificación" en el login, o "Olvidé mi contraseña").

**¿Llegó o no llegó?** Si un email no aparece en la bandeja, mirá los logs de auth: los envíos fallidos quedan registrados.

```bash
docker compose logs auth | grep "no se pudo enviar"
```

**Si ya tenías un `.env`** de antes, agregale las variables nuevas de `.env.example`: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_TLS`, `EMAIL_FROM` y `FRONTEND_URL` (con los valores de ejemplo funciona con Mailpit).

**Recibir los emails de verdad (opcional).** Mailpit es un buzón de pruebas: los emails existen, pero no llegan a la casilla real del destinatario. Si querés que lleguen (por ejemplo, para la defensa), apuntá auth a un SMTP real **solo en tu `.env`**, sin tocar código ni el compose. Con Gmail:

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_TLS=true
SMTP_USER=tu-cuenta@gmail.com
SMTP_PASSWORD=contraseña de aplicación de Google (no tu contraseña normal)
EMAIL_FROM=tu-cuenta@gmail.com
```

La contraseña de aplicación se genera en tu cuenta de Google (Seguridad > Contraseñas de aplicaciones) y requiere la verificación en dos pasos. Después: `docker compose up -d auth`. Para volver a Mailpit, restaurá `SMTP_HOST=mailpit`, `SMTP_PORT=1025` y `SMTP_TLS=false`. Ojo: con SMTP real los emails salen de verdad, así que probá con direcciones propias. Gmail limita los envíos diarios.

**Producción:** no se usa Mailpit. Se cambian las variables `SMTP_*` por las de un proveedor (por ejemplo `SMTP_HOST=smtp.sendgrid.net`, `SMTP_PORT=587`, `SMTP_TLS=true`, usuario y contraseña) y `FRONTEND_URL` por la URL pública. No hay que tocar código.

## Bases de datos y migraciones

- Al crear el volumen de PostgreSQL por primera vez, `docker/postgres/01-init-databases.sh` crea `auth_db`, `eventos_db`, `ventas_db`, `gateway_db` y `descubrimiento_db`, cada una con su usuario. Cada usuario **solo puede conectarse a su propia base**. El script no crea tablas.
- `descubrimiento_db` guarda las señales de cada cliente para «Para vos»: qué eventos vio (una fila por evento, con cuántas veces y la última), los filtros de sus búsquedas (nunca el texto), sus compras y devoluciones (copiadas del feed interno de `ventas`) y cuándo borró su historial. Es lo único de `descubrimiento` que no se puede reconstruir: el índice de Weaviate sí.
- Las bases de test (`*_db_test`) salen del mismo script con `DB_SUFFIX=_test`, tanto en `docker-compose.test.yml` como en el CI.
- Las tablas las crean las **migraciones Alembic** de cada servicio, que se aplican solas cada vez que el servicio arranca (`alembic upgrade head`). Nunca se modifica el esquema a mano.
- Para agregar una migración en un servicio:

  ```bash
  docker compose exec ventas alembic revision --autogenerate -m "descripcion"
  ```

> **Importante:** el contenedor corre el script de inicialización **solo con el volumen vacío**. Si ya tenías el volumen de antes de que existiera `descubrimiento_db` (o de cualquier base nueva), agregá la variable nueva al `.env` (`DESCUBRIMIENTO_DB_PASSWORD`, ver `.env.example`) y corré el script a mano una vez:
>
> ```bash
> docker compose up -d postgres
> docker compose exec postgres bash /docker-entrypoint-initdb.d/01-init-databases.sh
> docker compose up -d
> ```
>
> El script es idempotente: crea solo los usuarios y bases que faltan, y no toca los existentes, sus datos ni sus contraseñas. Hasta que se corra, `descubrimiento` no arranca (sus migraciones no encuentran la base).

## Tests

Los tests **nunca** usan la base de desarrollo: corren contra un PostgreSQL y un Redis propios, en memoria, definidos en `docker-compose.test.yml` (puertos 5433 y 6380 para no chocar con el entorno de desarrollo, y Weaviate en 8081 y 50052 para los tests de `descubrimiento`, que usan la base 2 de Redis). La configuración de tests aborta si la base no termina en `_test`.

### Backend (pytest)

```bash
# 1. Levantar la infraestructura de test (una vez)
docker compose -f docker-compose.test.yml up -d --wait

# 2. Entorno de Python (una vez)
python -m venv .venv
.venv/Scripts/pip install -r services/auth/requirements-dev.txt   # Windows
# .venv/bin/pip install -r services/auth/requirements-dev.txt     # Linux/macOS

# 3. Correr los tests de un servicio desde su carpeta
cd services/auth
../../.venv/Scripts/python -m pytest
```

Cada servicio (`services/auth`, `services/eventos`, `services/ventas`, `services/descubrimiento`, `services/embeddings`, `gateway`) tiene su propio `requirements-dev.txt` y su carpeta `tests/`.

- Cada test corre dentro de una transacción que se revierte al terminar, así arranca con la base limpia. En el gateway, que es async, las tablas se vacían después de cada test.
- Los tests de concurrencia (`@pytest.mark.concurrencia`) usan conexiones reales en paralelo y limpian las tablas al final.
- Para apuntar a otra base de test: `TEST_DATABASE_URL=...` (tiene que terminar en `_test`).
- Los tests de `descubrimiento` no usan modelos reales: el embedder y el LLM son falsos (o respuestas grabadas), así que corren sin GPU, sin red y sin claves.

Para bajar la infraestructura de test (se descarta todo): `docker compose -f docker-compose.test.yml down`.

### Frontend (Vitest)

```bash
cd frontend
npm install
npm test
```

Los tests del frontend simulan la API con MSW, así que no necesitan el backend.

### CI

Cada pull request corre los tests de backend y frontend en GitHub Actions y tiene que estar en verde para mergear. Detalle de los workflows en [CONTRIBUTE.md](CONTRIBUTE.md#ci).

## Marca y mockups

La ticketera se llama **Tik-quet**. Todo lo visual está en `docs/`:

- [`docs/marca/`](docs/marca/): [manual de marca](docs/marca/manual-de-marca-tik-quet.pdf) (logo, colores, tipografía y aplicaciones) y los SVG del logo.
- [`docs/mockups/`](docs/mockups/): prototipo navegable de todas las pantallas por rol, en escritorio y celular, y el [PDF de mockups](docs/mockups/mockups-tik-quet.pdf). Se abre con `docs/mockups/index.html`. Cómo verlo y regenerarlo, en su [README](docs/mockups/README.md).

Los mockups son documentación de diseño: el frontend todavía no tiene la marca aplicada.

## Flujo de trabajo

Ramas, PR, ciclo de OpenSpec, tests exigidos, CI y convención de commits: ver [CONTRIBUTE.md](CONTRIBUTE.md).
