# Tasks

Se implementa en la rama `feature/descubrimiento-busqueda`, encima de `descubrimiento-busqueda-y-relacionados`, y va en el mismo PR a `dev`.

## 1. Base `descubrimiento_db` e infraestructura

- [x] 1.1 `docker/postgres/01-init-databases.sh`: sumar `descubrimiento_db` con su usuario (`DESCUBRIMIENTO_DB_PASSWORD`) y hacerlo idempotente: crea usuario y base solo si no existen, sin cambiar contraseñas existentes (design §9). Agregar la variable al servicio `postgres` en `docker-compose.yml` y `docker-compose.test.yml`, y a `.env.example`. Verificar: con un volumen nuevo existen las 5 bases; corriendo el script dos veces sobre la base de test no falla ni cambia las existentes; un usuario no puede conectarse a una base ajena.
- [x] 1.2 `docker-compose.yml`: `DATABASE_URL` de `descubrimiento` y `depends_on: postgres` (healthy). Sin puertos nuevos. Verificar con `docker compose config` y levantando el stack.
- [x] 1.3 Alembic en `services/descubrimiento` (configuración, `alembic upgrade head` al arrancar antes de aceptar requests) y la migración inicial con `vistas`, `busquedas`, `compras` e `historial_borrado` (design §1). Fixture de test con `descubrimiento_db_test` y rollback por test. Verificar con un test de migraciones (upgrade y downgrade sobre una base vacía) y con `/health` informando el estado de la base sin pasar a 503.
- [x] 1.4 README: crear la base en un volumen existente (el comando del design §9), qué guarda `descubrimiento_db` y que la base de test sale del mismo script.

## 2. Feed de compras en `ventas`

- [x] 2.1 Migración Alembic en `ventas` con índices por `ordenes.created_at` y `devoluciones.resuelto_at`. Verificar con el test de migraciones de `ventas` (upgrade y downgrade).
- [x] 2.2 `GET /internal/compras?desde=&despues_id=&limite=`: compras pagadas por orden y evento (desde `orden_items`) y devoluciones aprobadas, con `movimiento_id`, `user_id`, `evento_id`, `tickets` e `instante`, paginado por `(instante, movimiento_id)` (design §2). Verificar con tests de integración: compras y devoluciones desde un instante, reservas sin pagar y devoluciones pendientes excluidas, 5 movimientos con el mismo instante en páginas de 2 sin repetir ni perder, y que una compra con una entrada ya devuelta sigue informando la cantidad original.
- [x] 2.3 Gateway: test de que el feed (`/internal/compras`, `/api/internal/compras` y las variantes con `..`) responde 404 sin llamar a `ventas`, y de que `/api/ventas/internal/compras` queda dentro de `/ventas/...` (nunca llega al feed).

## 3. Señales en `descubrimiento`

- [x] 3.1 Lectura del feed de compras en el ciclo de sincronización, con cursor `compras` en Redis y el margen de 30 s, guardando movimientos con `ON CONFLICT DO NOTHING` y subiendo la versión del cliente cuando hay movimientos nuevos. Verificar con tests usando las fuentes falsas: compra nueva incorporada, relectura del mismo período sin duplicar, `ventas` caído sin avanzar el cursor y sin cortar los otros feeds.
- [x] 3.2 `POST /descubrimiento/vistas`: upsert de la vista solo para rol `cliente` y eventos del índice; 204 siempre (design §3). Verificar con tests: vistas repetidas suman `veces`, dos avisos concurrentes (dos conexiones reales en paralelo) dejan una fila con 2, event owner y evento no publicado no guardan nada, base caída responde 204.
- [x] 3.3 Registro de búsquedas en `GET /descubrimiento/buscar`: con identidad de cliente, `interpretar=true` y filtros interpretados, guarda categorías, géneros y localidad, nunca el texto (design §4). Verificar con tests: búsqueda con filtros guardada sin texto, sin sesión o con filtros explícitos no se guarda, sin filtros no se guarda, base caída no cambia la respuesta.
- [x] 3.4 `GET` y `DELETE /descubrimiento/historial` y limpieza diaria de señales de más de 180 días en el ciclo (design §1 y §6). Verificar con tests: conteos y últimas vistas, borrado que deja el historial vacío y hace que las compras anteriores no pesen, una vista posterior al borrado que sí cuenta, y que un cliente solo ve o borra lo suyo.

## 4. Recomendaciones

- [x] 4.1 Perfil y afinidades: pesos, decaimiento, compras vigentes por `SUM(tickets)` y señales posteriores al borrado (design §5). Verificar con tests unitarios: la compra pesa más que la vista, lo reciente más que lo viejo, una compra devuelta del todo no cuenta, un evento fuera del índice aporta solo sus géneros.
- [x] 4.2 `GET /descubrimiento/para-vos`: candidatos por `near_vector` con los filtros de visibilidad y sin compras vigentes, camino solo con búsquedas, puntaje, límite de 2 por motivo y motivo de cada recomendación (design §5 y §6). Verificar con tests de integración contra Weaviate de test y el embedder falso: los escenarios de la spec (compró rock, agotado y ya empezado excluidos, motivo por compra y por búsquedas, cliente nuevo con `personalizado: false`, rol no cliente).
- [x] 4.3 Cache por cliente con la versión del índice y la del cliente, fail-open (design §7). Verificar con tests: una vista nueva cambia la próxima respuesta, un recomendado que se agota sale después del ciclo siguiente, Redis caído responde sin cache.
- [x] 4.4 Gateway: tests de que `para-vos`, `vistas` e `historial` sin token responden 401 y con token llegan con `X-User-Id` y `X-User-Role`.

## 5. Frontend

- [x] 5.1 Sección «Para vos» arriba de la cartelera para el cliente con sesión, con la tarjeta de «Relacionados» y el motivo; oculta sin sesión, sin señales, mientras carga o si falla (design §10). Verificar con tests de Vitest y MSW: cliente con recomendaciones, cliente nuevo, visitante sin sesión y error del servicio.
- [x] 5.2 Aviso de vista en el detalle de un evento publicado para el cliente con sesión, sin esperar ni mostrar errores. Verificar con tests: se envía una vez por apertura, no se envía sin sesión ni para un borrador, y un 503 no cambia el detalle.
- [x] 5.3 Bloque «Tu historial» en «Mi perfil» con conteos, últimos eventos vistos y «Borrar mi historial» con confirmación. Verificar con tests: muestra los conteos, borra y queda vacío, cancelar la confirmación no borra.

## 6. CI, datos de demo y documentación

- [ ] 6.1 CI: el job de `descubrimiento` suma un servicio PostgreSQL de test inicializado con el script (con `DB_SUFFIX=_test`) y `TEST_DATABASE_URL`; se mantienen los jobs de backend y frontend. Verificar que el workflow pasa en el PR.
- [x] 6.2 `scripts/cargar_datos_demo.py`: el cliente de demo suma compras, vistas y una búsqueda, para que vea «Para vos» al entrar. Verificar corriendo el script con el stack levantado y entrando con el cliente de demo.
- [x] 6.3 Documentación: `docs/arquitectura.md` (servicio con base, comunicaciones y flujo de «Para vos»), README (sección «Para vos» y privacidad del historial) y entrada en `docs/bitacora.md`.

## 7. Verificación

- [x] 7.1 Correr todas las suites (auth, eventos, ventas, gateway, descubrimiento, embeddings y frontend) y el build.
- [ ] 7.2 Probar a mano con el stack levantado: un cliente nuevo no ve «Para vos»; ve dos eventos de rock y aparece la sección con "Porque viste…"; compra entradas de uno y en menos de 30 s deja de recomendársele y aparece "Porque compraste…"; otro recomendado se agota y desaparece; borra su historial desde «Mi perfil» y la sección desaparece.

## Workflow follow-up

- Mismo PR que `descubrimiento-busqueda-y-relacionados` (`feature/descubrimiento-busqueda` a `dev`) con el CI en verde.
- Después del merge, archivar el change con `/opsx:archive`.
