# Design

## Context

El motivo y el alcance están en `proposal.md`; el comportamiento, en las specs de este change. Lo que condiciona el diseño:

- **Catálogo actual (`eventos`):** tiene `tipo` (recital, teatro, deporte, festival, conferencia, otro), organizador, participantes, descripción, fecha y recinto. No tiene **géneros** ni **localidad**: el recinto solo guarda `nombre` y `direccion` en texto libre. Sin esos datos, "cumbia en La Plata" no tiene contra qué filtrar.
- **Regla de la arquitectura:** cada servicio lee solo su base, y lo que necesita de otro lo pide por API. Hoy `eventos` avisa a `ventas` con un outbox, y solo `frontend` y `gateway` publican puertos.
- **Disponibilidad:** solo `ventas` sabe cuántas entradas quedan. Hoy lo calcula por zona en cada consulta (`GET /ventas/eventos/{id}/disponibilidad`), pero no existe un estado "agotado" en ningún servicio. Los estados del ciclo de vida (`borrador`, `publicado`, `cancelado`, más `finalizado` calculado) son de `eventos`.
- **El LLM tiene que ser intercambiable:** uno local por defecto (Qwen2.5-3B cuantizado, elegido después de la evaluación, §10), otro local más liviano o más grande, o uno en la nube con la clave de quien lo use. El profesor tiene que poder levantar todo sin ninguna clave.
- **Redis ya está en el stack** (rate limit y revocación). `openspec/config.yaml` lo prevé como cache desde la Etapa II.

## Goals / Non-Goals

**Goals:**
- Búsqueda en lenguaje natural con filtros visibles y editables, y relacionados por similitud.
- Un LLM configurable que no sea indispensable: sin él, todo sigue funcionando.
- Una base reutilizable para el change de «Para vos»: índice, embeddings, cache y proveedor de LLM.
- Medir la calidad de la interpretación para elegir el modelo con datos.

**Non-Goals:**
- «Para vos», y registrar vistas, búsquedas y compras por usuario: van en el segundo change.
- Explicar con el LLM por qué se recomienda algo.
- Editar recintos ya creados para completarles la localidad: no existe un endpoint de edición de recintos, y los datos de demo se regeneran.
- Varias réplicas de `descubrimiento`: la sincronización es idempotente, pero se diseña para una instancia.

## Arquitectura

```
 navegador --> gateway --/api/descubrimiento/*--> descubrimiento (:8004, sin puerto en el host)
                                                    |  sync HTTP   --> weaviate (:8080 y gRPC :50051, interno)
                                                    |  sync HTTP   --> embeddings (:8080, interno)
                                                    |  sync HTTP   --> llm local (:8080, interno, perfil llm-local)
                                                    |                  o proveedor en la nube (HTTPS)
                                                    |  sync TCP    --> redis (desc:*)
                                                    |  feeds con cursor, cada 10 s:
                                                    +--> eventos GET /internal/indice?desde=...
                                                    +--> ventas  GET /internal/estado-venta?desde=...
```

### Comunicaciones

| Origen → destino | Tipo | Cuándo | Si el destino falla |
|---|---|---|---|
| gateway → descubrimiento | Sync HTTP (proxy, timeout 5 s) | Búsqueda y relacionados | 503. El resto del sistema sigue |
| descubrimiento → eventos `GET /internal/indice` | Sync HTTP, **lectura periódica de un feed con cursor** iniciada por descubrimiento (desacoplada del usuario) | Cada `SYNC_INTERVALO_S` (10 s) | Se mantiene el índice actual y se reintenta en el ciclo siguiente, desde el mismo cursor |
| descubrimiento → ventas `GET /internal/estado-venta` | Sync HTTP, lectura periódica de un feed con cursor | Cada `SYNC_INTERVALO_S` (10 s), en el mismo ciclo | Los eventos conservan su último estado de venta y se reintenta en el ciclo siguiente. Lo de `eventos` se aplica igual |
| descubrimiento → weaviate | Sync HTTP y gRPC (cliente oficial) | Cada consulta y cada sincronización | `/health` 503: el contenedor queda unhealthy |
| descubrimiento → embeddings | Sync HTTP (timeout 5 s) | Al indexar y al buscar con texto libre | Al indexar, se reintenta en el ciclo siguiente. Al buscar, se busca solo por palabras (BM25) |
| descubrimiento → LLM | Sync HTTP (timeout `LLM_TIMEOUT_S`, 8 s) | Búsqueda que no está en la cache | Se interpreta por diccionario |
| descubrimiento → redis | Sync TCP (timeout 1 s) | Cache y cursor de sincronización | Fail-open: sin cache. Sin cursor, se resincroniza todo, sin riesgo porque es idempotente |

No hay colas: RabbitMQ llega en la Etapa III. La lectura periódica de feeds cumple el rol de mensajería asíncrona sin agregar infraestructura. `eventos` y `ventas` no saben que `descubrimiento` existe: solo exponen qué cambió.

## Decisions

### 1. Un servicio propio, `descubrimiento`

Concentra el índice, los embeddings, el LLM y la cache, y deja a `eventos` como dueño del catálogo.
- *Alternativa descartada:* hacerlo dentro de `eventos`. Sumaría a ese servicio dependencias pesadas (Weaviate, LLM) y su latencia, y mezclaría el catálogo con el descubrimiento. El segundo change («Para vos») necesita además señales de `ventas`, que tampoco le corresponden a `eventos`.

### 2. El índice se alimenta leyendo feeds de cambios con cursor, no con outbox

En cada ciclo (`SYNC_INTERVALO_S`, 10 s), `descubrimiento` lee dos feeds:

| Fuente | Feed | Cursor en Redis | Qué trae |
|---|---|---|---|
| `eventos` | `GET /internal/indice?desde=&despues_id=&limite=` | `desc:sync:cursor:eventos` | Eventos con `actualizado_at >= desde`, ordenados por `(actualizado_at, id)`, con todo lo que se indexa |
| `ventas` | `GET /internal/estado-venta?desde=&despues_id=&limite=` | `desc:sync:cursor:ventas` | Eventos con `estado_venta_at >= desde`, con su estado de venta |

- **Margen de relectura (`SYNC_MARGEN_S`, 30 s):** cada lectura pide desde `cursor - margen`. Una transacción que empezó antes del cursor pero confirmó después (su `actualizado_at` queda atrás) no se pierde. El upsert idempotente hace inocuo el reproceso, y un evento que ya está con el mismo `actualizado_at` no se vuelve a vectorizar.
- **Páginas por clave:** si una página llega llena, la siguiente pide `desde` = instante del último y `despues_id` = su id, sobre el orden `(instante, id)`. Así no se repiten ni se saltean eventos con el mismo instante.
- El cursor avanza hasta lo último aplicado, aunque una falla corte el ciclo a la mitad.
- Si se pierde un cursor, esa fuente se lee desde cero: es el mismo reindexado completo.
- Si una fuente no responde, su cursor no avanza y la otra se aplica igual.

**Criterio: outbox o feed.** El sistema usa los dos patrones, con un criterio explícito:
- **Outbox** (`eventos` → `ventas`, para cancelar y reprogramar) cuando el destino **tiene que aplicar el cambio sí o sí**: si `ventas` no se entera de una cancelación, sigue vendiendo. El productor insiste hasta que el destino confirma.
- **Feed con cursor** (`eventos` y `ventas` → `descubrimiento`) cuando el consumidor arma una **vista de lectura derivada**, que se puede reconstruir en cualquier momento. El productor solo expone qué cambió y no sabe quién lo lee. Sumar otro consumidor no le cambia nada.

**Frecuencia fija por diseño:** la cantidad de consultas la decide `descubrimiento` (una por fuente cada 10 s), no el volumen de ventas. Con miles de compras por minuto, `ventas` recibe igual 6 consultas por minuto, y cada una devuelve solo los eventos cuyo estado de venta cambió, que son pocos.

- *Por qué no outbox hacia `descubrimiento`:*
  - Habría que registrar avisos en cada punto de escritura de `eventos` y de `ventas`.
  - `ventas` necesitaría un proceso nuevo (`ventas-cron`) para reintentar los envíos.
  - Con muchas compras, habría que limitar los avisos con una fila por evento y un intervalo mínimo.
  - Si `descubrimiento` estuviera caído, los avisos se acumularían.
  - El costo de la alternativa elegida: hasta 10 s de demora, aceptable para descubrir eventos.
- *Etapa III:* con RabbitMQ, los productores pueden publicar los mismos cambios en una cola y `descubrimiento` consumirla. El modelo de datos del índice no cambia.
- **`actualizado_at` en `eventos`:** un trigger `BEFORE UPDATE` lo actualiza en cualquier cambio de la fila, incluidos los de `eventos-cron` (como confirmar una cancelación). Los cambios que tocan solo tablas asociadas (participantes y géneros) actualizan además la fila del evento explícitamente en `editar()`.
- **Upsert idempotente:** el objeto en Weaviate tiene un UUID determinístico, `uuid5(evento_id)`. Dos ciclos que procesan el mismo evento escriben el mismo objeto, y gana el de `actualizado_at` mayor. Los eventos en `borrador` o `cancelado` se borran del índice. Los finalizados quedan, pero toda consulta filtra `fecha > ahora`.

### 3. Weaviate como base vectorial, y los vectores los calcula `descubrimiento`

- La colección `Evento` tiene `vectorizer: none` y estas propiedades: `evento_id`, `nombre`, `descripcion`, `tipo`, `generos[]`, `organizador`, `participantes[]`, `recinto`, `localidad`, `localidad_clave` (en minúsculas y sin tildes), `provincia`, `fecha`, `actualizado_at`, `estado_venta` y `estado_venta_at`.
- **El estado de venta no cambia el vector:** al llegar del feed de `ventas`, se actualizan solo esas dos propiedades, sin volver a calcular el embedding. Si llega el estado de un evento que todavía no está indexado (porque el feed de `eventos` va atrás), se guarda y se aplica cuando el evento entre. Gana el `estado_venta_at` mayor.
- `descubrimiento` pide el vector al contenedor `embeddings` y se lo pasa a Weaviate.
- **Texto que se vectoriza:** `"{tipo}. {generos}. {nombre}. {participantes}. {organizador}. {descripcion}"`. La localidad y la fecha no entran en el vector: son filtros.
- **Búsqueda:** híbrida (BM25 más vector, `alpha` 0,5) con un filtro `where` por fecha, `localidad_clave`, `tipo` (la categoría, `ContainsAny` sobre la lista de categorías interpretadas) y `generos` (`ContainsAny`). Si `embeddings` no responde, solo BM25.
- **Orden con disponibilidad:** después de la búsqueda híbrida, los resultados `agotado` se mueven al final, manteniendo su orden relativo; el resto conserva el orden por relevancia. Cada resultado lleva su `estado_venta` para que el frontend muestre "Agotado" o "Últimas entradas".
- **Relacionados:** `near_object` con el UUID del evento, filtrado por `fecha > ahora` y `estado_venta != agotado`, sin el propio evento, hasta 6.
- *Por qué Weaviate:* combina vectores, palabras y filtros en una sola consulta y corre en Docker. Es la opción que propuso el equipo.
- *Alternativas:* Qdrant (más liviano, pero sin BM25 integrado) o pgvector (no agrega contenedor, pero la búsqueda híbrida hay que armarla a mano).
- *Por qué los vectores los calcula `descubrimiento` y no un módulo de Weaviate:* los tests usan un embedder falso determinístico, y el CI levanta un Weaviate liviano, sin modelo. Además, el embedder queda como un puerto intercambiable.
- **Modelo de embeddings fijo:** paraphrase-multilingual-MiniLM-L12-v2 (384 dimensiones), en una imagen propia (`services/embeddings`, fastembed sobre ONNX) con la misma API que la imagen de inferencia de Weaviate (`POST /vectors`, `/.well-known/ready`). El modelo se baja al construir la imagen y queda adentro: el contenedor arranca sin internet. El nombre del modelo se guarda junto al índice: si cambia, `/health` lo avisa y hay que correr el reindexado.
- *Por qué no la imagen de inferencia de Weaviate:* en la prueba técnica, la imagen con ese modelo ocupó 21 GB en disco (8,8 GB comprimida). La propia ocupa 971 MB y usa unos 650 MB de RAM, con vectores equivalentes (coseno 1,0 contra los de referencia).

### 4. Interpretación: el LLM llena un esquema cerrado y el código decide el resto

El intérprete devuelve:

```
{ "texto": str,                      # lo que queda para la busqueda de texto
  "localidad": str | null,           # de la lista de localidades indexadas
  "cuando": "hoy" | "manana" | "este_finde" | "esta_semana" | "proximo_finde" | "este_mes" | "fecha" | null,
  "fecha": "AAAA-MM-DD" | null,      # solo si cuando == "fecha"
  "tipos": [codigo de tipo],         # categorias (recital, teatro, ...)
  "generos": [codigo de genero] }
```

- **El prompt lleva** la fecha de hoy, las listas cerradas (localidades presentes en el índice, categorías, y géneros con las categorías que admiten), unos pocos ejemplos, y el texto del usuario delimitado como dato.
- **Salida forzada:**
  - Local y OpenAI: `response_format` con JSON Schema. llama.cpp lo convierte en una gramática, así que el JSON es siempre válido aunque el modelo sea chico.
  - Anthropic: salida estructurada (`output_config.format`).
- **Después del LLM, el código:**
  - valida cada valor contra el catálogo y descarta los demás (los deja en el log);
  - si hay géneros y no hay categorías, deduce como categorías la unión de las que admiten esos géneros ("cumbia" → recital y festival; "stand-up" → teatro);
  - si hay categorías y géneros, descarta los géneros que ninguna de esas categorías admite ("teatro de fútbol" → teatro, sin géneros), y lo deja en el log;
  - convierte `cuando` en un rango de fechas en la zona horaria `America/Argentina/Buenos_Aires`, con "fin de semana" de sábado a domingo;
  - normaliza la localidad con coincidencia aproximada.
- **Inyección de instrucciones:** el modelo no ejecuta nada y su salida es un esquema cerrado de filtros. Lo peor que puede pasar es una interpretación inútil. Los resultados siempre salen del índice, que solo tiene eventos publicados.

**Diccionario primero, el LLM solo completa** (`app/hibrido.py`). Decidido después de la primera evaluación (§10): con Qwen2.5-1.5B interpretando todo, solo 5 de 20 casos salían completos, porque el modelo inventaba fechas ("hoy" en búsquedas que no dicen cuándo) y elegía categorías que nadie nombró. El diccionario, en cambio, es exacto con lo que conoce. Por eso:

1. Interpreta el diccionario (§6).
2. Se consulta al LLM solo si quedan palabras sin reconocer y algún filtro vacío (localidad, fecha o géneros). "cumbia hoy en la plata" no lo consulta.
3. Lo que el diccionario encontró no se cambia. Del LLM se toma solo lo anclado en la búsqueda:
   - **nada**, si su texto libre conserva todas las palabras que quedaban: no explicó ninguna, así que lo que agregue es inventado;
   - **una fecha**, solo si la búsqueda tiene una referencia temporal (un mes, "navidad", "semana", un número...). Si cae antes de hoy, se pasa al año siguiente, porque el modelo chico suele equivocarse de año;
   - **una localidad**, solo si se parece a palabras de la búsqueda (corrige "la plat");
   - **géneros**, solo si el diccionario no encontró ninguno. Si encontró una categoría, la validación descarta los géneros que esa categoría no admite;
   - **categorías**, solo si el diccionario no encontró categorías ni géneros y el LLM no dio géneros. Con géneros, las categorías las deduce el código.
4. La respuesta informa `interpretacion_por: "llm"` si el LLM completó algún filtro, y `"diccionario"` si no hizo falta, no aportó nada anclado o falló.

Así el LLM nunca empeora lo que resuelve el diccionario, y solo se paga su latencia en las búsquedas que el diccionario no entiende del todo.

### 5. Proveedores de LLM detrás de un puerto

```
 Interprete (puerto)
   +-- InterpreteLLM(cliente)        cliente = ClienteLocalOpenAI | ClienteAnthropic
   +-- InterpreteDiccionario         siempre disponible; tambien es el fallback
```

| `LLM_PROVEEDOR` | Cliente | Configuración |
|---|---|---|
| `local` (por defecto) | API compatible con OpenAI sobre `httpx`, hacia `LLM_URL` (`http://llm:8080/v1`) | `LLM_MODELO`; sin clave |
| `openai` | El mismo cliente, hacia el endpoint del proveedor | `LLM_URL`, `LLM_MODELO`, `LLM_API_KEY` |
| `anthropic` | SDK oficial `anthropic` | `LLM_MODELO` (por defecto `claude-opus-5-5`), `LLM_API_KEY` |
| `ninguno` | No hay cliente | - |

- **Con Anthropic:**
  - `output_config.effort: "low"`, porque es una extracción corta.
  - Respaldo del lado del servidor (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`).
  - Si `stop_reason` es `refusal` o hay error, se usa el diccionario.
- **Timeout:** `LLM_TIMEOUT_S`, 8 s por defecto. El `.env.example` del modo local trae 15 s: en la prueba (CPU, 6 hilos) Qwen2.5-3B tarda 4-6 s por consulta, porque llama.cpp reutiliza el prompt del sistema, y ~17 s la primera después de arrancar. Esa primera pasa el timeout y se responde con el diccionario (guardado 5 minutos, §7): es mejor que hacer esperar 17 s. Con Qwen2.5-1.5B eran ~8 s y 2-4 s.
- **Clave:** se lee del `.env` y nunca se registra en el log.
- *Alternativa descartada:* una librería que unifique proveedores (por ejemplo LiteLLM). Agrega una dependencia grande para dos clientes chicos, y oculta las particularidades de cada uno, como la salida estructurada.

### 6. Interpretación por diccionario

Normaliza el texto (minúsculas, sin tildes) y busca:
- localidades indexadas;
- géneros y categorías, por código, nombre y unos pocos sinónimos (por ejemplo "teatro" → `teatro`, "show" → `recital`, "partido" → `deporte`);
- expresiones de fecha ("hoy", "mañana", "finde", "este fin de semana", "esta semana", "este mes").

También reconoce fechas numéricas ("el 20/12"), con nombre del mes ("el 5 de enero") y días de la semana ("el sábado"). Una fecha sin año que ya pasó es la del año siguiente.

Después aplica la misma deducción y el mismo descarte por categoría que el camino con LLM (§4): los dos intérpretes comparten esa validación. Lo que no reconoce queda como `texto`. Es el modo `ninguno`, el primer paso del modo con LLM (§4) y el respaldo ante cualquier falla del LLM. La respuesta informa `"interpretacion_por": "llm" | "diccionario"`.

### 7. Cache en Redis, invalidada por versión del índice

| Clave | Contenido | Vencimiento |
|---|---|---|
| `desc:interp:{proveedor}:{modelo}:{AAAA-MM-DD}:{huella del catálogo}:{sha1(texto normalizado)}` | Interpretación | 24 h (5 min si fue el respaldo por diccionario) |
| `desc:busq:{version}:{sha1(filtros + texto)}` | Ids y puntajes de los resultados | 5 min |
| `desc:rel:{version}:{evento_id}` | Ids de los relacionados | 30 min |
| `desc:indice:version` | Número que sube en cada ciclo que aplicó cambios de cualquiera de las dos fuentes | Sin vencimiento |
| `desc:sync:cursor:eventos` y `desc:sync:cursor:ventas` | Cursor de cada feed | Sin vencimiento |

- Incluir la `version` en la clave **invalida sin borrar nada**: después de un cambio, las claves viejas no se vuelven a leer y vencen solas.
- La fecha en la clave de interpretación resuelve que "hoy" no quede pegado al día anterior.
- Un cambio de modelo o de proveedor no reutiliza interpretaciones de otro.
- **Huella del catálogo:** cambia si cambian las categorías, los géneros o las localidades del índice. Sin ella, una búsqueda hecha antes de que una localidad tuviera eventos quedaba 24 h interpretada sin esa localidad (se vio en la prueba con los datos de demo).
- Redis sin respuesta: fail-open, igual que en el gateway.

### 8. Gateway

- **Prefijo nuevo:** `/api/descubrimiento`, hacia `DESCUBRIMIENTO_URL` (`http://descubrimiento:8004`).
- **Rutas públicas:** `GET /api/descubrimiento/buscar` y `GET /api/descubrimiento/eventos/{id}/relacionados`.
- **Grupo de rate limit `busqueda`:** `GET /api/descubrimiento/buscar`, 30 por minuto, en `RATE_LIMIT_BUSQUEDA`.
- **Timeout propio:** `PROXY_TIMEOUT_DESCUBRIMIENTO_SEGUNDOS`, 20 s, mayor que `LLM_TIMEOUT_S`. Con el timeout general de 5 s, el gateway cortaba la búsqueda antes de que descubrimiento respondiera (por LLM o por diccionario).
- El gateway **no espera** a `descubrimiento` al arrancar. Weaviate y el LLM pueden tardar, y lo demás no tiene por qué frenarse. Mientras tanto, el prefijo responde 503 como cualquier servicio caído.

### 9. Contenedores, sin puertos publicados

| Servicio | Imagen | Volumen | Healthcheck | Perfil |
|---|---|---|---|---|
| `descubrimiento` | Build propio (`services/descubrimiento`) | - | `GET /health` | - |
| `weaviate` | `semitechnologies/weaviate:1.40.10`, sin módulos | `weaviate_datos` | `/v1/.well-known/ready` | - |
| `embeddings` | Build propio (`services/embeddings`, fastembed 0.9.1) con el modelo multilingüe adentro | - | `/.well-known/ready` | - |
| `llm` | `ghcr.io/ggml-org/llama.cpp:server-v1.1.1` | `llm_modelos` | `/health` | `llm-local` |

**Prueba técnica (tarea 1.1), medida en la máquina de desarrollo (CPU, 7,6 GB de RAM para Docker):**

| Contenedor | Imagen | RAM en uso | Notas |
|---|---|---|---|
| `weaviate` | 298 MB | ~60-100 MB | `weaviate-client` 4.25.1 (HTTP 8080 y gRPC 50051 en la red interna) |
| `embeddings` | 971 MB | ~650 MB | 384 dimensiones; `EMBEDDINGS_HILOS` 2 |
| `llm` | 1,24 GB + modelo de ~1 GB en el volumen | ~1 GB | `LLAMA_ARG_HF_REPO=Qwen/Qwen2.5-1.5B-Instruct-GGUF`, `LLAMA_ARG_HF_FILE=qwen2.5-1.5b-instruct-q4_k_m.gguf`, `LLAMA_ARG_CTX_SIZE=4096`, `LLAMA_ARG_N_PARALLEL=1`; cache en `/root/.cache` |
| `descubrimiento` | 361 MB | ~70 MB | |

- `llama-server` respeta el `response_format` con JSON Schema (probado con un esquema con `enum`: no devuelve valores fuera de la lista). Con el contexto por defecto del modelo usaba 1,6 GB; con 4096 tokens alcanza para el prompt y baja a ~1 GB.

- **El contenedor `llm`** recibe el modelo con `LLM_LOCAL_REPO` y `LLM_LOCAL_ARCHIVO` (Hugging Face) y lo guarda en el volumen. Cambiar esas dos variables y recrear el contenedor cambia de modelo.
- **El `.env.example`** trae `COMPOSE_PROFILES=llm-local` y los tres modos comentados, listos para copiar.
- **Dependencias de `descubrimiento`:** `depends_on` de `weaviate`, `embeddings` y `redis` (`service_healthy`), y de `llm` con `required: false`. Así espera al modelo local solo si su perfil está activo.

### 10. Evaluación de la interpretación

- `services/descubrimiento/evaluacion/busquedas.yaml` tiene 30 casos: texto, fecha de referencia fija y filtros esperados. Los 20 primeros usan el vocabulario del diccionario; los 10 últimos son frases libres ("algo para reirme", "concierto de piano"), para medir lo que agrega el LLM.
- `docker compose exec descubrimiento python -m app.evaluar`:
  - corre cada caso contra el intérprete configurado, con la fecha de referencia del caso para que sea reproducible;
  - reporta los aciertos por campo (localidad, fechas, categorías, géneros), los casos fallidos, en cuántos se consultó al LLM y en cuántos completó filtros, y el tiempo medio;
  - con `--proveedor diccionario`, compara contra el piso sin LLM.
- **No corre en el CI:** necesitaría un LLM. El evaluador sí tiene tests, con un intérprete falso.

Resultados (CPU, 6 hilos):

| Intérprete | Completos | Tiempo medio |
|---|---|---|
| Qwen2.5-1.5B solo, 20 casos (antes del híbrido) | 5/20 (25 %) | 5,4 s |
| Diccionario, 30 casos | 22/30 (73 %) | 0 s |
| Híbrido con Qwen2.5-1.5B, 30 casos | 23/30 (77 %) | 1,7 s (3,6 s en los 14 casos en que consulta) |
| Híbrido con Qwen2.5-3B, 30 casos | 25/30 (83 %) | 2,6 s (5,5 s en los 14 casos en que consulta); ~2 GB de RAM |

El híbrido nunca queda peor que el diccionario, pero el modelo de 1,5 mil millones aporta poco: de 14 consultas completó filtros en 2 (corrigió "la plat" y puso "este finde" para "navidad", que está mal). Las otras propuestas no estaban ancladas ("trap" para "reirme", "pop" para "piano") o repetían las palabras en el texto libre aunque fueran correctas ("automovilismo" para "carreras de autos"). Mejorar las frases libres depende del modelo (§5: el de 3 mil millones o uno en la nube), no del código.

Con Qwen2.5-3B el modelo deja de inventar fechas y completa 3 filtros correctos (localidad corregida, "stand-up" para "reirme", "automovilismo" para "carreras de autos"). De los 5 casos que siguen fallando, en 2 propuso el género correcto ("stand-up" para "noche de risas", "infantil" para "los nenes") pero repitió la frase en el texto libre, así que el anclaje lo descartó; en los otros 3 se equivocó ("musical" para "piano", "educación" para "inteligencia artificial", "este mes" para "navidad"). La misma regla descarta su error más peligroso: "cumbia" y "urbano" para "música de Cuba para bailar", que esconderían eventos. Se mantiene la regla estricta.

**Modelo local por defecto: Qwen2.5-3B.** Es el que más acierta (25/30) y el costo es aceptable: ~2 GB de RAM en vez de ~1 GB, ~2 GB de descarga, y 5,5 s en vez de 3,6 s, solo en las búsquedas que el diccionario no resuelve. Qwen2.5-1.5B queda documentado en el README para máquinas con poca RAM. El `healthcheck` de `llm` da 30 minutos de gracia para la primera descarga: en la prueba, con una conexión que se cortó una vez, tardó más de 10.

### 11. Frontend

- **Buscador** en la cartelera, que lleva a la página `/buscar?q=`. La interpretación se muestra como pastillas ("La Plata", "hoy", "cumbia", "Recital", "Festival"), cada una con una "x". Quitar una vuelve a buscar con los filtros explícitos que quedan.
- **Detalle del evento:** la sección «Relacionados» carga aparte. Si falla o viene vacía, no se muestra.
- **Formularios del owner:** el evento elige primero la categoría y después hasta 5 géneros, con un selector que muestra solo los que esa categoría admite (`GET /eventos/generos?tipo=`). Si se cambia la categoría, se quitan los géneros que dejan de corresponder, avisando. El alta de recinto suma localidad y provincia, con la lista de provincias que ya usa el registro.
- **"Categoría" en la interfaz:** todas las pantallas que hoy dicen "Tipo" (formulario, cartelera, filtros) pasan a decir "Categoría". La API y la base siguen usando `tipo`, para no romper contratos.
- **Tests:** Vitest y MSW, como el resto.

### 12. Estado de venta en `ventas`, separado del ciclo de vida

- **Columnas nuevas en `inventario_eventos`:** `estado_venta` (`disponible` | `ultimas` | `agotado`) y `estado_venta_at`.
- **Cálculo:** a partir de los tickets `vendido` contra el total del evento. Se pasa a `ultimas` al llegar a `UMBRAL_ULTIMAS` (0,9 por defecto) y a `agotado` con el 100 %. Las reservas no cuentan: vencen solas a los 5 minutos, por vencimiento perezoso, y ese vencimiento no deja ninguna escritura que permita detectarlo.
- **Por qué no es un estado de `eventos`:**
  - Lo sabe `ventas`, y llevarlo a `eventos` abriría un canal en sentido contrario.
  - Un evento agotado sigue `publicado`, con las mismas acciones (reprogramar, cancelar), así que no es una etapa del ciclo de vida.
  - Va y vuelve con las devoluciones, mientras que el ciclo de vida solo avanza.
  - Para el usuario se ve igual: una etiqueta, como hoy "Finalizado".
- **Cuándo se recalcula:** después del commit del pago y de la aprobación de una devolución, en una transacción corta y separada:
  1. `SELECT ... FROM inventario_eventos WHERE evento_id = :e FOR UPDATE`.
  2. Se cuentan los vendidos y el total.
  3. `UPDATE ... SET estado_venta, estado_venta_at = now()` solo si el estado cambió.

  El lock serializa únicamente los recálculos de un mismo evento, no los pagos. Cada recálculo cuenta después de obtener el lock, así que el último ve todas las ventas confirmadas: dos pagos simultáneos de las dos últimas entradas terminan en `agotado`.
- *Alternativa descartada:* recalcular dentro de la transacción del pago. El pago ya toma `FOR SHARE` sobre esa fila (cierre de venta), y subirlo a `FOR UPDATE` con otros pagos sosteniendo `FOR SHARE` produce deadlocks.
- **Inventarios existentes:** la migración calcula su estado actual.
- **Feed:** `GET /internal/estado-venta?desde=&limite=`, fuera de los prefijos que expone el gateway, igual que `/internal/inventario`. Usa un índice por `estado_venta_at`, así que su costo depende de cuántos estados cambiaron, no de cuántas ventas hubo.

### 13. Una categoría por evento y géneros que dependen de ella

- **Categoría:** es el `tipo` que ya existe (`recital`, `teatro`, `deporte`, `festival`, `conferencia`, `otro`), uno por evento. No se renombra en la API ni en la base: solo la interfaz dice "Categoría".
- **Géneros:** tabla `generos` (`codigo`, `nombre`) y tabla `genero_tipos` (`genero`, `tipo`) con las categorías en las que se usa cada uno. Datos iniciales:

  | Categorías | Géneros |
  |---|---|
  | `recital`, `festival` | cumbia, rock, pop, folklore, tango, cuarteto, electrónica, jazz, clásica, reggae, trap, urbano |
  | `teatro` | drama, comedia, musical, infantil, stand-up, danza |
  | `deporte` | fútbol, básquet, vóley, rugby, tenis, automovilismo |
  | `conferencia` | tecnología, negocios, ciencia, educación, gastronomía |
  | `otro` | cualquiera (se resuelve en código, sin filas) |

- **Validación en `eventos`:** al crear o editar, cada género debe existir y estar admitido por la categoría resultante del evento; si no, 422 con el género que no corresponde. Al editar se valida la combinación final, así que cambiar solo la categoría también puede dar 422.
- **Consulta:** `GET /eventos/generos` devuelve cada género con sus categorías; con `?tipo=` filtra los que esa categoría admite.
- **En `descubrimiento`:** el catálogo de géneros con sus categorías se lee de `eventos` al arrancar y en cada reindexado, y alimenta el prompt, el diccionario y la validación (§4).
- *Por qué una tabla y no una columna `tipo` en `generos`:* un mismo género (rock, cumbia) se usa en recital y en festival.
- *Alternativa descartada:* géneros libres sin relación con la categoría. Permitiría "recital de fútbol" y el intérprete no podría deducir la categoría a partir del género.

## Risks / Trade-offs

- **[Riesgo] Un modelo local chico interpreta mal** (medido: §10) → El diccionario interpreta primero y del LLM solo se toma lo anclado en la búsqueda (§4), así que no empeora el resultado. Por eso el de por defecto es el de 3 mil millones, y no el de 1,5.
- **[Trade-off] El anclaje descarta también aciertos del LLM** (un género correcto cuyo texto libre repite las palabras) → Se prefiere no filtrar de más: un filtro equivocado esconde eventos, y uno faltante solo deja más resultados.
- **[Riesgo] Memoria:** Weaviate, `embeddings` y `llm` suman unos 3 a 4 GB → El LLM es opcional por perfil. En máquinas de 8 GB se recomienda un proveedor en la nube o `ninguno`.
- **[Riesgo] Primera vez lenta:** se bajan la imagen de embeddings y el modelo (~2 GB) → Queda documentado en el README. Después todo sale del volumen. Si la descarga se traba, reiniciar `llm` la retoma desde donde quedó.
- **[Riesgo] El índice va unos segundos atrás de `eventos` y de `ventas`** (consistencia eventual, intervalo de 10 s) → Es aceptable para descubrir eventos: un evento recién agotado puede verse como relacionado unos segundos, pero la compra siempre valida contra `ventas`.
- **[Riesgo] El recálculo posterior al commit falla** (el proceso se cae entre el pago y el recálculo) → El estado queda desfasado hasta la próxima venta o devolución de ese evento, que lo recalcula y lo corrige, porque el recálculo es idempotente. Se registra en el log.
- **[Riesgo] Cambios que no tocan la fila del evento quedan sin indexar** → `editar()` actualiza `actualizado_at` siempre. Un test cubre el cambio de solo participantes y solo géneros.
- **[Trade-off] Cambiar la relación género-categoría no revalida los eventos existentes** → La validación corre al crear y al editar. Un evento que quedó con un género que su categoría ya no admite se sigue mostrando, y se corrige en su próxima edición.
- **[Trade-off] Los recintos existentes quedan sin localidad** → Se informan vacíos y no filtran por localidad. Los datos de demo se regeneran con localidad.
- **[Riesgo] Con un proveedor en la nube, el texto de la búsqueda sale de la máquina** → Es solo ese texto, nunca datos del usuario. Queda documentado junto a la variable.

## Migration Plan

1. **Migración de `eventos`:**
   - tablas `generos` y `genero_tipos` (con datos iniciales, §13) y `evento_generos`;
   - `recintos.localidad` y `recintos.provincia`, que pueden ser nulas para los recintos existentes;
   - `eventos.actualizado_at`, que arranca en `now()`, con su trigger.

   Es compatible hacia atrás.
2. **Migración de `ventas`:** `estado_venta` y `estado_venta_at` en `inventario_eventos`, con un índice por `estado_venta_at`, calculando el estado de los inventarios existentes. También es compatible hacia atrás.
3. **Despliegue:** se agregan los contenedores. Al arrancar, `descubrimiento` crea la colección si no existe y hace la sincronización completa.
4. **Rollback:** se quitan los contenedores y el prefijo del gateway. Las migraciones de `eventos` y de `ventas` tienen `downgrade`.

## Open Questions

Se resuelven en la primera tarea y no cambian el diseño:
- el tag exacto de la imagen de embeddings multilingüe y la versión de Weaviate compatible con el cliente;
- las opciones exactas de `llama-server` para descargar desde Hugging Face y forzar JSON Schema.
