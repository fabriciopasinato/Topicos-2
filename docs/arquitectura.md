# Arquitectura de Tik-quet

> Documento vivo con la arquitectura **tal como está hoy**. Cada change de OpenSpec que modifica la arquitectura lo actualiza en el mismo PR. El historial de cómo se llegó hasta acá está en [`bitacora.md`](bitacora.md).

Estado: Etapa I completa, con devoluciones ya incorporadas, y la Etapa II (búsqueda en lenguaje natural, eventos relacionados, cache y recomendaciones «Para vos») en los changes `descubrimiento-busqueda-y-relacionados` y `para-vos-recomendaciones`, que van en el mismo PR. Changes archivados: `etapa-1-core`, `auth-cuentas-y-perfil`, `eventos-catalogo-ampliado`, `auth-correcciones-review`, `auth-perfil-parcial-y-cartelera`, `ventas-devoluciones` y `mockups-pantallas`.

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
        redis[("redis :6379<br/>rate_limit:*, revocado:* y desc:*")]
        desc["descubrimiento :8004<br/>búsqueda, relacionados, «Para vos»<br/>e hilo de sincronización"]
        weaviate[("weaviate :8080 / gRPC :50051<br/>índice vectorial")]
        emb["embeddings :8080<br/>MiniLM multilingüe"]
        llm["llm :8080<br/>llama.cpp + Qwen2.5-3B<br/>perfil llm-local"]
        mailpit["mailpit<br/>SMTP de desarrollo :1025"]
        postgres[("postgres :5432<br/>auth_db, eventos_db, ventas_db,<br/>gateway_db, descubrimiento_db")]
    end

    nav -->|"descarga la SPA"| frontend
    nav -->|"HTTP /api/*"| gateway

    gateway -->|"proxy /api/auth"| auth
    gateway -->|"proxy /api/eventos"| eventos
    gateway -->|"proxy /api/ventas"| ventas
    gateway -->|"proxy /api/descubrimiento"| desc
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

    desc -.->|"feed /internal/indice cada 10 s"| eventos
    desc -.->|"feeds /internal/estado-venta y /internal/compras cada 10 s"| ventas
    desc -->|"descubrimiento_db: señales de clientes"| postgres
    desc -->|"híbrida y near_object"| weaviate
    desc -->|"vector de la consulta"| emb
    desc -->|"interpretar (opcional)"| llm
    desc -->|"cache y cursores"| redis

    classDef expuesto stroke:#c0392b,stroke-width:3px
    class frontend,gateway expuesto
```

**Leyenda**

- Borde rojo grueso: contenedor que publica un puerto al host. Solo son `frontend` (`FRONTEND_PORT`, 3000 por defecto) y `gateway` (`GATEWAY_PORT`, 8000). El resto solo es alcanzable por nombre dentro de `ticketera_net`.
- Flecha sólida: llamada sincrónica (HTTP, o TCP a Redis o PostgreSQL). Quien llama espera la respuesta.
- Flecha punteada: trabajo diferido. Los emails se envían después de responder, `eventos-cron` reintenta las operaciones pendientes del outbox y `descubrimiento` lee los feeds de cambios en segundo plano.
- `llm` solo existe con el perfil `llm-local`. Con `LLM_PROVEEDOR=anthropic` u `openai`, `descubrimiento` llama al proveedor en la nube; con `ninguno`, interpreta por diccionario.
- El navegador descarga el estático del `frontend` y después llama **directo al gateway**: la URL del gateway queda embebida en el bundle al compilar (`VITE_API_URL`). El nginx del frontend no hace proxy de `/api`.

Arranque (por `depends_on: condition: service_healthy`): `postgres`, `redis` y `mailpit`; después `auth`, `eventos` y `ventas`; después `gateway` y `eventos-cron`; al final `frontend`. En paralelo, `descubrimiento` espera a `postgres` (aplica las migraciones de `descubrimiento_db` al arrancar), `redis`, `weaviate`, `embeddings` y, si el perfil está activo, a `llm`. El gateway no espera a `descubrimiento`: mientras no está, la búsqueda responde 503 y el resto funciona. Los microservicios no se esperan entre sí. `eventos-cron` espera solo a `eventos`, que es quien aplica las migraciones de `eventos_db`.

## 2. Servicios y responsabilidades

| Servicio | Qué hace | Datos de los que es dueño | Base | Endpoints principales |
|---|---|---|---|---|
| **frontend** | SPA React servida como estático por nginx | Ninguno | - | Rutas del cliente, `/owner/*` y `/admin/*` |
| **gateway** | Único punto de entrada del backend. Aplica rate limit, valida el JWT y la revocación, reenvía a los servicios y escribe la bitácora | Bitácora de solicitudes | `gateway_db` (`bitacora`) | `/api/{auth,eventos,ventas}/*` (proxy) y `/health` |
| **auth** | Cuentas, roles, login, tokens, verificación de email, recuperación de contraseña, bloqueo y administración de cuentas | Usuarios, refresh tokens y tokens de un solo uso | `auth_db` (`users`, `refresh_tokens`, `tokens_cuenta`) | Registro y verificación, login y refresh, recuperación, `/auth/perfil*`, `/auth/admin/usuarios*` y `/auth/event-owners` |
| **eventos** | Catálogo: qué se vende. Eventos, recintos (con localidad y provincia), sectores, zonas, asientos, precios, clasificación (categoría y géneros) y ciclo de vida | Definición de los eventos y outbox hacia ventas | `eventos_db` (`eventos`, `recintos`, `sectores`, `zonas`, `asientos`, `tipos_evento`, `organizadores`, `participantes`, `evento_participantes`, `operaciones_ventas`, `generos`, `genero_tipos`, `evento_generos`) | Cartelera y detalle (públicos), tipos, géneros y recintos, el feed interno `/internal/indice`, `/eventos/mios`, CRUD de eventos y zonas, y `/publicar`, `/cancelar` y `/reprogramar` |
| **eventos-cron** | Bucle que reenvía a ventas las operaciones pendientes del outbox | Ninguno propio: usa `eventos_db` con las credenciales de eventos | `eventos_db` | No expone HTTP. Healthcheck por archivo de latido |
| **ventas** | Única fuente de verdad de qué está disponible, reservado o vendido. Reservas, pago simulado, historial y devoluciones | Tickets, reservas, órdenes (con el secreto de cada ítem comprado para su QR), claves de idempotencia, devoluciones y copia del estado del evento | `ventas_db` (`inventario_eventos`, `tickets`, `reservas`, `ordenes`, `orden_items`, `idempotency_keys`, `devoluciones`) | Disponibilidad (pública), `/ventas/reservas*` (reservar, ver, pagar y cancelar), `/ventas/compras`, `/ventas/compras/qr` (códigos de acceso rotativos), `/ventas/devoluciones*`, y los internos `/internal/inventario`, `/internal/eventos/{id}` y `/internal/estado-venta` |
| **descubrimiento** | Búsqueda en lenguaje natural, eventos relacionados y recomendaciones «Para vos». Interpreta la consulta (LLM o diccionario), busca en el índice, mantiene el índice al día leyendo los feeds de eventos y ventas, y guarda las señales de cada cliente (vistas, filtros de búsqueda y compras) | Las señales de los clientes. El índice es derivado: se reconstruye con `python -m app.reindexar` | `descubrimiento_db` (`vistas`, `busquedas`, `compras`, `historial_borrado`), Weaviate (colección `Evento`) y Redis (`desc:*`) | `GET /descubrimiento/buscar`, `GET /descubrimiento/eventos/{id}/relacionados` (públicos); `GET /descubrimiento/para-vos`, `POST /descubrimiento/vistas`, `GET` y `DELETE /descubrimiento/historial` (con sesión); `/health` |
| **weaviate** | Base vectorial, sin módulos: los vectores los pone `descubrimiento` | - | Volumen `weaviate_datos` | Solo red interna |
| **embeddings** | Imagen propia (fastembed) con paraphrase-multilingual-MiniLM-L12-v2: texto → vector de 384 dimensiones | - | - | `POST /vectors`, solo red interna |
| **llm** | `llama-server` con Qwen2.5-3B (perfil `llm-local`). Solo llena un esquema cerrado de filtros | - | Volumen `llm_modelos` (el modelo) | API compatible con OpenAI, solo red interna |
| **postgres** | PostgreSQL 16, con una base y un usuario por servicio. Cada usuario solo puede conectarse a su base | - | - | - |
| **redis** | Redis 7 con AOF. Contadores del rate limit y marcas de revocación | - | - | - |
| **mailpit** | SMTP solo para desarrollo: recibe los emails y no los entrega | - | - | Bandeja en `mailpit:8025`, solo desde la red interna |

Cada servicio con base aplica sus migraciones Alembic al arrancar (`alembic upgrade head` en `entrypoint.sh`) y después levanta uvicorn. El esquema solo cambia por migraciones. Los servicios reciben la identidad del usuario en `X-User-Id` y `X-User-Role`, y autorizan por rol con `requiere_rol(...)`.

## 3. Comunicación entre servicios

**Regla:** cada servicio lee y escribe solo su base. Para datos de otro servicio se usa su API. Ventas nunca consulta a eventos ni a auth: lo que necesita del evento (fecha de inicio y cancelación) le llega replicado en `inventario_eventos`. Redis es infraestructura compartida, con un contrato explícito sobre la clave `revocado:*`: auth es el único que la escribe y el gateway, el único que la lee.

Hoy no hay colas: toda comunicación es HTTP o TCP. Lo asíncrono se resuelve con el outbox de eventos, con `BackgroundTasks` en auth y con los feeds con cursor que lee `descubrimiento`.

**Outbox o feed con cursor.** El sistema usa los dos patrones con un criterio explícito ([design de descubrimiento §2](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)):
- **Outbox** (eventos → ventas, para cancelar y reprogramar) cuando el destino **tiene que aplicar el cambio sí o sí**. El productor insiste hasta que el destino confirma.
- **Feed con cursor** (eventos y ventas → descubrimiento) cuando el consumidor arma una **vista de lectura derivada** que se puede reconstruir. El feed de compras entra en el mismo criterio: `descubrimiento` guarda cada movimiento con su identificador (`ON CONFLICT DO NOTHING`), así que releerlo no duplica nada. El productor solo expone qué cambió, no sabe quién lo lee, y la frecuencia la fija el consumidor (una consulta por fuente cada 10 s), no el volumen de ventas.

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
| navegador → gateway → eventos `GET /api/eventos/{id}` | Sync HTTP, una vez por evento distinto | «Mis compras», para el nombre, el recinto y la zona de cada entrada | La entrada muestra «Evento #id» con lo que informa ventas, y su QR igual |
| gateway → descubrimiento | Sync HTTP (proxy, timeout propio de 20 s) | Búsqueda y relacionados | 503. El detalle del evento se muestra igual, sin relacionados |
| descubrimiento → eventos `GET /internal/indice` | Pull periódico (cada 10 s, cursor en Redis) | Siempre | Su cursor no avanza; el índice conserva el último estado. Las ventas se siguen aplicando |
| descubrimiento → ventas `GET /internal/estado-venta` | Pull periódico (cada 10 s, cursor en Redis) | Siempre | Su cursor no avanza; los cambios de eventos se siguen aplicando |
| descubrimiento → ventas `GET /internal/compras` | Pull periódico (cada 10 s, cursor en Redis) | Siempre | Su cursor no avanza; «Para vos» recomienda con las compras ya guardadas |
| descubrimiento → postgres (`descubrimiento_db`) | Sync TCP | Vistas, búsquedas con sesión, «Para vos» e historial | `para-vos` e historial responden 503; registrar una vista o una búsqueda falla en silencio; búsqueda y relacionados siguen |
| gateway → descubrimiento (`para-vos`, `vistas`, `historial`) | Sync HTTP (proxy, con token) | Cartelera, detalle y perfil del cliente | La cartelera y el detalle se muestran sin «Para vos»; el perfil muestra el error del bloque «Tu historial» |
| descubrimiento → weaviate | Sync HTTP y gRPC | Cada búsqueda y cada ciclo | `/health` de descubrimiento en 503; la búsqueda falla |
| descubrimiento → embeddings | Sync HTTP (timeout 5 s) | Cada búsqueda y cada evento nuevo o editado | Búsqueda solo por palabras (BM25); la sincronización de eventos se posterga |
| descubrimiento → llm o proveedor en la nube | Sync HTTP (`LLM_TIMEOUT_S`) | Cada búsqueda que no está en cache | Interpretación por diccionario |
| descubrimiento → redis | Sync TCP | Cache, cursores y último estado de venta | **Fail-open**: se responde sin cache |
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

### 4.5 Búsqueda en lenguaje natural e índice

```mermaid
sequenceDiagram
    participant N as Navegador
    participant G as gateway
    participant D as descubrimiento
    participant R as redis
    participant L as llm
    participant W as weaviate
    N->>G: GET /api/descubrimiento/buscar?q=cumbia hoy en la plata
    G->>D: GET /descubrimiento/buscar (público, grupo busqueda 30/min)
    D->>R: ¿interpretación en cache? (proveedor, modelo, día, huella del catálogo, texto)
    alt no está
        D->>D: diccionario: localidad, fechas, categorías y géneros que conoce
        opt quedan palabras sin reconocer y algún filtro vacío
            D->>L: texto + listas cerradas (localidades, categorías, géneros)
            L-->>D: {localidad, cuando, tipos, generos, texto}
            D->>D: toma solo lo anclado en esas palabras, sin cambiar lo del diccionario
        end
        D->>D: valida contra el catálogo, deduce categorías, resuelve "hoy" a un rango
    end
    D->>W: híbrida (BM25 + vector) con filtros de fecha, localidad, categoría y género
    W-->>D: eventos
    D-->>N: interpretación + resultados (agotados al final)
```

- **Índice:** cada 10 s, un hilo de `descubrimiento` pide a eventos los eventos con `actualizado_at` posterior a su cursor (menos un margen de 30 s) y a ventas los eventos cuyo estado de venta cambió. Los publicados se guardan con un UUID determinístico (`uuid5(evento_id)`), los borradores y cancelados se borran, y un cambio de estado de venta actualiza solo dos propiedades, sin recalcular el vector.
- **Estado de venta:** ventas lo recalcula en una transacción corta después de cada pago y de cada devolución aprobada (`disponible`, `ultimas` desde el 90 % vendido, `agotado`), con `FOR UPDATE` sobre la fila del inventario. Un agotado sale de los relacionados y va al final de la búsqueda en menos de 10 s (medido: 1,6 s).
- **Interpretación híbrida:** el diccionario resuelve lo que conoce sin latencia; el LLM solo completa frases libres y no puede inventar fechas ni cambiar lo que encontró el diccionario ([design §4](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)).
- **Relacionados:** `near_object` sobre el vector del evento, solo futuros, sin agotados ni el propio evento, hasta 6.
- **Cache:** la interpretación 24 h; resultados y relacionados por versión del índice, que sube en cada ciclo con cambios (invalida sin borrar).

Detalle: [design de descubrimiento](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md).

### 4.6 Recomendaciones «Para vos»

```mermaid
sequenceDiagram
    participant N as Navegador (cliente)
    participant G as gateway
    participant D as descubrimiento
    participant P as descubrimiento_db
    participant V as ventas
    participant R as redis
    participant W as weaviate
    loop cada 10 s (hilo de sincronización)
        D->>V: GET /internal/compras?desde=cursor-30s
        V-->>D: compras pagadas (+n) y devoluciones aprobadas (-1)
        D->>P: INSERT ... ON CONFLICT DO NOTHING (por movimiento)
        D->>R: INCR versión del cliente
    end
    N->>G: POST /api/descubrimiento/vistas {evento_id} (al abrir el detalle)
    G->>D: con X-User-Id y X-User-Role
    D->>P: upsert (user_id, evento_id): veces + 1
    D-->>N: 204 siempre
    N->>G: GET /api/descubrimiento/para-vos (cartelera)
    G->>D: con X-User-Id y X-User-Role
    D->>R: ¿en cache? (versión del índice, cliente, versión del cliente)
    alt no está
        D->>P: señales de los últimos 180 días, posteriores al último borrado
        D->>W: vectores de lo comprado y visto
        D->>D: perfil = promedio ponderado (compra 3, vista 1 a 2, la mitad cada 30 días)
        D->>W: near_vector(perfil): futuros, publicados, no agotados
        D->>D: puntaje + afinidad de género y localidad, motivo, hasta 6 y no más de 2 por motivo
    end
    D-->>N: {personalizado, eventos con su motivo}
```

- **Señales:** vistas (una fila por cliente y evento, con cuántas veces), búsquedas (solo los filtros interpretados, nunca el texto) y compras (movimientos copiados del feed de `ventas`). Solo de clientes: un event owner o un admin no dejan señales.
- **Sin LLM:** el perfil y el puntaje se calculan con los vectores del índice. El motivo nombra la compra o la vista más parecida al recomendado; si ninguna se parece lo suficiente, las búsquedas ("Por tus búsquedas de Jazz").
- **Excluidos:** lo que el cliente ya compró (aunque haya borrado el historial) y lo que ya vio.
- **Privacidad:** el cliente ve su historial en «Mi perfil» y lo borra. Borrar elimina vistas y búsquedas, y hace que las compras anteriores dejen de pesar. Las señales de más de 180 días se borran una vez por día.
- **Cache:** 10 minutos por cliente, con la versión del índice y la del cliente en la clave: una señal nueva se ve en la próxima consulta y un recomendado que se agota sale en el ciclo siguiente.

Detalle: [design de «Para vos»](../openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md).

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
| busqueda | `GET /api/descubrimiento/buscar` (puede llamar a un modelo de lenguaje) | 30/min | `RATE_LIMIT_BUSQUEDA` |
| general | Todo lo demás | 100/min | `RATE_LIMIT_GENERAL` |

Si Redis no responde, el gateway deja pasar (fail-open). Como los contadores viven en Redis, varias réplicas del gateway comparten el conteo.

**Autenticación en el gateway.** El gateway valida el JWT HS256 localmente con `JWT_SECRET`, que comparte con auth, y exige `exp`, `sub` y `rol`. Después consulta `revocado:<sub>` en Redis. Son públicas, sin token: los 7 `POST` de auth listados arriba, todo `GET /api/eventos*`, `GET /api/ventas/eventos/{id}/disponibilidad`, y la búsqueda y los relacionados de `/api/descubrimiento`. El resto de `/api/*` exige un token válido. Un token inválido responde 401 aunque la ruta sea pública. Al reenviar, el gateway quita `Authorization` y agrega `X-User-Id` y `X-User-Role`. Solo reenvía los prefijos `auth`, `eventos`, `ventas` y `descubrimiento` (cualquier otro responde 404), y las rutas `/internal/*` de los servicios quedan fuera de esos prefijos. El gateway no guarda estado propio: con JWT, Redis y la bitácora en la base, puede correr en varias réplicas.

**Healthchecks y `restart`.** Todos los contenedores tienen `restart: unless-stopped` y un healthcheck que se consulta cada 5 s, con 10 reintentos.

| Contenedor | Healthcheck |
|---|---|
| auth, eventos, ventas | `GET /health`: `SELECT 1` contra su base, 503 si falla |
| gateway | `GET /health`: `gateway_db` y `PING` a Redis |
| descubrimiento | `GET /health`: 200 solo si Weaviate responde. Informa además el LLM, Redis, `descubrimiento_db` y si el modelo de embeddings difiere del guardado en el índice |
| weaviate / embeddings / llm | `/v1/.well-known/ready` / `/.well-known/ready` / `/health` (este último con 30 minutos de gracia para la primera descarga del modelo) |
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
- **Búsqueda en un servicio propio, `descubrimiento`**: Weaviate y el LLM no entran a eventos, y el índice es una vista derivada que se puede reconstruir. [descubrimiento §1](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)
- **Feeds con cursor y no outbox hacia el índice**: el consumidor fija la frecuencia, el productor no sabe quién lo lee, y una caída no acumula avisos. [descubrimiento §2](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)
- **Los vectores los calcula `descubrimiento`**: los tests usan un embedder falso y el CI un Weaviate sin modelo. La imagen de embeddings es propia (971 MB) porque la de inferencia de Weaviate ocupaba 21 GB. [descubrimiento §3](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)
- **El diccionario primero y el LLM solo completa**: el LLM llena un esquema cerrado, y de su respuesta se toma solo lo anclado en las palabras que el diccionario no reconoció. Valores fuera del catálogo se descartan y las fechas relativas las resuelve el código. Se decidió después de medir que el modelo local, solo, inventaba fechas y categorías. [descubrimiento §4-6 y §10](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)
- **Estado de venta en ventas, separado del ciclo de vida**: solo cuentan tickets pagados y se recalcula después del commit del pago. [descubrimiento §12](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)
- **Las señales de «Para vos» en una base propia de `descubrimiento`**: las vistas y las búsquedas no existen en ningún otro servicio, así que no son derivadas y no pueden vivir en la cache. Las compras llegan por un feed más de `ventas`, idempotente por movimiento. [para-vos §1-2](../openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md)
- **Recomendaciones sin LLM, sobre el mismo espacio vectorial**: explicables (cada una con su motivo), deterministas y testeables con un embedder falso. [para-vos §5](../openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md)
- **Una categoría por evento y géneros que dependen de ella**: la base valida la combinación y la búsqueda deduce la categoría desde el género. [descubrimiento §13](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)
- **«Mis compras» compone eventos y ventas en el frontend**: el nombre, el recinto y la zona son de `eventos` y ventas no decide nada con ellos, así que no los copia ni los consulta. Si eventos no responde, la entrada se muestra igual. (change `ventas-tickets-con-qr`, design §1)
- **QR rotativo firmado con un secreto por ítem comprado**: código HMAC por ventana de 5 minutos, sin guardar códigos. El secreto va en `orden_items` y no en `tickets`, porque un ticket revendido tiene que invalidar los códigos del comprador anterior, igual que las devoluciones. (change `ventas-tickets-con-qr`, design §2-4)
- **Las devoluciones se resuelven solo con datos de ventas**: sin acoplar ventas a eventos ni a auth. El costo es que el admin ve ids y no nombres. [ventas-devoluciones §6](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md)

## 7. Evolución prevista

Lo que sigue sale de `openspec/config.yaml`. Todo lo marcado **a definir** no tiene un change ni un design todavía.

**Etapa II: sistema de recomendación y cache.**

- Búsqueda en lenguaje natural, relacionados y cache en Redis: **hechos** en `descubrimiento-busqueda-y-relacionados` (sección 4.5).
- «Para vos»: recomendaciones con las señales de compras, vistas y búsquedas de cada cliente, sobre el mismo índice: **hecho** en `para-vos-recomendaciones` (sección 4.6).

**Etapa III: colas, búsqueda, balanceo y carga.**

- **RabbitMQ** en un contenedor propio y **workers** en contenedores separados que consumen colas (definido en `config.yaml`). Qué mensajes y qué colas: **a definir**. Los designs mencionan como candidatos que el outbox de eventos publique en la cola en lugar de llamar por HTTP, el aviso de publicación de eventos a ventas, la bitácora y los emails con reintentos.
- **Colas de venta.** Cómo se encolan las compras y cómo convive eso con las garantías actuales de `ventas_db`: **a definir**.
- **Búsqueda avanzada** por tipo, organizador, participante y fecha: la cubre en buena parte la búsqueda de la Etapa II (filtros por categoría, género, localidad y fecha sobre Weaviate). Con RabbitMQ, los feeds de `descubrimiento` pueden pasar a una cola sin cambiar el índice ni la tabla `compras`, que ya es idempotente por movimiento.
- **nginx como balanceador** frente a varias réplicas del gateway (`docker compose --scale gateway=N`). nginx pasa a ser el componente que publica el puerto del backend, saca de rotación las instancias caídas y reintenta en otra. El gateway va a tomar la IP real de `X-Forwarded-For` **solo** si la petición viene de nginx, para que no se pueda evadir el rate limit. El balanceador es un punto único de falla aceptado para el TP. Cómo se resolvería en producción (nginx redundante) se documenta en ese design. Configuración concreta: **a definir**.
- **Stress test**, incluyendo la caída de una instancia del gateway bajo carga. Herramienta y escenarios: **a definir**. Si muestra contención en la bitácora, el design de la Etapa I deja dos salidas: mover `gateway_db` a otro PostgreSQL o pasar la bitácora a una cola.
- Las **devoluciones**, que `config.yaml` ubica en la Etapa III, ya están implementadas (sección 4.3).
