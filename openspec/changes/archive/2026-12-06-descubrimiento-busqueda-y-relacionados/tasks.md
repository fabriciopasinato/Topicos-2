# Tasks

## 1. Prueba técnica previa

- [x] 1.1 Fijar las versiones de las imágenes: Weaviate compatible con `weaviate-client` v4, la imagen de inferencia con el modelo multilingüe paraphrase-multilingual-MiniLM-L12-v2 y `llama.cpp` server. Verificar levantándolas solas en la red interna: Weaviate responde `/v1/.well-known/ready`, `embeddings` devuelve un vector de 384 dimensiones para un texto en español, y `llama-server` baja `Qwen/Qwen2.5-1.5B-Instruct-GGUF` (Q4_K_M) desde Hugging Face y responde un `chat/completions` con `response_format` JSON Schema que respeta el esquema. Anotar las versiones, las opciones y la RAM medida en el design (§9).

## 2. Infraestructura

- [x] 2.1 `docker-compose.yml`:
  - servicios `descubrimiento`, `weaviate`, `embeddings` y `llm` (este último con `profiles: [llm-local]`), **sin `ports`**;
  - volúmenes `weaviate_datos` y `llm_modelos`;
  - healthchecks, `restart: unless-stopped` y `depends_on` según el design §9 (`llm` con `required: false`);
  - el gateway sin dependencia de `descubrimiento`.

  Verificar:
  - `docker compose config` es válido;
  - con `COMPOSE_PROFILES=llm-local` aparecen los cuatro servicios, y sin el perfil `llm` no se crea;
  - `docker compose ps` muestra puertos publicados solo en `frontend` y `gateway`.
- [x] 2.2 `.env.example` con `COMPOSE_PROFILES`, `LLM_PROVEEDOR`, `LLM_MODELO`, `LLM_URL`, `LLM_API_KEY`, `LLM_TIMEOUT_S`, `LLM_LOCAL_REPO`, `LLM_LOCAL_ARCHIVO`, `SYNC_INTERVALO_S`, `DESCUBRIMIENTO_URL`, `RATE_LIMIT_BUSQUEDA` y `UMBRAL_ULTIMAS`, más los tres modos del LLM comentados (local, nube, ninguno). Verificar que un clon nuevo con `cp .env.example .env` levanta todo healthy sin editar nada.

## 3. Catálogo de eventos: géneros, localidad y cambios para el índice

- [x] 3.1 Migración Alembic en `eventos`:
  - tablas `generos` (código y nombre) y `genero_tipos` (género y categoría), con los datos iniciales de la tabla del design §13, y `evento_generos`;
  - `recintos.localidad` y `recintos.provincia`, que pueden ser nulas;
  - `eventos.actualizado_at`, que arranca en `now()`, con un trigger `BEFORE UPDATE`;
  - `downgrade` completo.

  Verificar con el test de migraciones: sube y baja, el trigger actualiza `actualizado_at` en un `UPDATE` directo en SQL, y `rock` queda asociado a `recital` y `festival`.
- [x] 3.2 Modelos y esquemas:
  - `EventoIn` y `EventoPatch` con `generos` (de 0 a 5, del catálogo, sin repetidos);
  - validación en el servicio de que cada género esté admitido por la categoría final del evento (`otro` admite todos), también cuando la edición cambia solo la categoría; 422 con el género que no corresponde;
  - `RecintoIn` con `localidad` y `provincia` obligatorias (las 24 jurisdicciones);
  - las respuestas de cartelera y detalle con géneros, localidad y provincia;
  - `GET /eventos/generos` público, con las categorías de cada género y filtro opcional `?tipo=`;
  - `editar()` actualiza `actualizado_at` aunque solo cambien participantes o géneros.

  Verificar con tests de integración los escenarios de la spec: alta con géneros, género inexistente, 6 géneros, `recital` con `futbol` (422), edición de `recital` con `rock` a `teatro` (422), `otro` con cualquier género, géneros de `teatro` con `?tipo=`, recinto sin localidad o con provincia inválida, recinto viejo con localidad vacía, y cambio de solo géneros que mueve `actualizado_at`.
- [x] 3.3 `GET /internal/indice?desde=&limite=`: devuelve los eventos con `actualizado_at >= desde`, ordenados por `(actualizado_at, id)`, con todos los campos que indexa el design §3, el estado incluido. Fuera del prefijo que expone el gateway. Verificar con tests: cambios desde un instante, cancelación confirmada por el cron que aparece en la consulta, paginado con `limite`, y que el gateway responde 404 a esa ruta.

## 4. Estado de venta en ventas

- [x] 4.1 Migración Alembic en `ventas`:
  - `inventario_eventos.estado_venta` (`disponible` | `ultimas` | `agotado`, con un CHECK) y `estado_venta_at`, con un índice;
  - cálculo del estado de los inventarios existentes, contando tickets `vendido` contra el total;
  - `downgrade` completo.

  Verificar con el test de migraciones: sube y baja, y un inventario con todo vendido queda `agotado`.
- [x] 4.2 Recálculo del estado de venta (design §12): transacción corta después del commit de `pagar()` y de `aprobar_devolucion()`, con `FOR UPDATE` sobre la fila de `inventario_eventos`, que cuenta solo tickets `vendido` (umbral `UMBRAL_ULTIMAS`, 0,9 por defecto) y actualiza `estado_venta_at` solo si cambió el estado. Si falla, se registra en el log sin afectar la respuesta del pago. Verificar con tests:
  - se paga la última entrada → `agotado`;
  - reservas sin pagar no cuentan;
  - devolución de un agotado → `ultimas`;
  - una venta que no cambia el estado no mueve `estado_venta_at`;
  - **test de concurrencia:** dos pagos simultáneos de las dos últimas entradas terminan en `agotado`.
- [x] 4.3 `GET /internal/estado-venta?desde=&limite=`: eventos con `estado_venta_at >= desde`, ordenados por `(estado_venta_at, evento_id)`, fuera de los prefijos que expone el gateway. Verificar con tests: cambios desde un instante, muchas ventas sin cambio de estado que no aparecen, paginado con `limite`, y 404 a través del gateway.

## 5. Servicio descubrimiento: base e índice

- [x] 5.1 Esqueleto de `services/descubrimiento`:
  - FastAPI, configuración por variables de entorno y Dockerfile;
  - clientes de Weaviate (crea la colección `Evento` con `vectorizer: none` si no existe), de `embeddings` y de Redis (fail-open);
  - `GET /health`: 200 solo si Weaviate responde. Informa el estado del LLM y de Redis, y si el modelo de embeddings difiere del guardado en el índice.

  Verificar con tests de los escenarios de salud.
- [x] 5.2 Sincronización periódica de los dos feeds (design §2):
  - tarea de fondo cada `SYNC_INTERVALO_S` que lee `/internal/indice` de `eventos` y `/internal/estado-venta` de `ventas`, con un cursor por fuente en Redis;
  - si una fuente falla, su cursor no avanza y la otra se aplica igual;
  - upsert con `uuid5(evento_id)`, que gana el `actualizado_at` mayor;
  - el estado de venta actualiza solo `estado_venta` y `estado_venta_at`, sin recalcular el vector. Si el evento todavía no está indexado, se guarda pendiente; gana el `estado_venta_at` mayor;
  - borra del índice los eventos `borrador` y `cancelado`;
  - incrementa `desc:indice:version` cuando hubo cambios.

  Verificar con tests (con `eventos` y `ventas` falsos y un embedder falso determinístico):
  - evento publicado que entra y evento cancelado que sale;
  - evento agotado que actualiza su estado sin recalcular el vector;
  - estado que llega antes que el evento;
  - `ventas` caído mientras los cambios de `eventos` se aplican igual;
  - cursor perdido que resincroniza todo;
  - dos sincronizaciones concurrentes que dejan una sola copia;
  - con muchas ventas, una consulta a `ventas` por ciclo.
- [x] 5.3 Comando `python -m app.reindexar`: borra la colección, la recrea y sincroniza los dos feeds desde cero, guardando el nombre del modelo de embeddings. Verificar con un test de integración contra Weaviate.

## 6. Interpretación de la búsqueda

- [x] 6.1 Esquema de la interpretación y resolutor de fechas:
  - convierte `hoy`, `manana`, `este_finde`, `esta_semana`, `proximo_finde`, `este_mes` y `fecha` en rangos, en `America/Argentina/Buenos_Aires`;
  - validación contra el catálogo: localidades del índice, y categorías y géneros (con sus categorías) leídos de `GET /eventos/generos`, con normalización y coincidencia aproximada de localidad;
  - deducción de categorías a partir de los géneros cuando no vino ninguna, y descarte de los géneros que las categorías interpretadas no admiten (design §4). La usan los dos intérpretes.

  Verificar con tests unitarios: "este finde" un jueves, cambios de mes, valores fuera del catálogo descartados y en el log, "cumbia" → `recital` y `festival`, "stand-up" → `teatro`, y "teatro de fútbol" → `teatro` sin géneros.
- [x] 6.2 `InterpreteDiccionario`: reconoce localidades, géneros, categorías con sus sinónimos y expresiones de fecha, y el resto queda como texto. Verificar con tests de la spec ("rock en La Plata", "teatro este finde", "stand-up en La Plata" con la categoría deducida).
- [x] 6.3 `InterpreteLLM` con dos clientes:
  - local y OpenAI: `httpx` hacia `/chat/completions` con `response_format` JSON Schema;
  - Anthropic: SDK `anthropic`, modelo por defecto `claude-opus-5-5`, salida estructurada, `effort: low` y `fallbacks: "default"`.

  En los dos: prompt con la fecha de hoy, las listas cerradas, ejemplos y el texto del usuario delimitado; timeout `LLM_TIMEOUT_S`; ante timeout, error, `refusal` o JSON inválido, se usa el diccionario. Verificar con tests usando transportes falsos: respuesta válida, timeout, error, valor fuera del catálogo y texto con instrucciones. Nunca se llama a un proveedor real en los tests.
- [x] 6.4 Interpretación híbrida (design §4, agregada después de la evaluación de 12.4): el diccionario primero y el LLM solo completa lo anclado en la búsqueda (fecha con referencia temporal y llevada al futuro, localidad parecida a palabras de la búsqueda, géneros si el diccionario no encontró, nada si el modelo no explicó ninguna palabra). El diccionario reconoce además "el 5 de enero". Verificar con tests: el diccionario alcanza y no se consulta, lo del diccionario no se cambia, fecha inventada descartada, localidad mal escrita corregida, modelo que no explica nada, y el respaldo de 5 minutos solo cuando el LLM falla.

## 7. Búsqueda, relacionados y cache

- [x] 7.1 `GET /descubrimiento/buscar?q=&localidad=&desde=&hasta=&tipos=&generos=&interpretar=`:
  - con `interpretar=true` (por defecto) interpreta `q`;
  - con filtros explícitos y `interpretar=false` los usa tal cual;
  - búsqueda híbrida filtrada (solo BM25 si `embeddings` no responde);
  - responde `{interpretacion, interpretacion_por, resultados}` con los datos de cada evento para mostrarlo, incluido su `estado_venta`;
  - los resultados `agotado` van al final, en su orden relativo (design §3);
  - 422 si `q` está vacío o pasa los 300 caracteres.

  Verificar con tests de integración contra Weaviate, con el embedder falso, para los escenarios de la spec: coincidencia, eventos de otra localidad excluidos, no visibles excluidos, orden, agotados al final, sin resultados, quitar un filtro y modelo caído.
- [x] 7.2 `GET /descubrimiento/eventos/{id}/relacionados`: `near_object`, futuros, sin agotados y sin el propio evento, hasta 6, con su `estado_venta`; 404 si no está en el índice. Verificar con tests: el recital parecido aparece antes que la obra de teatro, un relacionado agotado no aparece, y 404.
- [x] 7.3 Cache en Redis según el design §7 (interpretación por fecha, proveedor y modelo; resultados y relacionados por versión del índice; fail-open). Verificar con tests: una búsqueda repetida no llama al LLM, una sincronización con cambios invalida los relacionados, "hoy" se reinterpreta otro día, y con Redis caído se responde sin cache.

## 8. Gateway

- [x] 8.1 Prefijo `descubrimiento` (`DESCUBRIMIENTO_URL`), rutas públicas (`GET` de búsqueda y de relacionados) y grupo de rate limit `busqueda` (`RATE_LIMIT_BUSQUEDA`, 30 por minuto). Verificar con tests del gateway: ruteo, rutas públicas sin token, 429 en la búsqueda 31 mientras los relacionados siguen respondiendo, y `/api/descubrimiento/internal/...` que responde 404.

## 9. Frontend

- [x] 9.1 Buscador en la cartelera y página `/buscar?q=`, con la interpretación como pastillas que se pueden quitar, incluidas las categorías deducidas (quitar una vuelve a buscar con `interpretar=false`), las etiquetas "Agotado" y "Últimas entradas" en los resultados, y un estado vacío. Verificar con tests de Vitest y MSW: ver la interpretación con la categoría deducida, quitar un filtro, las etiquetas de disponibilidad y búsqueda sin resultados.
- [x] 9.2 Sección «Relacionados» en el detalle del evento, con la etiqueta "Últimas entradas" cuando corresponde, que no aparece si el servicio falla o viene vacía. Verificar con tests: se muestran y llevan a su detalle, y con `descubrimiento` caído el evento se ve normal.
- [x] 9.3 Formularios del owner:
  - en crear y editar evento, primero la categoría y después un selector de géneros (hasta 5) con solo los que esa categoría admite (`GET /eventos/generos?tipo=`); al cambiar la categoría se quitan los géneros que dejan de corresponder, con un aviso;
  - localidad y provincia en el alta de recinto;
  - la etiqueta "Tipo" pasa a "Categoría" en el formulario, la cartelera y sus filtros (la API sigue usando `tipo`).

  Verificar con tests del formulario (géneros filtrados por categoría y cambio de categoría que quita géneros) y con los de la gestión de eventos que ya existen, actualizando los que buscan el texto "Tipo".

## 10. Evaluación de la interpretación

- [x] 10.1 `services/descubrimiento/evaluacion/busquedas.yaml` con 30 casos (20 con el vocabulario del diccionario y 10 frases libres) (texto, fecha de referencia y filtros esperados) y el comando `python -m app.evaluar [--proveedor ...]`, que reporta aciertos por campo, casos fallidos y tiempo medio. Verificar con un test del evaluador con un intérprete falso, y corriéndolo con `--proveedor diccionario`.
- [x] 10.2 Evaluar el modo híbrido con Qwen2.5-3B y elegir el modelo local por defecto (design §10): 3B (25/30, ~2 GB de RAM). Cambiar los valores por defecto en `docker-compose.yml`, `.env.example` y `config.py`, con 30 minutos de gracia en el `healthcheck` de `llm` para la descarga, y documentar el de 1.5B como alternativa liviana.

## 11. CI, documentación y datos de demo

- [ ] 11.1 CI: sumar `services/descubrimiento` a la matriz de pytest, con un servicio Weaviate sin módulos y sin LLM, y mantener los tests del frontend. Verificar que el workflow pasa en el PR.
- [x] 11.2 Documentación:
  - README con los modos del LLM, cómo cambiar de modelo, la RAM recomendada, la primera descarga y los comandos `evaluar` y `reindexar`;
  - `docs/arquitectura.md` con el diagrama, los servicios, la tabla de comunicaciones, el estado de venta y las decisiones, incluido el criterio outbox o feed con cursor;
  - una entrada en `docs/bitacora.md`.

  Verificar que los comandos documentados funcionan tal como están escritos.
- [x] 11.3 `scripts/cargar_datos_demo.py` carga recintos con localidad y provincia y eventos con géneros acordes a su categoría, incluido un recital de cumbia en La Plata para la fecha de la demo. Verificar corriéndolo contra el stack.

## 12. Verificación integral

- [x] 12.1 Correr todas las suites (auth, eventos, ventas, gateway, descubrimiento y frontend) y el build.
- [x] 12.2 Levantar el stack en modo local y probar a mano: "qué eventos de cumbia hay hoy en la plata", quitar un filtro, los relacionados en un detalle, un evento recién publicado que aparece en la búsqueda, y un evento que se agota comprando todas sus entradas, que en menos de 10 s deja de aparecer en los relacionados y pasa al final de la búsqueda.
- [x] 12.3 Repetir sin el perfil `llm-local` y con `LLM_PROVEEDOR=ninguno`: el contenedor `llm` no existe y la búsqueda funciona por diccionario.
- [x] 12.4 Correr la evaluación con Qwen2.5-1.5B y anotar el resultado en la bitácora.
- [x] 12.5 Confirmar que el host solo tiene publicados los puertos de `frontend` y `gateway`.

## Workflow follow-up

- Archivar el change con `/opsx:archive`.
- Siguiente change: «Para vos», con las señales de compras, vistas y búsquedas.
- El usuario crea la rama desde `dev` (`feature/descubrimiento-busqueda`), hace add, commit, push y el PR a `dev`.
