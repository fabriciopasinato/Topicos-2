# Proposal

## Why

La Etapa II pide un sistema de recomendación. El change `descubrimiento-busqueda-y-relacionados` dejó la búsqueda y los relacionados, pero los dos son iguales para todos: nadie ve eventos elegidos por lo que compró, miró o buscó. Ese change dejó a propósito «Para vos» para un segundo change, y armó la base que necesita: el índice de eventos con sus vectores, los embeddings, la cache y el estado de venta.

## What Changes

- **Sección «Para vos» arriba de la cartelera**, para el cliente con sesión: hasta 6 eventos publicados, futuros y no agotados, parecidos a lo que compró, vio y buscó, cada uno con un motivo corto ("Porque compraste entradas para…", "Porque viste…", "Por tus búsquedas de rock"). Sin sesión, o sin historial todavía, la sección no aparece.
- **`descubrimiento` registra las señales de cada cliente** en una base propia, **`descubrimiento_db`** (PostgreSQL, con migraciones Alembic):
  - **Vistas:** el detalle de un evento avisa que el cliente lo vio (`POST /descubrimiento/vistas`). Se guarda una fila por cliente y evento, con la última vez y cuántas veces.
  - **Búsquedas:** cuando un cliente con sesión busca, se guardan los filtros interpretados (categorías, géneros, localidad), no el texto escrito.
  - **Compras:** `ventas` expone un **feed interno de compras y devoluciones aprobadas** con cursor, como el del estado de venta, y `descubrimiento` lo lee cada 10 s. Un evento cuyas entradas se devolvieron todas deja de contar como comprado.
- **`GET /descubrimiento/para-vos`** (con sesión): arma un perfil con los vectores de los eventos comprados y vistos (las compras pesan más y lo reciente pesa más), busca en el índice los eventos más cercanos, los reordena con los géneros y localidades que más aparecen en sus señales, y excluye los que ya compró. Se guarda en la cache por cliente y se invalida cuando el cliente suma una señal o el índice cambia.
- **Historial visible y borrable desde «Mi perfil»:** `GET /descubrimiento/historial` muestra cuántos eventos vio y cuántas búsquedas hizo, con los últimos; `DELETE /descubrimiento/historial` borra vistas y búsquedas, y hace que las compras anteriores dejen de usarse. Las señales nuevas vuelven a contar.
- **Solo clientes:** las señales y «Para vos» son del rol cliente. Las vistas de un event owner o de un administrador no se guardan.
- **Infraestructura:**
  - El script de inicialización de PostgreSQL crea también `descubrimiento_db` con su usuario, y pasa a poder correrse de nuevo sobre un volumen existente sin romper nada, para crear la base nueva sin borrar datos.
  - `descubrimiento` pasa a depender de `postgres` y aplica sus migraciones al arrancar.
- **Fallos parciales:** si `ventas` no responde, «Para vos» sigue con las señales ya guardadas. Si `descubrimiento_db` no responde, la búsqueda sigue funcionando (sin guardar la señal) y «Para vos» no se muestra. En ningún caso se rompe la cartelera ni el detalle.

## Capabilities

### New Capabilities
- `descubrimiento/para-vos`: recomendaciones personalizadas para el cliente a partir de sus compras, vistas y búsquedas, el registro de esas señales y el control del historial por el propio cliente.

### Modified Capabilities
- `ventas/compra-concurrencia`: se agrega un feed interno de compras y devoluciones aprobadas por cliente y evento, leído por `descubrimiento`.
- `infraestructura/docker-compose`: la inicialización de PostgreSQL crea también `descubrimiento_db` y se puede volver a correr sobre un volumen existente.

## Impact

- **`services/descubrimiento`:** base y migraciones nuevas (señales, compras, borrado del historial), lectura del feed de compras en el ciclo de sincronización, perfil y ranking, rutas `para-vos`, `vistas` e `historial`, y registro de la señal en `buscar`.
- **`services/ventas`:** `GET /internal/compras` con cursor, e índices por `ordenes.created_at` y `devoluciones.resuelto_at` (migración Alembic).
- **`docker/postgres/01-init-databases.sh`, `docker-compose.yml`, `docker-compose.test.yml`, `.env.example`:** base `descubrimiento_db` (y `descubrimiento_db_test`), `DESCUBRIMIENTO_DB_PASSWORD`, `DATABASE_URL` de `descubrimiento` y su dependencia de `postgres`.
- **Gateway:** sin cambios de código. Las rutas nuevas no son públicas, así que el gateway exige el token y reenvía la identidad (`X-User-Id`, `X-User-Role`). La búsqueda ya recibe esa identidad cuando hay sesión.
- **Frontend:** sección «Para vos» en la cartelera, aviso de vista en el detalle del evento y bloque «Tu historial» con el botón «Borrar mi historial» en «Mi perfil», con sus tests (Vitest y MSW).
- **CI:** el job de `descubrimiento` suma un PostgreSQL de test.
- **Depende de** `descubrimiento-busqueda-y-relacionados`: se implementa en la misma rama (`feature/descubrimiento-busqueda`) y el mismo PR a `dev`, encima de ese change.
