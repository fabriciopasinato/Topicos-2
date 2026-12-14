# Bitácora de documentación

Registro cronológico del proyecto Tik-quet: qué se hizo, qué se decidió y por qué, qué problemas aparecieron, cuándo y con qué evidencia. La autoría y las aprobaciones están en cada PR. Va de lo más viejo a lo más nuevo, agrupado por etapa. Cada entrada es un hito (un PR mergeado, un change de OpenSpec o un conjunto de commits relacionados), no un commit.

No es la bitácora HTTP del gateway (`gateway/app/bitacora.py`), que registra cada solicitud en `gateway_db`. Esta es documentación del proceso.

**Regla:** cada PR que cierra un hito suma su entrada en este archivo. Las fechas son las del merge según `git log`. Los detalles de diseño quedan en el `design.md` de cada change; acá solo se resumen y se enlazan. La arquitectura vigente está en [`arquitectura.md`](arquitectura.md).

Plantilla para una entrada nueva:

```markdown
### AAAA-MM-DD — Título corto (PR #N)
- **Hecho:** qué se entregó, en 1 o 2 líneas.
- **Decisiones:** cada decisión clave con su porqué y el link a la sección del design.md.
- **Problemas:** solo si hay evidencia (commits fix, review del PR, change de corrección).
- **Evidencia:** PR, change archivado, commits.
```

---

## Puesta en marcha

### 2026-11-07 — Repositorio, OpenSpec y flujo de ramas (PR #4, #5, #10 a #13)
- **Hecho:** se configuró OpenSpec con el contexto del proyecto (`openspec/config.yaml`: stack, etapas, reglas de testing y de ramas) y un workflow de CI que solo deja abrir PR a `main` desde `dev`. Se probó el flujo con PRs de prueba y se sumó `.agents/skills.json`.
- **Decisiones:** ramas permanentes `main` (entregable) y `dev` (integración), todo trabajo entra por PR a `dev`, y un change de OpenSpec por etapa ([config.yaml](../openspec/config.yaml)).
- **Evidencia:** commits `76bd0cb`, `5e960cf`, `01a2696`; PR #4, #5, #10, #11, #12, #13.

## Etapa I — Arquitectura base y core

### 2026-11-07 — Arquitectura base y core (PR #14, archivado en PR #16)
- **Hecho:** docker-compose con red interna, un PostgreSQL con una base por servicio, gateway (JWT, rate limit, bitácora), auth, eventos, ventas, frontend React y CI de tests. El change se archivó el 2026-11-09 y creó las 5 specs principales.
- **Decisiones:**
  - Solo frontend y gateway publican puertos; el aislamiento lo da no publicar puertos, no una segunda red ([design §1](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#1-topología-una-red-interna-y-puertos-publicados-solo-en-el-borde)).
  - Eventos define el inventario y ventas es la única fuente de verdad de lo vendido, para no partir la regla de no sobreventa entre dos bases ([design §10](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#10-propiedad-del-inventario-eventos-define-ventas-vende)).
  - Rate limit de ventana fija en Redis, compartido entre réplicas, con fail-open si Redis cae ([design §7](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#7-rate-limit-con-ventana-fija-en-redis)).
  - Bitácora HTTP escrita en `gateway_db` antes de responder, no en archivos, para que el gateway siga siendo stateless ([design §8](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#8-bitácora-síncrona-en-gateway_db)).
  - JWT de acceso validado localmente y refresh token opaco con rotación atómica ([design §9](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#9-tokens-acceso-jwt-corto-y-refresh-token-rotativo)).
- **Evidencia:** PR #14 (`1d8de59`, `435a0ae`), PR #15 (`dev` → `main`), PR #16 (`409cc73`), [change archivado](../openspec/changes/archive/2026-11-09-etapa-1-core/proposal.md).

### 2026-11-22 — Catálogo ampliado y ciclo de vida de eventos (PR #18)
- **Hecho:** tipo, organizador, participantes y descripción del evento; cancelar, reprogramar y borrar; `finalizado` calculado; cartelera con filtros; contenedor `eventos-cron`; pantallas del event owner. Ventas recibe la fecha de inicio y cierra la venta de eventos cancelados o iniciados.
- **Decisiones:**
  - Reprogramar y cancelar un evento publicado pasan por un outbox con versión por evento: los reintentos son idempotentes y toleran el desorden ([design §5](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#5-outbox-de-operaciones-hacia-ventas)).
  - El reintento corre en un proceso propio (`eventos-cron`) y no dentro de la API, para que no se duplique por réplica; corta el ciclo si ventas no responde ([design §6](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#6-proceso-eventos-cron)).
  - `finalizado` se calcula con el reloj de PostgreSQL en lugar de guardarse, para que no quede desfasado ([design §4](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#4-estado-guardado-y-estado-calculado)).
  - Tipos de evento en una tabla, para agregar tipos por migración sin tocar código ([design §3](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#3-tipos-de-evento-en-una-tabla-con-el-código-como-clave)).
- **Evidencia:** PR #18 (`09fbc3d` a `d7f0705`), [change archivado](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/proposal.md).

### 2026-11-23 — Devoluciones de tickets en ventas (PR #19, archivado en PR #22)
Alcance de la Etapa III según `openspec/config.yaml`, hecho durante la Etapa I.
- **Hecho:** el cliente pide la devolución de un ticket pagado y el administrador la aprueba o rechaza; al aprobar, el asiento o el cupo de zona vuelve a estar disponible. Pantallas "Mis compras" y `/admin/devoluciones`.
- **Decisiones:**
  - La devolución apunta a `orden_item_id` y las reservas pagadas se leen desde `orden_items`, así un ticket devuelto se puede revender sin borrar la compra original ([design §1](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#1-vincular-devoluciones-a-orden_item_id-y-preservar-reservas-pagadas-desde-orden_items)).
  - Índice único parcial en PostgreSQL contra solicitudes duplicadas bajo concurrencia ([design §2](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#2-unicidad-parcial-en-postgresql-para-evitar-solicitudes-duplicadas-bajo-concurrencia)).
  - Aprobar y rechazar con UPDATE condicional atómico, seguro con dos administradores a la vez ([design §5](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#5-actualización-condicional-atómica-en-aprobación-y-rechazo)).
  - Un evento cancelado habilita la devolución aunque ya haya pasado su fecha; uno finalizado no ([design §4](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#4-reglas-frente-al-ciclo-de-vida-del-evento-inventario_eventos)).
- **Problemas:** la review del PR #19 encontró 7 hallazgos; los 2 importantes eran que un ticket devuelto desaparecía de la reserva original y que el listado del admin podía mostrar el resultado de un filtro anterior. Se corrigieron en `c24dce2` y se actualizó el change. Aparte, `4418074` corrigió que las respuestas de error salían sin headers CORS.
- **Evidencia:** PR #19 (`36308bd`, `adf906a`, `c24dce2`, `4418074`), PR #22 (`749a1be`), [change archivado](../openspec/changes/archive/2026-11-23-ventas-devoluciones/proposal.md).

### 2026-11-23 — Cuentas, perfil y recuperación en auth (PR #17)
- **Hecho:** registro con datos personales y verificación por email, política de contraseñas, bloqueo al quinto intento fallido, recuperación de contraseña, perfil, administración de cuentas, revocación inmediata de tokens y Mailpit para los emails de desarrollo. El change se archivó el 2026-11-10.
- **Decisiones:**
  - Revocación inmediata con una marca en Redis que el gateway consulta, en lugar de llamar a auth en cada request, para que el sistema siga funcionando con auth caído ([design §8](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md#8-revocación-inmediata-con-redis)).
  - El login solo revela el estado de la cuenta a quien conoce la contraseña ([design §3](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md#3-login-sin-revelar-qué-cuentas-existen)).
  - Mailpit sin puertos publicados, porque la bandeja contiene links de restablecimiento ([design §7](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md#7-servidor-de-email-de-desarrollo-mailpit)).
- **Problemas:** la review del PR (8 hallazgos) dio lugar a la entrada siguiente.
- **Evidencia:** PR #17 (`fbef893`, `9488316`, `2b5a6ef`), [change archivado](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/proposal.md).

### 2026-11-23 — Correcciones de la review de auth (PR #17)
- **Hecho:** dos changes de corrección dentro del mismo PR. `auth-correcciones-review` resolvió los 8 hallazgos de la primera review, con un test por punto. `auth-perfil-parcial-y-cartelera` resolvió dos problemas del frontend que encontró la segunda revisión.
- **Decisiones:**
  - El frontend no manda token a las 7 rutas públicas de auth y renueva el token en las protegidas; el gateway no cambia ([design §1](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md#1-rutas-públicas-de-auth-como-lista-explícita-en-el-frontend), [§2](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md#2-el-gateway-no-cambia)).
  - Una cuenta bloqueada recibe siempre el 401 genérico, para no confirmar la contraseña ([design §4](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md#4-login-el-estado-se-evalúa-después-de-la-contraseña-con-respuestas-iguales-para-bloqueada)).
  - El perfil envía solo los campos modificados, en vez de aflojar la validación del backend ([design §1](../openspec/changes/archive/2026-11-23-auth-perfil-parcial-y-cartelera/design.md#1-el-perfil-envía-solo-los-campos-modificados)).
- **Problemas:** perfil y administración cerraban la sesión en vez de renovar el token; un token revocado rompía el link de restablecimiento; el cambio de contraseña podía revocar la sesión recién emitida; owners y admins no podían guardar su perfil; la cartelera llevaba al login con la sesión revocada.
- **Evidencia:** PR #17 (`114aa30`, `6f9b22f`, `0b6e9eb`), changes archivados [auth-correcciones-review](../openspec/changes/archive/2026-11-22-auth-correcciones-review/proposal.md) y [auth-perfil-parcial-y-cartelera](../openspec/changes/archive/2026-11-23-auth-perfil-parcial-y-cartelera/proposal.md).

### 2026-11-23 — Script de datos de demo (PR #21)
- **Hecho:** `scripts/cargar_datos_demo.py` carga usuarios, recintos y 9 eventos en todos los estados.
- **Decisiones:** carga por la API y no por SQL, para que cada evento publicado llegue a ventas con su inventario; se corre a mano y es idempotente (PR #21).
- **Evidencia:** PR #21 (`742f591`); el PR #20, con el mismo contenido, se cerró sin mergear.

### 2026-12-02 — Marca y mockups (PR #23)
- **Hecho:** entra al repo el manual de marca Tik-quet (`docs/marca/`) y un prototipo navegable de todas las pantallas por rol, en escritorio y celular, con su PDF (`docs/mockups/`). No cambia la app.
- **Decisiones:**
  - Una página HTML responsive por pantalla, no dos dibujos, para que las versiones no se desincronicen ([design §1](../openspec/changes/archive/2026-11-29-mockups-pantallas/design.md#1-una-página-html-responsive-por-pantalla-no-dos-dibujos)).
  - Los tokens de la marca viven en un solo CSS, base para aplicarla después al frontend ([design §2](../openspec/changes/archive/2026-11-29-mockups-pantallas/design.md#2-tokens-de-la-marca-en-una-hoja-de-estilos-compartida)).
  - PDF generado con Playwright, la misma herramienta que el manual ([design §6](../openspec/changes/archive/2026-11-29-mockups-pantallas/design.md#6-generación-del-pdf-con-playwright-igual-que-el-manual)).
- **Evidencia:** PR #23 (`0159163`), [change archivado](../openspec/changes/archive/2026-11-29-mockups-pantallas/proposal.md).

### 2026-12-02 — Inventario reenviado con otro contenido (PR #24)
- **Hecho:** ventas compara el inventario reenviado con el guardado: si es igual no hace nada, si cambió y nunca hubo reservas lo reemplaza, y si hubo reservas responde 409. Eventos informa ese 409 en lugar de un 503.
- **Decisiones:** "tuvo reservas" es estricto (alcanza una cancelada o vencida), para no borrar tickets que alguna vez se reservaron; la comparación toma `FOR UPDATE` sobre la fila del evento (PR #24).
- **Problemas:** el design de la Etapa I suponía que reintentar la publicación tras un timeout era idempotente y lo corregía, pero ventas ignoraba un reenvío con otro contenido y seguía vendiendo el inventario viejo. En la revisión del fix (`cc9347a`) se agregó la validación de precio y fecha, porque un precio inválido daba 500.
- **Evidencia:** PR #24 (`85be7e5`, `cc9347a`); specs `ventas/compra-concurrencia` y `eventos/catalogo-zonas` actualizadas.

### 2026-12-03 — Integración de `dev` en `main` (PR #25)
- **Hecho:** pasa a `main` todo lo integrado desde el PR #15: auth, eventos, devoluciones, script de demo, marca y mockups, y el fix de inventario.
- **Evidencia:** PR #25 (`70ec726`).

### 2026-12-04 — Correcciones de seguridad de la revisión del 2026-12-02 (PR #26, #27, #28)
- **Hecho:** se corrigieron los hallazgos más graves que seguían abiertos de una revisión de seguridad sobre `dev`: el acceso a `/internal/*` de ventas a través del gateway (S1, con el bypass del rate limit S3, misma causa), un login en curso que sobrevivía al restablecimiento de contraseña (S2) y un 500 con fechas sin zona horaria (M1). Cada PR pasó por una revisión independiente y por pruebas de mutación antes del merge.
- **Decisiones:**
  - Gateway: las rutas reenviadas se validan con una **lista blanca de caracteres** (rechazo por defecto), no con una lista negra de `.` y `..`, que dejaba pasar variantes como `..;`, `\` o unicode. Se descartó declarar en el gateway una lista blanca de rutas por endpoint, por costo de mantenimiento. La alternativa más robusta, un **secreto compartido entre servicios en `/internal/*`**, queda para después: protegería esas rutas aunque apareciera otra forma de colarse por la ruta.
  - Auth: los UPDATE de login y de cambio de contraseña se condicionan al hash verificado y al estado activo, y todas las operaciones toman la fila de `users` primero. Así se cierra la carrera y, de paso, desaparece un deadlock que ya existía entre restablecimiento y bloqueo por admin.
  - Fechas: las fechas de entrada exigen zona horaria (`AwareDatetime`) en eventos y en ventas.
  - Criterio para las specs: un fix puede agregar escenarios a un requirement existente; cambiar un requirement exige un change de OpenSpec (ver `CONTRIBUTE.md`).
- **Problemas:** el error del gateway apareció al documentar la arquitectura (`arquitectura.md`): los endpoints `/internal/*` no tenían autenticación y confiaban en que el gateway nunca los reenviara. Se reprodujo contra el entorno levantado (un cliente canceló un evento ajeno).
- **Evidencia:** PR #26, #27, #28.

## Etapa II — Recomendación y cache

### 2026-12-06 — Búsqueda en lenguaje natural, relacionados y cache (PR pendiente)
- **Hecho:** servicio nuevo `descubrimiento` con Weaviate, un contenedor de embeddings y un LLM local opcional (llama.cpp). Búsqueda en lenguaje natural con filtros visibles y quitables, eventos relacionados en el detalle, cache en Redis. En eventos: géneros por categoría (hasta 5 por evento) y localidad y provincia del recinto. En ventas: estado de venta (`disponible`, `ultimas`, `agotado`). Change `descubrimiento-busqueda-y-relacionados`.
- **Decisiones:**
  - El índice se alimenta con **feeds con cursor** (eventos y ventas exponen qué cambió; `descubrimiento` pregunta cada 10 s), no con outbox. Criterio: outbox cuando el destino tiene que aplicar el cambio; feed cuando arma una vista derivada que se puede reconstruir ([design §2](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)). El cursor relee 30 s hacia atrás y pagina por `(instante, id)` para no perder transacciones lentas ni empates.
  - El LLM **solo llena un esquema cerrado** (localidad, cuándo, categorías, géneros, texto). El código valida contra el catálogo, resuelve "hoy" o "este finde" a fechas y deduce la categoría desde el género ([design §4-6](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)).
  - **El diccionario primero y el LLM solo completa**, decidido después de la evaluación (ver Problemas): se consulta al LLM solo si quedan palabras sin reconocer, y de su respuesta se toma solo lo anclado en esas palabras. No puede cambiar lo que encontró el diccionario ni poner una fecha si la búsqueda no tiene una referencia temporal ([design §4](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)).
  - Imagen de embeddings **propia** (fastembed, 971 MB): la de inferencia de Weaviate ocupaba 21 GB ([design §3](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)).
  - Ningún contenedor nuevo publica puertos. El gateway tiene un timeout propio de 20 s para `descubrimiento`, porque el LLM local tarda más que los 5 s del resto.
- **Problemas:**
  - El borrado de Weaviate responde 204 aunque el objeto no exista, y subía la versión de la cache en cada ciclo: se verifica que exista antes de borrar.
  - Una interpretación guardada antes de que una localidad entrara al índice quedaba 24 h sin esa localidad: la clave de la cache incluye una huella del catálogo.
  - Evaluación de la interpretación con 20 búsquedas de ejemplo (`evaluacion/busquedas.yaml`): el diccionario acertó todos los campos en 19 (95 %, instantáneo) y Qwen2.5-1.5B local, interpretando todo, en 5 (25 %, 5,4 s de promedio): inventaba fechas que la búsqueda no dice y elegía mal la categoría. Como esos casos usan el vocabulario del diccionario, se sumaron 10 frases libres. Con los 30 casos y el modo híbrido: diccionario solo 22/30, híbrido con Qwen2.5-1.5B 23/30 (1,7 s de media; consulta al modelo en 14 casos y completa filtros en 2). El híbrido nunca queda peor que el diccionario, pero el modelo chico aporta poco. Con Qwen2.5-3B: 25/30 (5,5 s cuando se lo consulta, ~2 GB de RAM); ya no inventa fechas, y en 2 de los 5 casos que fallan propuso el género correcto pero el anclaje lo descartó porque repitió la frase en el texto libre. Se eligió Qwen2.5-3B como modelo local por defecto; el de 1.5B queda documentado para máquinas con poca RAM ([design §10](../openspec/changes/archive/2026-12-06-descubrimiento-busqueda-y-relacionados/design.md)).
- **Evidencia:** change `descubrimiento-busqueda-y-relacionados` (design §9 con la prueba técnica de memoria), `python -m app.evaluar`.

### 2026-12-06 — Recomendaciones «Para vos» (mismo PR que la búsqueda, pendiente)
- **Hecho:** sección «Para vos» arriba de la cartelera para el cliente con sesión, con el motivo de cada recomendación. Aviso de vista al abrir el detalle de un evento publicado. Bloque «Tu historial» en «Mi perfil», con conteos y borrado. Base nueva `descubrimiento_db` y feed interno `/internal/compras` en `ventas`. Change `para-vos-recomendaciones`, en la misma rama y el mismo PR que la búsqueda para no esperar dos merges.
- **Decisiones:**
  - Las señales viven en **una base propia de `descubrimiento`** y no en Redis: las vistas y las búsquedas no existen en otro servicio, así que perderlas por un desalojo de la cache no es aceptable ([design §1](../openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md)).
  - Las compras llegan por **un feed más con cursor** desde `ventas`, con un identificador por movimiento (`o:<orden>:<evento>` o `d:<devolución>`) e `INSERT ... ON CONFLICT DO NOTHING`. Así, releer el feed no duplica nada y recomendar no depende de que `ventas` responda. Se arma desde `orden_items` y no desde `tickets.orden_id`, porque un ticket devuelto pierde su orden ([design §2](../openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md)).
  - **Sin LLM:** el perfil es el promedio ponderado de los vectores de lo comprado y visto. Pesos: compra 3, vista de 1 a 2, la mitad cada 30 días. Más afinidad por género y localidad, que incluye las búsquedas. Resultado explicable y determinista ([design §5](../openspec/changes/archive/2026-12-06-para-vos-recomendaciones/design.md)).
  - De las búsquedas se guardan **solo los filtros interpretados**, nunca el texto. El cliente ve y borra su historial, y las señales de más de 180 días se borran solas.
  - El script de inicialización de PostgreSQL pasó a ser **idempotente** (crea usuarios y bases solo si faltan) para poder crear `descubrimiento_db` en volúmenes existentes sin `down -v`.
- **Problemas:**
  - Recomendar un evento ya visto daba motivos como "Porque viste X" sobre el mismo X: lo ya visto también se excluye.
  - Un evento que empieza no cambia la versión del índice, y la respuesta en cache podía seguir mostrándolo hasta 10 minutos: al leer la cache se descartan los que ya empezaron.
- **Evidencia:** change `para-vos-recomendaciones`; tests `test_para_vos.py`, `test_recomendaciones.py`, `test_senales.py` (descubrimiento) y `test_feed_compras.py` (ventas).

### 2026-12-14 — Entradas con datos del evento y QR rotativo (PR pendiente)
- **Hecho:** en «Mis compras» cada entrada muestra el evento, el recinto con su localidad, el sector y la zona, y las vigentes llevan un QR que cambia cada 5 minutos, con cuenta regresiva y vista ampliada para escanear. Endpoint nuevo `GET /ventas/compras/qr` y migración `0006` con el secreto de cada ítem comprado. Change `ventas-tickets-con-qr`.
- **Decisiones:**
  - Los datos del evento **los pide el frontend a `eventos`**, una vez por evento: ventas no los usa en ninguna regla, así que copiarlos sumaba contrato y migración sin ganar nada.
  - El código es un **HMAC del secreto de la compra y del número de ventana**, alineada al reloj: todas las entradas cambian a la vez y alcanza con una consulta por ventana. No se guardan códigos, se recalculan para verificar.
  - El secreto es **por ítem comprado (`orden_items`) y no por ticket**: el ticket es el asiento del inventario y puede revenderse tras una devolución; con el secreto en la compra, la reventa invalida los códigos anteriores sin rotar nada.
  - El QR sigue **hasta 6 h después del inicio** (configurable), para quien llega tarde, y se conserva con una devolución pendiente.
  - La entrada **ya no muestra el estado del evento** («Evento finalizado», «Evento cancelado»): con ese plazo, «Evento finalizado» aparecía junto a un QR válido. Si la entrada sirve lo dicen el QR y la presentación anulada; queda el estado de la devolución.
  - **El QR se muestra aunque haya mala señal**: si falla una renovación queda el último QR y la pantalla reintenta sola, con esperas crecientes y enseguida al volver la conexión o la pestaña. Una entrada anulada no dibuja el QR aunque la última respuesta de códigos todavía lo traiga. Se evaluó juntar compras y códigos en una sola respuesta, pero obliga a recargar todo el historial cada 5 minutos y a no cachear `/compras`.
- **Problemas:**
  - En móvil, los textos sin corte ensanchaban la grilla de `.lista` más que la pantalla: la columna pasó a `minmax(0, 1fr)`.
  - jsdom no implementa el modal de `<dialog>`: el setup de los tests lo reemplaza por uno mínimo, y el diálogo mueve el foco a «Cerrar» al abrirse.
  - El review antes del PR encontró que una sola renovación fallida borraba todos los QR sin reintentar, y que los tests de concurrencia solo miraban el estado final: se corrigieron las dos cosas.
- **Evidencia:** change `ventas-tickets-con-qr`; tests `test_codigo_acceso.py`, `test_codigo_acceso_api.py`, `test_concurrencia.py` y `test_migraciones.py` (ventas), `test_proxy.py` y `test_rate_limit.py` (gateway) y `Compras.test.jsx` (frontend).

---

## Pendiente

Según las etapas de `openspec/config.yaml`:

- Etapa II: evaluar un modelo en la nube con el modo híbrido.
- Etapa III: colas de venta con RabbitMQ (los feeds de `descubrimiento` podrían pasar a una cola).
- Etapa III: búsqueda avanzada (en buena parte cubierta por la búsqueda de la Etapa II).
- Etapa III: nginx como balanceador frente a varias réplicas del gateway.
- Etapa III: stress test, incluida la caída de una instancia del gateway bajo carga.
- Validar el QR de las entradas en el acceso (check-in) con el formato `TQ1`, aceptando la ventana anterior como tolerancia. Falta decidir qué pasa si el cliente se queda sin señal: hoy su último QR sirve entre 5 y 10 minutos. Opciones:
  - ampliar la tolerancia (una captura de pantalla serviría más tiempo);
  - entregar también el código de la ventana siguiente;
  - generar el código en el celular, como un autenticador, con el secreto en el dispositivo;
  - un plan B manual en la puerta, por DNI o número de ticket, que hace falta igual.

  En cualquier caso la puerta tiene que marcar la entrada como usada, que es lo que evita el uso doble. También hay que decidir si el lector funciona sin conexión.

Mejoras de seguridad postergadas:

- Secreto compartido entre servicios en las rutas `/internal/*` de ventas y eventos (defensa en profundidad del fix del PR #26). Con los feeds de `descubrimiento` hay más rutas internas.
