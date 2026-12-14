# Design

## Context

Lo que ya existe, del change `descubrimiento-busqueda-y-relacionados`:

- `descubrimiento` tiene un índice en Weaviate con un objeto por evento publicado y su vector de 384 dimensiones (categoría, géneros, participantes, organizador y descripción), el estado de venta y la fecha. Lo mantiene un ciclo de sincronización cada 10 s que lee feeds con cursor (`/internal/indice` de eventos y `/internal/estado-venta` de ventas), con cursores en Redis, un margen de 30 s y paginación por `(instante, id)`.
- La cache en Redis invalida por versión del índice, que sube en cada ciclo con cambios.
- `descubrimiento` no tiene base de datos: todo lo que guarda es derivado y se puede reconstruir.
- El gateway reenvía la identidad (`X-User-Id`, `X-User-Role`) a cualquier ruta cuando la petición trae un token válido, también a las públicas. El frontend manda el token en todas las lecturas si hay sesión, así que la búsqueda ya llega con identidad.
- En `ventas`, una compra es una `orden` con sus `orden_items` (uno por entrada, con `ticket_id`); el evento sale de `tickets.evento_id`. Una devolución aprobada tiene `ticket_id`, `user_id` y `resuelto_at`.

Motivación y alcance: ver `proposal.md`.

## Goals / Non-Goals

**Goals:**
- Recomendaciones explicables y deterministas: dado el mismo historial y el mismo índice, el mismo resultado.
- Guardar lo mínimo: filtros interpretados en vez del texto de las búsquedas, una fila por cliente y evento visto.
- Que ninguna falla del historial rompa la cartelera, el detalle o la búsqueda.

**Non-Goals:**
- Filtrado colaborativo ("a otros clientes que compraron esto también les gustó"): necesita volumen de datos que el TP no tiene.
- Usar el modelo de lenguaje para recomendar o para redactar el motivo.
- Recomendaciones para visitantes sin sesión: la cartelera ya es la lista general.
- Recomendaciones por email o notificaciones.
- Varias réplicas de `descubrimiento` (igual que en el change anterior).

## Decisions

### 1. Las señales viven en `descubrimiento`, en una base propia `descubrimiento_db`

`descubrimiento` es el que las usa y el que tiene los vectores para combinarlas. Las vistas y las búsquedas no existen en ningún otro servicio, así que no son derivadas: necesitan una base durable y no la cache.

- *Alternativa descartada: Redis con vencimiento.* Más simple, pero Redis es la cache del sistema (y la política de memoria puede desalojar claves). Perder el historial de un cliente sin que lo pida no es aceptable.
- *Alternativa descartada: guardar las vistas en `eventos`.* `eventos` es dueño del catálogo, no del comportamiento de los clientes, y `descubrimiento` tendría que leerlas de vuelta por otro feed.

Tablas (Alembic, aplicadas al arrancar como en los otros servicios):

| Tabla | Clave | Columnas | Escritura |
|---|---|---|---|
| `vistas` | `(user_id, evento_id)` | `veces`, `primera_at`, `ultima_at` y los datos del evento; índice `(user_id, ultima_at)` | `INSERT ... ON CONFLICT DO UPDATE SET veces = veces + 1, ultima_at = now()` |
| `busquedas` | `id` | `user_id`, `tipos[]`, `generos[]`, `localidad`, `creada_at`; índice `(user_id, creada_at)` | `INSERT` |
| `compras` | `movimiento_id` (texto, del feed) | `user_id`, `evento_id`, `tickets` (+n o -1), `instante` y los datos del evento; índice `(user_id)` | `INSERT ... ON CONFLICT DO NOTHING` |
| `historial_borrado` | `user_id` | `borrado_at` | `INSERT ... ON CONFLICT DO UPDATE` |

- "Los datos del evento" son `nombre`, `tipo`, `generos[]` y `localidad`, copiados del índice al guardar la señal (en una compra, si el evento está en el índice en ese momento). Así un evento que sale del índice sigue aportando sus géneros a las afinidades (§5) y el historial muestra su nombre.
- El upsert de `vistas` es atómico en PostgreSQL: dos avisos simultáneos del mismo cliente y evento terminan en una fila con `veces = 2`, sin error.
- `compras` guarda movimientos, no totales: releer el feed no duplica nada (la clave es el identificador del movimiento), y las entradas vigentes de un cliente en un evento son `SUM(tickets)`.

### 2. Compras: un feed más de `ventas`, con el mismo patrón que el estado de venta

`GET /internal/compras?desde=&despues_id=&limite=` en `ventas` (sync HTTP, solo red interna, fuera de los prefijos del gateway):

```
movimiento_id   "o:<orden_id>:<evento_id>"  o  "d:<devolucion_id>"
user_id, evento_id
tickets         cantidad de orden_items de esa orden y ese evento,  o  -1
instante        ordenes.created_at  o  devoluciones.resuelto_at (solo estado 'aprobada')
```

- Se arma con `orden_items` y no con `tickets.orden_id`: un ticket devuelto vuelve al stock y pierde su orden, pero el item de la orden queda. Así, releer una compra vieja da siempre la misma cantidad, y la devolución se resta una sola vez.
- Orden y paginación por `(instante, movimiento_id)`, como los otros feeds. Migración en `ventas`: índices por `ordenes.created_at` y por `devoluciones.resuelto_at`.
- `descubrimiento` lo lee en el mismo ciclo que los otros dos feeds, con su cursor en Redis (`compras`) y el margen de 30 s. Si pierde el cursor, relee todo: el `ON CONFLICT DO NOTHING` lo hace inocuo.
- *Alternativa descartada: que `descubrimiento` consulte las compras de cada cliente al pedir «Para vos».* Agrega una llamada sync a `ventas` en cada consulta y su latencia, y si `ventas` está caído no hay recomendaciones. Con el feed, las compras ya están guardadas.

### 3. Vistas: aviso explícito del frontend

El detalle de un evento publicado, si hay sesión de cliente, hace `POST /api/descubrimiento/vistas {evento_id}` sin esperar la respuesta ni mostrar errores.

- `descubrimiento` registra solo si `X-User-Role` es `cliente` y el evento está en el índice (publicado). En cualquier otro caso responde 204 sin guardar.
- *Alternativa descartada: contar como vista el pedido de relacionados.* Ahorra una llamada, pero ata dos funciones distintas y convierte un GET cacheado en una escritura.

### 4. Búsquedas: se guarda la interpretación, no el texto

En `GET /descubrimiento/buscar`, si llega `X-User-Id` con rol `cliente`, `interpretar=true` y la interpretación tiene categorías, géneros o localidad, se guarda una fila en `busquedas` (también si la interpretación vino de la cache). Los filtros explícitos (`interpretar=false`, al quitar una pastilla) no se guardan: son ajustes de una búsqueda ya contada. Si la base falla, se registra en el log y la búsqueda responde igual.

- *Por qué no el texto:* es lo que más puede revelar de una persona y no hace falta: el perfil usa géneros, categorías y localidades.

### 5. Perfil y ranking, sin LLM

Señales válidas: posteriores a `historial_borrado.borrado_at` del cliente y de los últimos 180 días.

**Peso de cada señal:**

```
compra vigente (SUM(tickets) > 0)   3
vista                               1 + 0,5 por vez extra, hasta 2
decaimiento                         x 0,5 ^ (días desde la señal / 30)
```

**Perfil:** promedio ponderado de los vectores de los eventos comprados y vistos (se leen de Weaviate con su vector; un evento que ya no está en el índice aporta solo sus géneros guardados en la señal, no su vector). **Afinidades:** la suma de pesos por género, categoría y localidad, tomando los de los eventos comprados y vistos y los de las búsquedas (peso 1 con el mismo decaimiento), normalizada a 0..1.

**Candidatos y orden:**

1. Con perfil: `near_vector(perfil)`, 40 candidatos, con los mismos filtros de visibilidad que relacionados (publicado, futuro, no agotado) y sin los eventos con compra vigente del cliente (aunque haya borrado el historial: no tiene sentido recomendar lo que ya compró).
2. Sin perfil pero con búsquedas: eventos visibles de los géneros (o categorías) con más afinidad, por fecha.
3. Puntaje: `similitud + 0,15 x afinidad_género + 0,05 x afinidad_localidad`, y se devuelven los 6 mejores, con no más de 2 que compartan su motivo, para que no sean todos "porque viste X".

**Motivo:** la señal (compra o vista) cuyo vector es más parecido al recomendado; si ninguna supera 0,5 de similitud, "Por tus búsquedas de <género con más afinidad>". El texto lo arma el código con el nombre del evento o del género.

- *Por qué así:* reutiliza el mismo espacio vectorial que relacionados, es explicable (cada recomendación tiene su motivo) y se prueba con un embedder falso.
- *Alternativa descartada: guardar un vector de perfil por cliente y actualizarlo con cada señal.* Ahorra cálculo, pero el decaimiento y el borrado lo vuelven a calcular igual, y es un estado más para mantener coherente. Con decenas de señales por cliente, calcularlo al pedir cuesta milisegundos.

### 6. API

| Ruta (detrás de `/api` en el gateway) | Auth | Respuesta |
|---|---|---|
| `GET /descubrimiento/para-vos` | cliente | `{personalizado: bool, eventos: [evento + motivo]}`; `personalizado: false` y lista vacía sin señales |
| `POST /descubrimiento/vistas` | sesión | 204 siempre (registra solo clientes y eventos publicados) |
| `GET /descubrimiento/historial` | sesión | `{vistas: n, busquedas: n, ultimas_vistas: [evento], ultimas_busquedas: [filtros]}` |
| `DELETE /descubrimiento/historial` | sesión | 204 |

- La identidad sale solo de `X-User-Id`, que pone el gateway con el token. Ninguna ruta acepta un id de cliente por parámetro.
- El gateway ya exige token para todo lo que no es público, así que no cambia: las rutas nuevas no se agregan a `es_publica`. Usan el grupo de rate limit `general`.
- `para-vos` con un rol que no es cliente responde `personalizado: false`.

### 7. Cache

`desc:paravos:{version_indice}:{user_id}:{version_usuario}` por 10 minutos. `version_usuario` es un contador en Redis por cliente que sube con cada vista, búsqueda guardada, compra incorporada y borrado del historial. Así:

- una señal nueva se refleja en la próxima consulta;
- un evento que se agota o se cancela sube la versión del índice en el ciclo siguiente (≤ 10 s) y la entrada vieja deja de usarse.

Fail-open como el resto: sin Redis se calcula en cada consulta.

### 8. Comunicaciones

| Origen → destino | Tipo | Cuándo | Si falla |
|---|---|---|---|
| frontend → gateway → `descubrimiento` (`para-vos`, `vistas`, `historial`) | sync HTTP | Cartelera, detalle y perfil del cliente | La cartelera y el detalle se muestran sin «Para vos»; el perfil muestra el error del bloque |
| gateway → `descubrimiento` (`buscar` con identidad) | sync HTTP | Cada búsqueda con sesión | Igual que hoy; guardar la señal es best-effort |
| `descubrimiento` → `ventas` `GET /internal/compras` | sync HTTP, pull cada 10 s con cursor | Ciclo de sincronización | El cursor no avanza; se recomienda con lo guardado |
| `descubrimiento` → PostgreSQL `descubrimiento_db` | TCP | Señales y recomendaciones | `para-vos` y `historial` responden 503; búsqueda y relacionados siguen |
| `descubrimiento` → Weaviate / Redis | sync | Como hoy | Como hoy (Weaviate caído: `para-vos` 503) |

No hay colas: el feed de compras podría pasar a RabbitMQ en la Etapa III sin cambiar la tabla `compras`, porque ya es idempotente por movimiento.

### 9. Inicialización de la base en volúmenes existentes

`docker/postgres/01-init-databases.sh` suma `descubrimiento_db` y pasa a ser idempotente: crea el usuario y la base solo si no existen (con `\gexec` sobre `pg_roles` y `pg_database`) y no cambia contraseñas existentes. En una máquina con el volumen ya creado se corre una vez:

```
docker compose exec postgres bash /docker-entrypoint-initdb.d/01-init-databases.sh
```

Queda en el README. La base de test (`descubrimiento_db_test`) sale del mismo script con `DB_SUFFIX=_test`.

### 10. Frontend

- **Cartelera:** con sesión de cliente pide `para-vos`; si `personalizado` y hay eventos, muestra la fila «Para vos» arriba, con la misma tarjeta que «Relacionados» (nombre, categoría, localidad y estado de venta) y el motivo debajo. Mientras carga o si falla, no muestra nada (no hay spinner que empuje la cartelera).
- **Detalle:** el aviso de vista va después de cargar el evento publicado, una vez por apertura.
- **Mi perfil (cliente):** bloque «Tu historial» con los conteos, los últimos eventos vistos, y «Borrar mi historial» con confirmación.

## Risks / Trade-offs

- **[Riesgo] Pocas señales al principio: recomendaciones pobres o vacías** → Sin señales la sección no aparece; con una sola vista ya hay perfil. Los datos de demo suman compras y vistas del cliente de demo para que se vea.
- **[Riesgo] Un evento borrado del índice (cancelado o terminado) que era la mayor señal** → Aporta sus géneros a las afinidades pero no su vector; el perfil se arma con el resto.
- **[Trade-off] GET `buscar` con efecto (guarda la señal)** → Es un registro de uso, no cambia la respuesta; queda documentado y es best-effort.
- **[Trade-off] Borrar el historial no borra compras en `descubrimiento_db`** → Las compras siguen haciendo falta para no recomendar lo ya comprado; dejan de pesar en el perfil por `borrado_at`. Las compras son datos de `ventas` igual.
- **[Riesgo] Privacidad** → Solo se guardan ids, conteos, filtros e instantes; nunca el texto de búsqueda. El cliente ve y borra su historial. Las señales de más de 180 días se borran en el ciclo de sincronización (una vez por día).
- **[Riesgo] Script de inicialización corrido a mano en un volumen existente** → Es idempotente y no toca bases ni contraseñas existentes; un test lo corre dos veces sobre la base de test.

## Migration Plan

1. **`ventas`:** migración con los índices por `ordenes.created_at` y `devoluciones.resuelto_at`, y el feed `/internal/compras`. Compatible hacia atrás.
2. **PostgreSQL:** en volúmenes existentes, correr una vez el script de inicialización (§9). En volúmenes nuevos lo hace el arranque.
3. **`descubrimiento`:** aplica sus migraciones al arrancar y, en el primer ciclo sin cursor, lee el feed de compras completo.
4. **Frontend:** la sección aparece sola cuando el cliente tiene señales.
5. **Rollback:** sacar las rutas y la sección. `descubrimiento_db` puede quedar (no la usa nadie más) y la migración de `ventas` tiene `downgrade`.
