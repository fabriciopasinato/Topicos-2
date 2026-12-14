# interfaz/identidad-visual Specification

## Purpose

Definir los requisitos de identidad visual, accesibilidad, componentes y coherencia entre el frontend React y el prototipo HTML de `docs/mockups/` según el manual de marca de Tik-quet.

## Requirements

### Requirement: Marca, logos oficiales y metadatos del documento
El frontend SHALL mostrar el título de documento `Tik-quet`, enlazar el favicon oficial `tikquet-favicon.svg` y presentar en el encabezado principal el logotipo horizontal oficial en SVG con nombre accesible `"Tik-quet"` enlazado a la portada (`/`), sin reemplazarlo por texto plano ni deformar sus proporciones.

#### Scenario: Encabezado y metadatos en la aplicación
- **WHEN** un visitante abre cualquier ruta de la aplicación
- **THEN** el documento tiene título `Tik-quet`, enlaza el favicon oficial y el encabezado muestra un único enlace a `/` con nombre accesible `"Tik-quet"` y el logotipo horizontal oficial

#### Scenario: Identidad en pantallas de acceso
- **WHEN** un visitante abre el ingreso, el registro o la recuperación de contraseña en escritorio
- **THEN** ve el panel institucional de marca en `Tinta Noche` con el logotipo o isotipo oficial y la frase de marca «Tu entrada, en un tik.» acompañando al formulario

### Requirement: Paleta en modo claro fijo, bloques oscuros puntuales y contraste accesible
El frontend SHALL fijar el modo claro de la marca (`Crema Papel` `#FFF6EC` en el fondo, `Blanco` `#FFFFFF` en superficies y `Tinta Noche` `#1A1423` en texto principal) sin invertir la paleta con `prefers-color-scheme: dark`, usando fondos oscuros (`Tinta Noche` y `Grafito` `#2A2233`) solo en portada, panel de acceso, cuerpo de entrada y temporizador. Botones primarios (`Naranja Pulso`) e insignias (`Lima Neón`) SHALL usar texto `Tinta Noche` y cada estado SHALL acompañarse de texto visible.

#### Scenario: Navegador con preferencia de tema oscuro
- **GIVEN** un navegador configurado con `prefers-color-scheme: dark`
- **WHEN** el usuario carga la aplicación
- **THEN** la interfaz conserva el esquema claro de `Crema Papel` y `Blanco` en lugar de invertir la paleta general

#### Scenario: Insignias de estado de venta con contraste y semántica de marca
- **WHEN** un evento tiene estado de venta `ultimas` o `agotado`
- **THEN** la interfaz muestra la insignia visible «Últimas entradas» con el estilo de estado `Aviso` o «Agotado» con el estilo de estado `Error`, acompañando siempre el color con el texto correspondiente

### Requirement: Jerarquía tipográfica de la marca
El frontend SHALL aplicar `Bricolage Grotesque` en títulos y display, `DM Sans` en cuerpo, etiquetas, campos y botones, y `DM Mono` en datos numéricos o tabulares (precios, códigos, filas y asientos, temporizador de reserva y conteos de historial), incluyendo pilas de respaldo del sistema para mantener la legibilidad si las fuentes externas no cargan.

#### Scenario: Datos tabulares y de entradas en fuente monoespaciada
- **WHEN** el usuario consulta una reserva activa, sus compras o su historial de recomendaciones
- **THEN** la cuenta regresiva, los precios, los datos de fila/asiento o orden y los conteos de vistas y búsquedas usan la familia monoespaciada de datos

#### Scenario: Entorno sin acceso a fuentes externas
- **WHEN** el navegador no logra descargar las fuentes desde Google Fonts
- **THEN** la interfaz permanece completamente legible usando las fuentes de respaldo configuradas

### Requirement: Componentes de interfaz y navegación por rol
El frontend SHALL estilizar botones píldora con foco visible de alto contraste, tarjetas con afiche geométrico determinista por categoría (`tipo`), formularios y tablas con bordes `Arena` y errores por campo, mapa de asientos con escenario, entradas compradas con cuerpo oscuro y talón claro, y navegación adaptada al rol en escritorio y móvil.

#### Scenario: Tarjeta de evento con afiche según categoría y acceso al detalle
- **WHEN** se lista un evento publicado en cartelera, búsqueda, recomendaciones o relacionados
- **THEN** la tarjeta muestra el afiche geométrico correspondiente a su categoría junto con la insignia de categoría y un enlace navegable al detalle con el nombre exacto del evento

#### Scenario: Navegación por rol sin duplicar la región principal
- **WHEN** un usuario autenticado como cliente, event owner o administrador navega desde escritorio o móvil
- **THEN** ve los accesos correspondientes a su rol (incluyendo búsqueda y su sección de gestión o compras) manteniendo una única región de navegación activa en escritorio

#### Scenario: Entradas compradas en Mis compras
- **WHEN** un cliente consulta sus órdenes confirmadas en `/compras`
- **THEN** cada entrada se presenta con cuerpo oscuro en `Tinta Noche`, datos de asiento o acceso general, precio, el estado de su devolución si la pidió y talón diferenciado, sin insignias del estado del evento; las entradas de un evento cancelado o con la devolución aprobada se presentan anuladas

### Requirement: Adaptación visual de búsqueda, recomendaciones e historial
Las pantallas y bloques de descubrimiento (`/buscar`, `Buscador`, `ParaVos`, `Relacionados` y `TuHistorial` en `/perfil`) SHALL aplicar los tokens y componentes de la marca —buscador en lenguaje natural con botón en píldora, pastillas removibles de filtros interpretados, sección «Para vos» con motivo visible, sección «Relacionados» en el detalle y tarjeta «Tu historial» con confirmación de borrado— preservando su comportamiento actual ante resultados vacíos o fallos parciales.

#### Scenario: Búsqueda con pastillas de filtros interpretados
- **WHEN** un visitante realiza una búsqueda en `/buscar` y el servicio devuelve filtros interpretados
- **THEN** ve las pastillas con estilo de marca y cada una conserva su botón accesible para quitar el filtro sin afectar la lectura del resto de los resultados

#### Scenario: Recomendaciones «Para vos» y «Tu historial» con el cliente autenticado
- **WHEN** un cliente con historial abre la cartelera o «Mi perfil»
- **THEN** ve «Para vos» arriba de la cartelera con tarjetas de marca y el motivo de cada recomendación, y en «Mi perfil» ve la tarjeta «Tu historial» con los conteos, los últimos eventos vistos y las acciones de borrado con confirmación

### Requirement: Prototipo de mockups actualizado y coherente con el frontend
El directorio `docs/mockups/` SHALL incluir todas las pantallas vigentes de la plataforma en versión escritorio (1280 px) y celular (390 px) con los valores exactos del manual de marca —incorporando `publico-buscar.html`, «Para vos» activa en `publico-cartelera.html`, «Relacionados» en `publico-evento.html`, «Tu historial» en `cliente-perfil.html`, y localidad, provincia y selector de géneros en `owner-evento-form.html`— sin enlaces rotos ni referencias inválidas a hojas de estilo o logotipos.

#### Scenario: Cobertura completa y enlaces válidos en los mockups
- **WHEN** se inspecciona el índice `docs/mockups/index.html` y se ejecuta la verificación de enlaces y recursos de `docs/mockups/`
- **THEN** todas las pantallas del frontend (incluida `/buscar`) figuran en el índice, enlazan entre sí según los flujos reales y todas las referencias a HTML, CSS, JS y SVG existen en disco

### Requirement: Datos del evento en cada entrada comprada
Cada entrada de `/compras` SHALL mostrar el nombre del evento, el recinto con su localidad, y el sector y la zona, tomados del servicio `eventos`. El frontend SHALL pedir el detalle una sola vez por evento distinto, y si no lo obtiene SHALL mostrar la entrada igual con lo que informa `ventas`.

#### Scenario: Entrada con los datos del evento
- **GIVEN** una orden con un ticket del evento «Noche de Jazz», en el recinto «Teatro Coliseo» de La Plata, sector «Platea», zona «Platea baja»
- **WHEN** el cliente abre `/compras`
- **THEN** la entrada muestra «Noche de Jazz», «Teatro Coliseo · La Plata», «Platea · Platea baja», el asiento o acceso general, el precio y la fecha

#### Scenario: Varias entradas del mismo evento
- **GIVEN** dos órdenes con cuatro tickets del mismo evento
- **WHEN** el cliente abre `/compras`
- **THEN** el frontend pide el detalle de ese evento una sola vez y las cuatro entradas muestran su nombre

#### Scenario: Detalle del evento no disponible
- **GIVEN** que el detalle de un evento de las órdenes responde con error o no responde
- **WHEN** el cliente abre `/compras`
- **THEN** las entradas de ese evento muestran «Evento #<id>» junto con el asiento, el precio, la fecha y el estado de su devolución que informa `ventas`, y las entradas de los demás eventos se muestran completas

#### Scenario: Evento cancelado
- **GIVEN** una entrada de un evento que se publicó y luego se canceló
- **WHEN** el cliente abre `/compras`
- **THEN** la entrada muestra el nombre del evento con la presentación de entrada anulada, sin insignia de estado del evento ni QR

#### Scenario: Evento ya iniciado
- **GIVEN** una entrada de un evento que empezó hace 2 horas
- **WHEN** el cliente abre `/compras`
- **THEN** la entrada no muestra ninguna insignia de estado del evento y muestra su QR

### Requirement: QR rotativo en el talón de la entrada
Cada entrada vigente de `/compras` SHALL mostrar en el talón un QR chico con el contenido entregado por `GET /api/ventas/compras/qr` y una cuenta regresiva, y al activarlo SHALL abrirlo ampliado para escanear. Al vencer, el frontend SHALL pedir los códigos nuevos con una sola consulta para todas las entradas y reemplazar los QR. Las entradas sin código y las que se presentan anuladas SHALL NOT mostrar QR.

#### Scenario: Entrada vigente con su QR
- **GIVEN** una entrada cuyo ítem figura en la respuesta de códigos con 240 segundos restantes
- **WHEN** el cliente abre `/compras`
- **THEN** el talón muestra un QR que codifica ese contenido, accesible con un texto alternativo que identifica la entrada, y la cuenta regresiva «Cambia en 4:00»

#### Scenario: QR ampliado para escanear
- **GIVEN** una entrada vigente con su QR en el talón
- **WHEN** el cliente toca o activa con el teclado el QR
- **THEN** se abre una vista que muestra ese QR en grande sobre fondo claro, con el nombre del evento, el asiento o acceso y la cuenta regresiva, y se cierra con un botón «Cerrar» o con Escape

#### Scenario: Renovación con el QR ampliado
- **GIVEN** que el cliente tiene abierto el QR ampliado de una entrada
- **WHEN** llega el vencimiento informado
- **THEN** el QR ampliado pasa a codificar el contenido nuevo sin cerrarse

#### Scenario: Renovación al vencer
- **GIVEN** que el cliente tiene `/compras` abierta con tres entradas vigentes
- **WHEN** llega el vencimiento informado
- **THEN** el frontend hace una sola consulta de códigos y los tres QR pasan a codificar los contenidos nuevos

#### Scenario: Entrada sin código
- **GIVEN** una entrada con la devolución aprobada, de un evento cancelado, o cuyo plazo de acceso venció
- **WHEN** el cliente abre `/compras`
- **THEN** el talón no muestra QR y la entrada conserva su número, su orden y el estado de su devolución

#### Scenario: Entrada anulada con un código todavía vigente
- **GIVEN** una entrada que `/compras` informa con la devolución aprobada, mientras la última respuesta de códigos todavía la incluye
- **WHEN** el cliente abre `/compras`
- **THEN** la entrada se presenta anulada y su talón no muestra QR

#### Scenario: Salir de la pantalla
- **WHEN** el cliente deja `/compras`
- **THEN** el frontend deja de pedir códigos y de actualizar la cuenta regresiva

### Requirement: QR disponible con mala conexión
Si una consulta de códigos falla, el frontend SHALL conservar los últimos QR obtenidos y reintentar solo, con esperas crecientes de hasta 30 segundos, hasta obtener códigos nuevos. Solo SHALL mostrar un aviso cuando no tiene ningún QR para mostrar.

#### Scenario: Error en la primera consulta de códigos
- **GIVEN** que la primera consulta de códigos falla
- **WHEN** el cliente abre `/compras`
- **THEN** las entradas se muestran sin QR con el aviso «No pudimos cargar el QR» y un botón para reintentar, sin ocultar el resto de la información, y el frontend reintenta solo con esperas crecientes de hasta 30 segundos

#### Scenario: Error al renovar con mala señal
- **GIVEN** que el talón muestra el QR de una entrada vigente y la consulta de renovación falla
- **WHEN** llega el vencimiento informado
- **THEN** el talón sigue mostrando el último QR con el texto «Actualizando…», sin avisos, y el frontend reintenta solo hasta reemplazarlo por el código nuevo

#### Scenario: Vuelve la conexión o la pestaña
- **GIVEN** que el cliente tiene `/compras` abierta
- **WHEN** el navegador recupera la conexión o la pestaña vuelve a estar visible
- **THEN** el frontend pide los códigos enseguida, sin esperar el próximo vencimiento
