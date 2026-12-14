# Tasks

## 1. Secreto por ítem comprado (`services/ventas`)

- [x] 1.1 Agregar `secreto` (`String(64)`, `NOT NULL`, sin default) a `OrdenItem` en `app/models.py`, y escribir la migración `0006_secreto_orden_items.py` sobre `0005`: columna nullable, backfill fila por fila con `secrets.token_bytes(32).hex()`, después `NOT NULL`, y downgrade que la borra. Verificar con un test en `tests/test_migraciones.py` que, partiendo de `0005` con órdenes pagadas, el upgrade deja cada ítem con un secreto de 64 caracteres hex distinto de los demás, y que el downgrade y el nuevo upgrade funcionan.
- [x] 1.2 En `servicio.pagar`, generar un secreto por ítem en el mismo `INSERT` de `orden_items`. Verificar con tests de integración que un pago de A-1 y A-2 deja dos secretos distintos, que un pago repetido devuelve la misma orden sin cambiarlos, y que ninguna respuesta de `/ventas/reservas/*` ni de `/ventas/compras` incluye el campo `secreto`.

## 2. Cálculo del código de acceso (`services/ventas`)

- [x] 2.1 Agregar a `app/config.py` `qr_ventana_segundos` (por defecto 300, mayor que 0) y `qr_horas_tras_inicio` (por defecto 6, 0 o más). Pasarlos en `docker-compose.yml` como `${QR_VENTANA_SEGUNDOS:-300}` y `${QR_HORAS_TRAS_INICIO:-6}`, y documentarlos en `.env.example`. Verificar que `docker compose config` resuelve con los valores de ejemplo y que un test de configuración rechaza una ventana de 0.
- [x] 2.2 Crear `app/codigo_acceso.py` con funciones puras que reciben el instante: `ventana(ahora, duracion)`, `vence_at(ventana, duracion)`, `firma(secreto, orden_item_id, ventana)` y `contenido(...)` con el formato `TQ1.<orden_item_id>.<ventana>.<firma>` (HMAC-SHA256 truncado a 15 bytes, base32 sin relleno). Verificar con tests unitarios en `tests/test_codigo_acceso.py`: mismo contenido dentro de la ventana, distinto en la siguiente, distinto entre ítems, la firma recalculada con el secreto coincide, cambiar la ventana o el `orden_item_id` rompe la coincidencia, el contenido no incluye el secreto, y `vence_at` y los segundos restantes en el borde exacto de la ventana.

## 3. Endpoint `GET /ventas/compras/qr` (`services/ventas`)

- [x] 3.1 Implementar en `servicio.py` la consulta de ítems vigentes del usuario en una sola sentencia: dueño de la orden, sin devolución `aprobada`, evento no cancelado, `fecha_inicio IS NULL` o `fecha_inicio + qr_horas_tras_inicio > now()`. Verificar con tests de integración en `tests/test_codigo_acceso_api.py` cada escenario de vigencia del spec `ventas/codigo-de-acceso`: devolución aprobada excluida, pendiente o rechazada incluida, evento cancelado excluido, iniciado hace 2 h incluido, iniciado hace 7 h excluido, sin fecha incluido, y reventa: A sin código y B con uno nuevo.
- [x] 3.2 Exponer `GET /ventas/compras/qr` en `routers/ventas.py` con la dependencia `cliente`, el modelo de respuesta del design (`ventana_segundos`, `vence_at`, `segundos_restantes`, `codigos[]`) y `Cache-Control: no-store`. Declararlo antes de cualquier ruta con parámetro que pueda capturarlo. Verificar con tests de API: 200 con códigos y un `vence_at` común, lista vacía sin compras, ningún ítem de otro cliente, 403 para `administrador` y `event_owner`, header `no-store`, mismo contenido en dos consultas de la misma ventana y contenido distinto tras cambiarla (con `ahora` inyectado o una ventana corta), y funcionamiento sin el servicio `eventos`.
- [x] 3.3 Test de concurrencia en `tests/test_concurrencia.py`: con dos sesiones, aprobar una devolución mientras otra consulta los códigos. Verificar que ninguna falla y que la primera consulta que empieza después del commit de la aprobación ya no incluye el ítem. Hacer lo mismo con la cancelación del evento vía `PUT /internal/eventos/{id}`.
- [x] 3.4 Verificar a través del gateway que `GET /api/ventas/compras/qr` sin token responde 401 y con token de cliente responde 200, y agregar el caso al test de rutas del gateway si ese test lista rutas de ventas.

## 4. Datos del evento en la entrada (`frontend/`)

- [x] 4.1 En `Compras.jsx`, después de cargar las compras, pedir `GET /api/eventos/{id}` en paralelo una vez por `evento_id` distinto, con `Promise.allSettled`, y resolver el sector y la zona buscando el `zona_id` en `sectores[].zonas[]`. Mostrar en el cuerpo de la entrada el nombre del evento, «<recinto> · <localidad>» y «<sector> · <zona>», y «Evento #<id>» si el detalle falla. Verificar con tests en `Compras.test.jsx` (MSW): datos completos, una sola llamada por evento con cuatro tickets de dos órdenes, fallback con un evento caído y el otro completo, y evento cancelado con su nombre.
- [x] 4.2 Ajustar los estilos de `.entrada .datos-e` en `estilos.css` para el título del evento y las líneas de recinto y zona: tipografía de marca, recorte con elipsis en nombres largos y legible en móvil. Verificar visualmente en `/compras` con `npm run dev` y en un ancho de 360 px.
- [x] 4.3 Quitar las insignias de estado del evento (`ETIQUETA_EVENTO`) en `Compras.jsx` y ajustar el test existente que las verifica. Verificar con tests: evento cancelado y evento iniciado sin insignias (con presentación anulada en el cancelado y QR en el iniciado), y agregar la decisión en la entrada de `docs/bitacora.md`.

## 5. QR rotativo en el talón (`frontend/`)

- [x] 5.1 Agregar `qrcode.react` con versión fija en `frontend/package.json` y verificar que `npm ci` y `npm run build` pasan.
- [x] 5.2 En `Compras.jsx`, pedir `GET /api/ventas/compras/qr`, indexar los códigos por `orden_item_id` y mostrar en el talón de cada entrada con código un `QRCodeSVG` chico con `title` «QR de la entrada <asiento o general> de <evento>» y la cuenta regresiva «Cambia en m:ss». Las entradas sin código no muestran QR. Si la consulta falla, mostrar «No pudimos cargar el QR» con un botón «Reintentar». Verificar con tests: QR con el contenido esperado, cuenta regresiva inicial, entrada sin código sin QR, error con reintento que recupera, y respuesta 404 tratada como error.
- [x] 5.3 Programar la renovación con `segundos_restantes + 1` desde la respuesta y reintentar a los 2 s si llega el mismo `vence_at`. Limpiar el intervalo de la cuenta regresiva y el temporizador al desmontar. Verificar con tests usando `vi.useFakeTimers`: al vencer se hace una sola consulta para tres entradas y los QR cambian, el reintento con el mismo `vence_at`, y que no hay consultas después de desmontar.
- [x] 5.4 Hacer el QR del talón un botón que abre un `<dialog>` modal con el QR en grande sobre fondo claro, el nombre del evento, el asiento o acceso y la cuenta regresiva, que se cierra con «Cerrar» o Escape y devuelve el foco al botón. Agregar en `src/test/setup.js` un reemplazo mínimo de `HTMLDialogElement.showModal` y `close` para jsdom. Verificar con tests: abrir y cerrar con clic y con teclado, y que el QR ampliado se renueva sin cerrarse al vencer.
- [x] 5.5 Resolver lo que marcó el review: si una consulta de códigos falla, conservar los últimos QR, mostrar «Actualizando…» sin avisos y reintentar solo con esperas crecientes (2 s hasta 30 s), y pedir enseguida con `online` y `visibilitychange`; no dibujar el QR en una entrada anulada. Verificar con tests: renovación fallida que conserva el QR y se recupera sola, primera consulta fallida con reintentos espaciados, vuelta de la conexión y de la pestaña, y entrada con devolución aprobada anulada y sin QR aunque la consulta la incluya. Reforzar los tests de concurrencia de 3.3 para que verifiquen que toda consulta que empieza después del commit ya excluye el ítem.

## 6. Mockups y documentación

- [x] 6.1 Actualizar la pantalla `cliente-compras` en `docs/mockups/fuente/generar_mockups.py` y en el HTML de `docs/mockups/` con el nombre del evento, recinto, sector y zona, el QR en el talón y una variante con el QR ampliado. Regenerar según `docs/mockups/README.md` y verificar que el chequeo de enlaces y recursos de mockups del CI pasa localmente.
- [x] 6.2 Documentar `GET /api/ventas/compras/qr`, el formato `TQ1` y las dos variables nuevas donde el README y `docs/arquitectura.md` describen la API y la configuración de ventas. Agregar la entrada correspondiente en `docs/bitacora.md`. Verificar que los ejemplos del documento coinciden con la respuesta real del endpoint.

## 7. Verificación integral

- [x] 7.1 Con `docker compose up --build`: comprar entradas de dos eventos, abrir `/compras` y comprobar los datos del evento y el QR; esperar un cambio de ventana (con `QR_VENTANA_SEGUNDOS=60`) y ver que el QR cambia; detener `eventos` y comprobar el fallback con el QR todavía visible; aprobar una devolución y ver que su QR desaparece en la renovación siguiente.
- [ ] 7.2 Abrir el PR de `feature/ventas-tickets-con-qr` contra `dev` y verificar que los jobs existentes de CI (pytest de ventas, vitest del frontend, mockups y `docker compose config`) pasan. No hace falta tocar el workflow, porque ya corre esos tests en cada PR.

## Workflow follow-up

- Archivar el change con `/opsx:archive` una vez mergeado el PR en `dev`, y sincronizar las specs `ventas/codigo-de-acceso` e `interfaz/identidad-visual`.
- La validación del QR en el acceso (check-in) queda para un change propio que use el formato `TQ1` y acepte la ventana anterior como tolerancia.
