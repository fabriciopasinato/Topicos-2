# Proposal

## Why

La Etapa II pide un sistema de recomendación. Hoy la cartelera solo filtra por tipo y fecha, y no hay forma de encontrar eventos escribiendo lo que uno busca ni de descubrir eventos parecidos. Este change agrega la base que usan todas las recomendaciones: un índice vectorial de los eventos, un modelo de lenguaje configurable y una cache. Sobre esa base suma las dos primeras funciones:

- La **búsqueda inteligente**: *"qué eventos de cumbia hay hoy en La Plata"* se convierte en filtros (localidad, fecha, género, categoría) y se ejecuta.
- Los **eventos relacionados** en el detalle de cada evento.

La búsqueda cubre además el desafío de *búsqueda por múltiples criterios con ordenamiento por relevancia*.

«Para vos», que usa el historial de compras, vistas y búsquedas, queda para un segundo change sobre esta misma base.

## What Changes

- **Catálogo de eventos:**
  - Los recintos suman **localidad y provincia**.
  - Cada evento sigue teniendo **una categoría** (el `tipo` actual: recital, teatro, deporte, festival, conferencia u otro), que la interfaz pasa a llamar "Categoría".
  - Los eventos suman **géneros**, elegidos de un catálogo, hasta 5 por evento. Cada género indica en qué categorías se usa (por ejemplo cumbia y rock para recital y festival, stand-up para teatro, fútbol para deporte); `otro` admite cualquiera. Un género que no corresponde a la categoría del evento se rechaza.
  - `eventos` expone un endpoint interno con los eventos que cambiaron desde un instante dado, para alimentar el índice.
- **Estado de venta en `ventas`:** cada evento tiene un estado de venta, separado de su ciclo de vida: `disponible`, `ultimas` (90 % vendido o más) o `agotado`. Se calcula solo con entradas pagadas y cambia al pagar o al aprobar una devolución. `ventas` expone un feed interno con los eventos cuyo estado cambió desde un instante dado. No hay outbox ni proceso nuevo en `ventas`.
- **Servicio nuevo `descubrimiento`**, con un índice de los eventos publicados en **Weaviate**, cuyos vectores calcula un **modelo de embeddings local** fijo:
  - `GET /descubrimiento/buscar?q=...`: interpreta el texto, devuelve los filtros que entendió (editables) y los eventos que coinciden, ordenados por relevancia con búsqueda híbrida (palabras y vectores). Si reconoce un género sin categoría, deduce las categorías que lo admiten.
  - `GET /descubrimiento/eventos/{id}/relacionados`: los eventos más parecidos a uno dado, sin modelo de lenguaje y sin los agotados.
  - Los eventos agotados aparecen al final de la búsqueda con la etiqueta "Agotado", y los que tienen pocas entradas, con "Últimas entradas".
  - Mantiene el índice al día leyendo cada 10 s los feeds de cambios de `eventos` y de `ventas`, con un cursor por fuente. La frecuencia la fija `descubrimiento`: no depende de cuántas compras haya. Tiene además un comando de reindexado completo.
- **Modelo de lenguaje configurable por `.env`:**
  - **Por defecto, local:** Qwen2.5-3B cuantizado en un contenedor `llm` (llama.cpp), que solo arranca con `COMPOSE_PROFILES=llm-local` y se cambia por otro modelo local editando el `.env`.
  - **En la nube:** Anthropic (`claude-opus-5-5` por defecto, configurable) u otro proveedor compatible con la API de OpenAI, con su clave.
  - **Sin modelo:** la búsqueda entiende por diccionario y sigue funcionando.
- **Cache en Redis**, con vencimiento:
  - la interpretación de cada búsqueda;
  - los resultados de cada búsqueda;
  - los relacionados de cada evento.

  Los resultados y los relacionados se invalidan solos cuando el índice cambia.
- **Gateway:**
  - Prefijo nuevo, `/api/descubrimiento`.
  - La búsqueda y los relacionados son públicos.
  - Grupo de rate limit propio, `busqueda`, porque el modelo de lenguaje es caro.
- **Infraestructura:** contenedores `descubrimiento`, `weaviate`, `embeddings` y `llm` (opcional), **todos sin puertos publicados**: solo `frontend` y `gateway` siguen expuestos al host.
- **Evaluación de la interpretación:**
  - Un set de 20 búsquedas de ejemplo con los filtros esperados.
  - Un comando que reporta aciertos por campo y tiempo medio con el modelo configurado, para comparar modelos con datos.
- **Frontend:**
  - Buscador con la interpretación mostrada como filtros que se pueden quitar.
  - Sección «Relacionados» en el detalle del evento.
  - Localidad y provincia en el alta de recinto; en el formulario de evento, primero la categoría y después los géneros que esa categoría admite.

## Capabilities

### New Capabilities

- `descubrimiento/busqueda-y-relacionados`: búsqueda de eventos en lenguaje natural, eventos relacionados, el índice que los alimenta, el modelo de lenguaje configurable, la cache y la evaluación de la interpretación.

### Modified Capabilities

- `eventos/catalogo-zonas`: los eventos se crean y editan con géneros acordes a su categoría, los recintos tienen localidad y provincia, y hay un catálogo de géneros por categoría y un endpoint interno para el índice.
- `ventas/compra-concurrencia`: estado de venta de cada evento y feed interno de sus cambios.
- `infraestructura/docker-compose`: contenedores nuevos sin puertos publicados, orden de arranque y LLM local opcional por perfil.
- `seguridad/gateway-rate-limit-bitacora`: prefijo `/api/descubrimiento`, rutas públicas nuevas y grupo de rate limit `busqueda`.

## Impact

- **eventos:**
  - Migración con las tablas `generos` y `genero_tipos` (con datos iniciales), `evento_generos`, `localidad` y `provincia` en `recintos`, y `actualizado_at` en `eventos`, mantenido por un trigger.
  - Esquemas y endpoints con la validación de géneros por categoría, más `GET /eventos/generos?tipo=` (público) y `GET /internal/indice`.
  - La API y la base siguen usando `tipo`; solo cambia la etiqueta en la interfaz.
- **ventas:**
  - Migración con `estado_venta` y `estado_venta_at` en `inventario_eventos`, calculados para los inventarios existentes.
  - Recálculo después del pago y de la aprobación de una devolución, y `GET /internal/estado-venta`.
- **descubrimiento (nuevo):**
  - FastAPI, sin base PostgreSQL propia en este change: el índice vive en Weaviate y la cache en Redis.
  - Clientes de Weaviate, de embeddings y de los proveedores de LLM; tests con dobles y uno de integración contra Weaviate.
- **gateway:** prefijo y URL de `descubrimiento`, rutas públicas y grupo `busqueda`.
- **frontend:**
  - Página de búsqueda y sección de relacionados.
  - Campos nuevos en el formulario de evento y en el alta de recinto.
- **Infraestructura:**
  - `docker-compose.yml` y `.env.example`, con los tres modos del LLM.
  - CI con un servicio Weaviate.
  - Script de datos de demo con géneros y localidad.
- **Dependencias nuevas:** Weaviate, el contenedor de embeddings, llama.cpp, `weaviate-client` y el SDK de Anthropic.
- **Recursos:** el stack completo con el LLM local pide alrededor de 3 a 4 GB más de RAM que hoy.
- **Datos que salen de la máquina:** solo con un proveedor en la nube, y solo el texto de la búsqueda.
