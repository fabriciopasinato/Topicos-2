# Arquitectura de Tik-quet

> Documento vivo con la arquitectura **tal como está hoy**. Cada change de OpenSpec que modifica la arquitectura lo actualiza en el mismo PR. El historial de cómo se llegó hasta acá está en [`bitacora.md`](bitacora.md).

Estado: Etapa I completa, con devoluciones ya incorporadas. Changes archivados: `etapa-1-core`, `auth-cuentas-y-perfil`, `eventos-catalogo-ampliado`, `auth-correcciones-review`, `auth-perfil-parcial-y-cartelera`, `ventas-devoluciones` y `mockups-pantallas`.

## 1. Vista general

```mermaid
flowchart LR
    nav["Navegador"]

    subgraph red["Red interna de Compose: ticketera_net"]
        frontend["frontend<br/>nginx + React estático<br/>host:3000"]
        gateway["gateway :8000<br/>FastAPI async"]
        auth["auth :8001"]
        eventos["eventos :8002"]
        cron["eventos-cron<br/>misma imagen que eventos"]
        ventas["ventas :8003"]
        redis[("redis :6379<br/>rate_limit:* y revocado:*")]
        mailpit["mailpit<br/>SMTP de desarrollo :1025"]
        postgres[("postgres :5432<br/>auth_db, eventos_db,<br/>ventas_db, gateway_db")]
    end

    nav -->|"descarga la SPA"| frontend
    nav -->|"HTTP /api/*"| gateway

    gateway -->|"proxy /api/auth"| auth
    gateway -->|"proxy /api/eventos"| eventos
    gateway -->|"proxy /api/ventas"| ventas
    gateway -->|"INCR y GET revocado"| redis
    gateway -->|"bitácora"| postgres

    auth -->|"SET revocado"| redis
    auth -->|"auth_db"| postgres
    auth -.->|"emails en segundo plano"| mailpit

    eventos -->|"publicar y primer envío de cambios"| ventas
    eventos -->|"eventos_db"| postgres
    cron -->|"lee el outbox"| postgres
    cron -.->|"reintento del outbox"| ventas

    ventas -->|"ventas_db"| postgres

    classDef expuesto stroke:#c0392b,stroke-width:3px
    class frontend,gateway expuesto
```

**Leyenda**

- Borde rojo grueso: contenedor que publica un puerto al host. Solo son `frontend` (`FRONTEND_PORT`, 3000 por defecto) y `gateway` (`GATEWAY_PORT`, 8000). El resto solo es alcanzable por nombre dentro de `ticketera_net`.
- Flecha sólida: llamada sincrónica (HTTP, o TCP a Redis o PostgreSQL). Quien llama espera la respuesta.
- Flecha punteada: trabajo diferido. Los emails se envían después de responder, y `eventos-cron` reintenta las operaciones pendientes del outbox.
- El navegador descarga el estático del `frontend` y después llama **directo al gateway**: la URL del gateway queda embebida en el bundle al compilar (`VITE_API_URL`). El nginx del frontend no hace proxy de `/api`.

Arranque (por `depends_on: condition: service_healthy`): `postgres`, `redis` y `mailpit`; después `auth`, `eventos` y `ventas`; después `gateway` y `eventos-cron`; al final `frontend`. Los microservicios no se esperan entre sí. `eventos-cron` espera solo a `eventos`, que es quien aplica las migraciones de `eventos_db`.

## 2. Servicios y responsabilidades

| Servicio | Qué hace | Datos de los que es dueño | Base | Endpoints principales |
|---|---|---|---|---|
| **frontend** | SPA React servida como estático por nginx | Ninguno | - | Rutas del cliente, `/owner/*` y `/admin/*` |
| **gateway** | Único punto de entrada del backend. Aplica rate limit, valida el JWT y la revocación, reenvía a los servicios y escribe la bitácora | Bitácora de solicitudes | `gateway_db` (`bitacora`) | `/api/{auth,eventos,ventas}/*` (proxy) y `/health` |
| **auth** | Cuentas, roles, login, tokens, verificación de email, recuperación de contraseña, bloqueo y administración de cuentas | Usuarios, refresh tokens y tokens de un solo uso | `auth_db` (`users`, `refresh_tokens`, `tokens_cuenta`) | Registro y verificación, login y refresh, recuperación, `/auth/perfil*`, `/auth/admin/usuarios*` y `/auth/event-owners` |
| **eventos** | Catálogo: qué se vende. Eventos, recintos, sectores, zonas, asientos, precios, clasificación y ciclo de vida | Definición de los eventos y outbox hacia ventas | `eventos_db` (`eventos`, `recintos`, `sectores`, `zonas`, `asientos`, `tipos_evento`, `organizadores`, `participantes`, `evento_participantes`, `operaciones_ventas`) | Cartelera y detalle (públicos), tipos y recintos, `/eventos/mios`, CRUD de eventos y zonas, y `/publicar`, `/cancelar` y `/reprogramar` |
| **eventos-cron** | Bucle que reenvía a ventas las operaciones pendientes del outbox | Ninguno propio: usa `eventos_db` con las credenciales de eventos | `eventos_db` | No expone HTTP. Healthcheck por archivo de latido |
| **ventas** | Única fuente de verdad de qué está disponible, reservado o vendido. Reservas, pago simulado, historial y devoluciones | Tickets, reservas, órdenes, claves de idempotencia, devoluciones y copia del estado del evento | `ventas_db` (`inventario_eventos`, `tickets`, `reservas`, `ordenes`, `orden_items`, `idempotency_keys`, `devoluciones`) | Disponibilidad (pública), `/ventas/reservas*` (reservar, ver, pagar y cancelar), `/ventas/compras`, `/ventas/devoluciones*`, y los internos `/internal/inventario` e `/internal/eventos/{id}` |
| **postgres** | PostgreSQL 16, con una base y un usuario por servicio. Cada usuario solo puede conectarse a su base | - | - | - |
| **redis** | Redis 7 con AOF. Contadores del rate limit y marcas de revocación | - | - | - |
| **mailpit** | SMTP solo para desarrollo: recibe los emails y no los entrega | - | - | Bandeja en `mailpit:8025`, solo desde la red interna |

Cada servicio con base aplica sus migraciones Alembic al arrancar (`alembic upgrade head` en `entrypoint.sh`) y después levanta uvicorn. El esquema solo cambia por migraciones. Los servicios reciben la identidad del usuario en `X-User-Id` y `X-User-Role`, y autorizan por rol con `requiere_rol(...)`.

## 3. Comunicación entre servicios

**Regla:** cada servicio lee y escribe solo su base. Para datos de otro servicio se usa su API. Ventas nunca consulta a eventos ni a auth: lo que necesita del evento (fecha de inicio y cancelación) le llega replicado en `inventario_eventos`. Redis es infraestructura compartida, con un contrato explícito sobre la clave `revocado:*`: auth es el único que la escribe y el gateway, el único que la lee.

Hoy no hay colas: toda comunicación es HTTP o TCP. Lo asíncrono se resuelve con el outbox de eventos y con `BackgroundTasks` en auth.

| Origen → destino | Tipo | Cuándo | Si el destino falla |
|---|---|---|---|
| navegador → gateway | Sync HTTP | Toda interacción | El frontend muestra el error |
| gateway → auth / eventos / ventas | Sync HTTP (proxy `httpx`, timeout 5 s) | Cada request a `/api/*` | 503 `el servicio '<x>' no esta disponible`. Los demás servicios siguen |
| gateway → redis | Sync TCP (timeouts de 1 s) | Cada request: rate limit, y revocación si trae token | **Fail-open**: deja pasar y escribe un warning en stdout. `/health` del gateway pasa a 503 |
| gateway → postgres (`gateway_db`) | Sync TCP | Cada request: bitácora | **Fail-open**: el registro sale como JSON por stdout y la respuesta se devuelve igual |
| auth → redis | Sync TCP | Al bloquear una cuenta o cambiar o restablecer la contraseña | La operación se completa igual (los refresh tokens ya se revocaron en la base). El access token viejo vive hasta su vencimiento |
| auth → mailpit / SMTP | Diferido (`BackgroundTasks`, después de responder) | Verificación, recuperación, bloqueo | Se loguea el error. El usuario puede pedir un reenvío |
| eventos → ventas `POST /internal/inventario` | Sync HTTP (timeout 2 s) | Al publicar | El evento sigue en borrador y se responde 503. El owner reintenta a mano: ventas es idempotente por contenido |
| eventos → ventas `PUT /internal/eventos/{id}` | Sync HTTP, después de guardar la operación en el outbox | Al cancelar o reprogramar un evento publicado | La operación queda `pendiente` y se responde 202. La reintenta `eventos-cron` |
| eventos-cron → ventas `PUT /internal/eventos/{id}` | Reintento periódico (cada 5 s, backoff de hasta 60 s) | Mientras haya operaciones pendientes | Posterga la operación. Si ventas no responde, corta el ciclo |
| ventas → eventos / auth | Ninguna | - | - |

Consecuencias:

- **Auth caído:** los usuarios ya logueados siguen operando, porque el gateway valida el JWT sin llamar a auth. Fallan el login, el refresh y el perfil.
- **Eventos caído:** se puede seguir comprando, porque ventas tiene su propio inventario. Fallan la cartelera y la gestión de eventos.
- **Ventas caído:** no se compra. Publicar responde 503, y cancelar o reprogramar quedan pendientes (202) hasta que vuelva.
- **Consistencia eventual:** una cancelación o reprogramación pendiente todavía no se aplica en ninguno de los dos lados. Eventos conserva el estado anterior hasta que ventas confirma, y mientras tanto ventas puede seguir vendiendo. Las operaciones llevan un número de versión, así que un reenvío duplicado o desordenado no tiene efecto.

## 4. Flujos principales

Los diagramas muestran qué servicio habla con cuál y qué resultados puede haber. El mecanismo técnico se nombra debajo de cada uno, y el detalle (SQL, locks, migraciones) está en el `design.md` enlazado.

### 4.1 Login y sesión

```mermaid
sequenceDiagram
    participant N as Navegador
    participant G as Gateway
    participant R as Redis
    participant A as Auth

    N->>G: Login con email y contraseña
    G->>R: Controla el rate limit por IP
    G->>A: reenvía
    A-->>N: access token y refresh token

    N->>G: Pedido con el access token
    G->>G: Valida el token sin llamar a auth
    G->>R: ¿La sesión fue revocada?
    alt revocada
        G-->>N: 401
    else vigente
        G->>A: reenvía con la identidad del usuario
        A-->>N: respuesta
    end

    Note over A,R: Al cambiar o restablecer la contraseña, o al bloquear la cuenta
    A->>R: Marca las sesiones del usuario como revocadas
```

El gateway valida el JWT por su cuenta, así que los usuarios logueados siguen operando aunque auth esté caído. Para cortar sesiones al instante, auth deja una marca en Redis que el gateway consulta en cada pedido. El refresh token es de un solo uso y se rota en cada renovación. Detalle: [design de la Etapa I §9](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md) y [design de auth-cuentas-y-perfil §8](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md).

### 4.2 Compra de tickets numerados y por zona

```mermaid
sequenceDiagram
    participant C as Cliente
    participant G as Gateway
    participant V as Ventas

    C->>G: Ver disponibilidad del evento
    G->>V: reenvía
    V-->>C: zonas y asientos libres

    C->>G: Reservar asientos, con clave de idempotencia
    G->>V: reenvía con la identidad del cliente
    alt reintento con la misma clave
        V-->>C: la misma reserva de antes
    else algún asiento ya no está libre, o el evento cerró la venta
        V-->>C: 409, no se reserva nada
    else todos libres
        V-->>C: reserva confirmada, vence en N minutos
    end

    C->>G: Pagar la reserva
    G->>V: reenvía
    alt la reserva venció
        V-->>C: 409
    else
        V-->>C: orden de compra
    end
```

**Por qué un ticket no se vende dos veces:** cada entrada (cada asiento numerado y cada lugar de una zona general) es una fila, y se reserva con un update condicional dentro de una transacción. Si dos clientes compiten por el mismo asiento, uno gana y el otro recibe 409; la reserva es de todo o nada. La clave de idempotencia hace que un reintento no genere una segunda reserva, y una reserva vencida se libera sola, sin un proceso aparte. Detalle: [design de la Etapa I §10-11](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md).

### 4.3 Devolución

```mermaid
sequenceDiagram
    participant C as Cliente
    participant Ad as Administrador
    participant G as Gateway
    participant V as Ventas

    C->>G: Pedir la devolución de un ticket comprado
    G->>V: reenvía
    alt el evento ya empezó y no fue cancelado
        V-->>C: 409
    else ya hay una solicitud activa para ese ticket
        V-->>C: 409
    else
        V-->>C: solicitud pendiente
    end

    Ad->>G: Ver solicitudes pendientes
    G->>V: reenvía
    Ad->>G: Aprobar o rechazar
    G->>V: reenvía
    alt aprobar
        V-->>Ad: aprobada, el asiento o el lugar vuelve a estar disponible
    else rechazar
        V-->>Ad: rechazada, el ticket sigue vendido
    end
```

La base impide dos solicitudes activas del mismo ticket, y dos administradores no pueden resolver la misma solicitud dos veces. Un ticket liberado de un evento cancelado no se revende. El pago es simulado: no hay movimiento de dinero. Detalle: [design de ventas-devoluciones](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md).

### 4.4 Sincronización de eventos hacia ventas

Eventos define qué se vende y ventas es quien vende, así que cada cambio de un evento publicado tiene que llegar a ventas. Hay dos caminos.

**Publicación:** llamada directa. Si ventas no responde, el evento sigue en borrador y el owner reintenta.

```mermaid
sequenceDiagram
    participant O as Owner
    participant E as Eventos
    participant V as Ventas

    O->>E: Publicar el evento
    E->>V: Envía el inventario: zonas, asientos, precios y fecha
    alt ventas lo recibe
        V-->>E: OK
        E-->>O: evento publicado
    else ya hay reservas y el inventario es distinto
        V-->>E: 409
        E-->>O: 409, sigue en borrador
    else ventas no responde
        E-->>O: 503, sigue en borrador
    end
```

**Cancelación o reprogramación:** se guarda primero y se reintenta hasta que ventas confirme (patrón outbox).

```mermaid
sequenceDiagram
    participant O as Owner
    participant E as Eventos
    participant CR as eventos-cron
    participant V as Ventas

    O->>E: Cancelar o reprogramar
    E->>E: Guarda la operación como pendiente
    E->>V: Avisa el cambio
    alt ventas confirma
        E-->>O: aplicado
    else ventas no responde
        E-->>O: 202, queda pendiente
        loop hasta que ventas confirme
            CR->>V: Reintenta el aviso
        end
    end
```

Como la operación se guarda antes de avisar, ni una caída de ventas ni un reinicio de eventos la pierden. Cada operación lleva un número de versión, así que un aviso duplicado o que llega desordenado no tiene efecto. Mientras tanto, los dos servicios pueden estar un rato desfasados (consistencia eventual). Detalle: [design de eventos-catalogo-ampliado §5-6](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md).

## 5. Requisitos transversales

**Bitácora con medición de tiempos.** Un único middleware del gateway (`gateway/app/pipeline.py`) aplica a cada request, en este orden:

1. inicia el timer (`perf_counter`) y toma la IP de `request.client.host`;
2. descarta los `X-User-Id` y `X-User-Role` que mande el cliente;
3. aplica el rate limit, que puede cortar con 429;
4. valida el JWT y la revocación, que puede cortar con 401;
5. reenvía al servicio;
6. registra el resultado en `gateway_db.bitacora` (ip, método, ruta, user_id, status y duracion_ms);
7. devuelve la respuesta.

El registro se escribe **antes** de responder, con un tiempo máximo de 500 ms (`asyncio.wait_for` y `statement_timeout`). Si falla, sale como JSON por stdout. Así se registran también los 401, los 429 y los 503. Quedan afuera `/health` y los preflight `OPTIONS`, que responde la capa de CORS: CORS es la capa más externa para que los 401 y 429 del propio gateway lleguen al navegador con sus headers.

**Rate limit en Redis.** Es una ventana fija de 60 s por IP y por grupo, con la clave `rate_limit:<grupo>:<ip>:<minuto>`, `INCR` y `EXPIREAT` al final de la ventana. Al superar el límite responde 429 con `Retry-After` igual a los segundos que faltan para terminar la ventana. Se aplica antes de validar el token y de llamar a cualquier servicio.

| Grupo | Rutas | Límite por defecto | Variable |
|---|---|---|---|
| auth | `POST` de login, registro, refresh, verificación, reenvío, olvidé y restablecer contraseña | 10/min | `RATE_LIMIT_AUTH` |
| compra | `POST` y `DELETE` bajo `/api/ventas/reservas` (reservar, pagar y cancelar) | 20/min | `RATE_LIMIT_COMPRA` |
| general | Todo lo demás | 100/min | `RATE_LIMIT_GENERAL` |

Si Redis no responde, el gateway deja pasar (fail-open). Como los contadores viven en Redis, varias réplicas del gateway comparten el conteo.

**Autenticación en el gateway.** El gateway valida el JWT HS256 localmente con `JWT_SECRET`, que comparte con auth, y exige `exp`, `sub` y `rol`. Después consulta `revocado:<sub>` en Redis. Son públicas, sin token: los 7 `POST` de auth listados arriba, todo `GET /api/eventos*` y `GET /api/ventas/eventos/{id}/disponibilidad`. El resto de `/api/*` exige un token válido. Un token inválido responde 401 aunque la ruta sea pública. Al reenviar, el gateway quita `Authorization` y agrega `X-User-Id` y `X-User-Role`. Solo reenvía los prefijos `auth`, `eventos` y `ventas` (cualquier otro responde 404), y las rutas `/internal/*` de ventas quedan fuera de esos prefijos. El gateway no guarda estado propio: con JWT, Redis y la bitácora en la base, puede correr en varias réplicas.

**Healthchecks y `restart`.** Todos los contenedores tienen `restart: unless-stopped` y un healthcheck que se consulta cada 5 s, con 10 reintentos.

| Contenedor | Healthcheck |
|---|---|
| auth, eventos, ventas | `GET /health`: `SELECT 1` contra su base, 503 si falla |
| gateway | `GET /health`: `gateway_db` y `PING` a Redis |
| eventos-cron | `python -m app.cron --salud`: el archivo de latido tiene que tener menos de 3 intervalos de antigüedad. Un bucle colgado queda unhealthy |
| postgres / redis / mailpit / frontend | `pg_isready` / `redis-cli ping` / `mailpit readyz` / `wget` al estático |

Los motores de SQLAlchemy usan `pool_pre_ping=True`, así que los servicios se recuperan solos de un reinicio de PostgreSQL. `eventos-cron` corre con `init: true` para responder a `docker stop`.

## 6. Decisiones de arquitectura

Rutas abreviadas: `EI` = `../openspec/changes/archive/2026-11-09-etapa-1-core/design.md`.

- **Una sola red, puertos solo en frontend y gateway**: el aislamiento lo da no publicar puertos, no la cantidad de redes. [EI §1](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Un PostgreSQL con una base y un usuario por servicio**: aísla las credenciales sin multiplicar la RAM. Los schemas compartidos se descartaron por ser fáciles de romper. [EI §2](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Migraciones Alembic al arrancar cada servicio**: `upgrade head` es idempotente, y alcanza con reiniciar el servicio para tomar una migración nueva. [EI §3](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Validación local del JWT en el gateway**: el sistema sigue funcionando con auth caído y el gateway queda stateless. [EI §5-6](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Rate limit con ventana fija en Redis, fail-open**: se comparte entre réplicas y su `Retry-After` es exacto. Ante una caída de Redis, se prioriza la disponibilidad. [EI §7](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Bitácora síncrona en `gateway_db`, con timeout y fail-open**: cumple "registra y después responde" sin archivos locales que rompan el stateless. [EI §8](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Refresh token opaco y rotativo, guardado como hash**: se puede invalidar, y la rotación atómica evita el doble uso. [EI §9](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Eventos define, ventas vende**: la regla de no sobreventa vive en una sola base, sin transacciones distribuidas, y ventas no depende de eventos para vender. [EI §10](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Un ticket por entrada, también en las zonas generales**: el mismo mecanismo de reserva y vencimiento sirve para todas las zonas. [EI §10](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **UPDATE condicional, `SKIP LOCKED` y vencimiento perezoso**: no hay sobreventa ni hace falta un worker que libere reservas, y el ticket se libera en el instante exacto. [EI §11](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md)
- **Revocación inmediata con `revocado:<id>` en Redis**: corta los access tokens viejos sin que el gateway consulte a auth. [auth-cuentas-y-perfil §8](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md)
- **El instante de revocación se toma antes de emitir el token nuevo**: el par que entrega el cambio de contraseña no nace revocado. [auth-correcciones-review §3](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md)
- **Emails en segundo plano y Mailpit sin puertos**: un SMTP lento no frena el registro, y la bandeja con links de restablecimiento no queda expuesta. [auth-cuentas-y-perfil §6-7](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md)
- **CORS como capa más externa del gateway**: así los 401 y 429 del pipeline llegan al navegador con sus headers. [auth-cuentas-y-perfil §10](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md)
- **`finalizado` calculado y reloj de PostgreSQL en los dos servicios**: no hace falta un job, y eventos y ventas coinciden en cuándo empieza un evento. [eventos-catalogo-ampliado §4](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md)
- **Outbox con versión para cancelar y reprogramar**: entrega al menos una vez, tolera el desorden y deja el envío listo para pasar a una cola. [eventos-catalogo-ampliado §5](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md)
- **`eventos-cron` como proceso aparte, con latido**: no corre una vez por réplica de la API, `SKIP LOCKED` permite varias instancias, y un bucle colgado queda unhealthy. [eventos-catalogo-ampliado §6](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md)
- **Ventas replica la fecha y la cancelación, y cierra la venta con `FOR SHARE`**: no vende después de una cancelación confirmada ni del inicio, sin llamar a eventos. [eventos-catalogo-ampliado §7](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md)
- **Devoluciones por `orden_item_id` con índice único parcial**: conserva el historial aunque el ticket se revenda, y la base impide solicitudes activas duplicadas. [ventas-devoluciones §1-2](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md)
- **Las devoluciones se resuelven solo con datos de ventas**: sin acoplar ventas a eventos ni a auth. El costo es que el admin ve ids y no nombres. [ventas-devoluciones §6](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md)

## 7. Evolución prevista

Lo que sigue sale de `openspec/config.yaml`. Todo lo marcado **a definir** no tiene un change ni un design todavía.

**Etapa II: sistema de recomendación y cache.**

- Recomendaciones según las preferencias del cliente. El catálogo ya guarda tipo, organizador y participantes pensando en esto. En qué servicio viven, con qué datos y con qué algoritmo: **a definir**.
- Redis pasa a usarse también como cache (definido en `config.yaml`). Qué se cachea, con qué TTL y cómo se invalida: **a definir**.

**Etapa III: colas, búsqueda, balanceo y carga.**

- **RabbitMQ** en un contenedor propio y **workers** en contenedores separados que consumen colas (definido en `config.yaml`). Qué mensajes y qué colas: **a definir**. Los designs mencionan como candidatos que el outbox de eventos publique en la cola en lugar de llamar por HTTP, el aviso de publicación de eventos a ventas, la bitácora y los emails con reintentos.
- **Colas de venta.** Cómo se encolan las compras y cómo convive eso con las garantías actuales de `ventas_db`: **a definir**.
- **Búsqueda avanzada** por tipo, organizador, participante y fecha. El modelo ya tiene esos datos indexados. La tecnología y el ranking: **a definir**.
- **nginx como balanceador** frente a varias réplicas del gateway (`docker compose --scale gateway=N`). nginx pasa a ser el componente que publica el puerto del backend, saca de rotación las instancias caídas y reintenta en otra. El gateway va a tomar la IP real de `X-Forwarded-For` **solo** si la petición viene de nginx, para que no se pueda evadir el rate limit. El balanceador es un punto único de falla aceptado para el TP. Cómo se resolvería en producción (nginx redundante) se documenta en ese design. Configuración concreta: **a definir**.
- **Stress test**, incluyendo la caída de una instancia del gateway bajo carga. Herramienta y escenarios: **a definir**. Si muestra contención en la bitácora, el design de la Etapa I deja dos salidas: mover `gateway_db` a otro PostgreSQL o pasar la bitácora a una cola.
- Las **devoluciones**, que `config.yaml` ubica en la Etapa III, ya están implementadas (sección 4.3).
