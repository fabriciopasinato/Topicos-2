# Tasks

## 1. Base: marca en el repo y tokens

- [x] 1.1 Sumar `docs/marca/` al change tal como está (manual PDF, logos SVG, scripts y README) y verificar que `git status` lo muestra completo, sin archivos temporales ni cachés.
- [x] 1.2 Crear `docs/mockups/css/tikquet.css` con los tokens del manual (colores, estados claro y oscuro, tipografías con su respaldo, jerarquía tipográfica, radios y espacios) y los componentes: botón en píldora (primario, secundario, deshabilitado, foco), campo con error, tarjeta de evento, insignia de categoría, barra de navegación y entrada. Verificar con una página `docs/mockups/pantallas/_componentes.html` que muestre cada componente y comparar a ojo contra las páginas 10 a 17 del manual.
- [x] 1.3 Definir el set de datos ficticios (eventos, recintos, usuarios, órdenes y códigos) en la sección «Datos ficticios» de `docs/mockups/README.md` y verificar que no tenga nombres de artistas, lugares ni marcas reales.

## 2. Pantallas públicas

- [x] 2.1 `publico-cartelera.html`: en escritorio, grilla de tarjetas con los filtros de tipo y fechas; en celular, el feed vertical «Descubrí» en oscuro, con la pestaña «Para vos» rotulada «próximamente». Verificar a 1280 y a 390 px.
- [x] 2.2 `publico-evento.html`: detalle con afiche, datos y mapa de sectores, con zona numerada (asientos libres, ocupados y elegidos) y zona general (cantidad). Incluir las variantes «evento cancelado» e «ingresá para reservar». Verificar a 1280 y a 390 px.
- [x] 2.3 `publico-login.html`, `publico-registro.html`, `publico-olvide.html` y `publico-restablecer.html`, con sus estados: credenciales incorrectas, email sin verificar con el botón de reenviar, errores de campo en el registro y link vencido. Verificar a 1280 y a 390 px.

## 3. Pantallas del cliente

- [x] 3.1 `cliente-reserva.html`: reserva vigente con el tiempo restante, resumen y botón de pago, más las variantes «reserva vencida» y «¡Compra confirmada!». Verificar a 1280 y a 390 px.
- [x] 3.2 `cliente-compras.html`: órdenes con sus entradas en el formato de entrada del manual (datos en DM Mono y QR decorativo), el pedido de devolución con motivo y los estados pendiente, aprobada y rechazada. Verificar a 1280 y a 390 px.
- [x] 3.3 `cliente-perfil.html` y `cliente-contrasenia.html`: datos fijos, auditoría, formulario editable y errores junto al campo. Verificar a 1280 y a 390 px.

## 4. Pantallas del event owner

- [x] 4.1 `owner-mis-eventos.html`: listado con el estado de cada evento (borrador, publicado, finalizado, cancelado; los reprogramados se marcan con su fecha nueva) y acceso a crear. Verificar a 1280 y a 390 px.
- [x] 4.2 `owner-evento-form.html` y `owner-zonas.html`: formulario de evento con alta de recinto, y sectores con zonas numeradas (filas y asientos por fila) y generales (capacidad). Verificar a 1280 y a 390 px.
- [x] 4.3 `owner-gestion.html`: datos del evento y acciones publicar, reprogramar, cancelar y borrar, con sus confirmaciones y mensajes. Verificar a 1280 y a 390 px.

## 5. Pantallas del administrador

- [x] 5.1 `admin-cuentas.html` y `admin-cuenta.html`: búsqueda, filtros, paginación y detalle con «Restablecer contraseña» y su confirmación. Verificar a 1280 y a 390 px.
- [x] 5.2 `admin-event-owners.html` y `admin-devoluciones.html`: alta de event owner y listado de devoluciones con filtro por estado y acciones aprobar o rechazar con nota. Verificar a 1280 y a 390 px.

## 6. Índice, navegación y PDF

- [x] 6.1 `docs/mockups/index.html`: portada con las pantallas por rol, miniaturas, enlaces y la tabla pantalla → ruta del frontend → componente React. Enlazar los botones de cada mockup para recorrer los flujos de cada rol.
- [x] 6.2 `docs/mockups/fuente/generar_mockups.py`: capturas a 1280 × 800 y a 390 × 844, presentación con portada, índice y una página por pantalla (las dos capturas, más la nota de qué muestra, la ruta y los estados), y salida en `docs/mockups/mockups-tik-quet.pdf`. Antes de capturar, el script verifica que todos los enlaces internos y las rutas a los logos existan y que las fuentes hayan cargado, y falla con un mensaje claro si algo no está. Verificar corriéndolo dos veces: la segunda corrida tiene que dar el mismo resultado.
- [x] 6.3 Revisar el PDF renderizado página por página: la marca aplicada sin desvíos, nada cortado, textos legibles en las capturas de celular y un tamaño razonable (que no supere los 15 MB).
- [x] 6.4 Escribir `docs/mockups/README.md` (cómo ver el prototipo y cómo regenerar el PDF) y sumar al `README.md` del repo una sección «Marca y mockups» con los enlaces. Verificar que los comandos documentados funcionen tal como están escritos.

## 7. Verificación

- [ ] 7.1 Confirmar que el change no toca código de la app (el `git diff` contra `dev` muestra solo `docs/`, `README.md` y `openspec/`), y que el CI existente de backend y frontend sigue corriendo y pasando en el PR sin cambios en su configuración.

## Workflow follow-up

- Archivar el change con `/opsx:archive`.
- El usuario hace `git add`, `commit`, `push` y el PR de `feature/mockups-pantallas` a `dev`.
