# Design

## Context

El motivo y el alcance están en `proposal.md`. Lo que condiciona el enfoque:

- **El manual de marca define la identidad**, en `docs/marca/`:
  - Paleta: Naranja Pulso `#FF5A1F` como primario, Naranja Profundo `#C2410C` para texto de acento, Lima Neón `#C6F432` y Violeta Butaca `#6D3BEB` como acentos, más los neutros (Tinta Noche, Grafito, Humo, Bruma, Arena, Crema Papel) y los colores de estado para fondo claro y oscuro.
  - Tipografías: Bricolage Grotesque para títulos, DM Sans para la interfaz y DM Mono para los datos de la entrada.
  - Componentes: botones en forma de píldora, tarjeta de evento, la entrada y el feed vertical «Descubrí».
  - Los SVG del logo y los scripts que generan el manual con Python y Playwright.
- **La app tiene hoy estas pantallas** en `frontend/src/pages/`:
  - Público y cliente: Cartelera, Evento, Reserva, Compras, Login, Registro, Verificar, Olvide, Restablecer, Perfil y CambiarContrasenia.
  - Event owner (`owner/`): MisEventos, NuevoEvento, FormularioEvento, GestionEvento y Zonas.
  - Administrador (`admin/` y `AdminDevoluciones`): AdminUsuarios, AdminUsuario, AdminEventOwners y AdminDevoluciones.

  Los mockups cubren esas mismas pantallas y sus estados reales: reserva vigente y vencida, compra confirmada, evento cancelado, devolución pendiente, aprobada y rechazada, y cuenta bloqueada.
- **No hay comunicación entre servicios en este change**, ni sync ni async: los mockups son archivos estáticos que no llaman a ninguna API.

## Goals / Non-Goals

**Goals:**
- Que cada pantalla se pueda ver en el navegador, en escritorio y en celular, con la marca aplicada sin desvíos del manual.
- Que el prototipo se pueda recorrer siguiendo los flujos de cada rol.
- Que el PDF se pueda regenerar con un comando, sin pasos manuales.
- Que el CSS de los mockups sirva después como punto de partida para aplicar la marca al frontend React.

**Non-Goals:**
- Cambiar el frontend React, sus tests o su CSS.
- Diseñar funcionalidades que la app no tiene. La recomendación personalizada es de la Etapa II, así que la pestaña «Para vos» del feed se muestra marcada como «próximamente» y sin contenido inventado.
- Prototipo interactivo con datos reales o validaciones de formulario.

## Decisions

### 1. Una página HTML responsive por pantalla, no dos dibujos

Cada pantalla es un único `docs/mockups/pantallas/<rol>-<pantalla>.html` que se adapta con media queries: la versión de escritorio y la de celular son la misma página a 1280 px y a 390 px.

- *Por qué*: es como se va a construir la app real. Obliga a resolver el layout responsive ahora y evita que las dos versiones se desincronicen.
- *Alternativa descartada*: dibujar cada versión por separado, en Figma o en dos HTML. Es más libre, pero duplica el trabajo, las versiones se separan con el tiempo y no deja nada reutilizable para React.

### 2. Tokens de la marca en una hoja de estilos compartida

`docs/mockups/css/tikquet.css` declara los colores, las tipografías, los radios, los espacios y los componentes (botón, tarjeta, campo, insignia, entrada y barra de navegación) como variables y clases, con los valores exactos del manual. Las páginas no repiten colores sueltos. Los logos se toman de `docs/marca/logo/` con rutas relativas, sin copiarlos.

- *Alternativa descartada*: Tailwind o un framework de componentes. Agrega una dependencia y un build para algo estático, y no se traduce directo al CSS plano del frontend actual.

### 3. Modo claro como base, oscuro donde el manual lo pide

Las pantallas usan el fondo Crema Papel y las tarjetas blancas. El feed «Descubrí» del celular y la entrada van en oscuro (Tinta Noche y Grafito), como en el manual. No se arma un selector de tema: es una decisión para cuando se aplique la marca a la app.

### 4. Navegación del prototipo

- `docs/mockups/index.html` es la portada: lista las pantallas por rol, con miniaturas y enlaces.
- Cada pantalla tiene una franja superior discreta («Mockup · rol · pantalla · índice»), distinguible de la interfaz.
- El marco común (franja de mockup, encabezado de la app según el rol y barra inferior del celular) lo arma `js/mockup.js` a partir de los atributos `data-rol`, `data-actual` y `data-titulo` del `<body>`. Así cada página tiene solo su contenido y la navegación queda igual en todas. No es código de la app.
- Los botones y enlaces que en la app llevan a otra pantalla enlazan a su mockup, de modo que se pueden recorrer los flujos de punta a punta.
- Los estados alternativos de una pantalla (vencida, confirmada, vacía, error) se ven como variantes en la misma página, separadas y rotuladas, o con un ancla.

### 5. Datos ficticios y coherentes

Todos los mockups usan el mismo set inventado: eventos, recintos, usuarios, órdenes y códigos de entrada, con precios en pesos y fechas en formato argentino. No se usan nombres de artistas, lugares ni marcas reales. Un evento sigue igual en la cartelera, en su detalle, en la reserva y en la entrada comprada.

### 6. Generación del PDF con Playwright, igual que el manual

`docs/mockups/fuente/generar_mockups.py` hace tres cosas:
1. Abre cada página con Chromium a 1280 × 800 y a 390 × 844, y saca capturas de página completa.
2. Arma un HTML de presentación: portada, índice por rol y, para cada pantalla, las dos capturas lado a lado con una nota (qué muestra, a qué ruta de la app corresponde y qué estados contempla).
3. Lo imprime a `docs/mockups/mockups-tik-quet.pdf`.

Las capturas se cortan en tramos del alto que entra en una hoja A4 apaisada. Si el último resto es corto, se une al tramo anterior. Además, el script tiene dos opciones para revisar el resultado: `--capturas` saca solo las capturas (todas o las indicadas con `--solo`), y `--revisar` guarda una imagen por página del PDF.

- *Por qué*: el manual ya usa Python y Playwright, así que el equipo tiene una sola herramienta. Además el PDF siempre refleja los HTML.
- *Alternativa descartada*: imprimir cada HTML a PDF directamente. Sale una página por pantalla y por tamaño, sin notas ni índice, y el celular queda mal escalado.

### 7. Correspondencia con la app

El índice y el PDF incluyen una tabla `pantalla del mockup → ruta del frontend → componente React`, por ejemplo `cliente-reserva.html → /reservas/:id → pages/Reserva.jsx`. Así el change que aplique la marca sabe qué archivo tocar por cada pantalla.

## Risks / Trade-offs

- **[Riesgo] Los mockups muestran algo que la app no hace** → Cada pantalla se arma mirando su componente actual, y lo que es de etapas futuras se rotula como «próximamente».
- **[Riesgo] Las Google Fonts no cargan al generar el PDF** → El script espera a `document.fonts.ready` y falla con un mensaje claro si las fuentes no cargaron, en vez de generar un PDF con tipografías de respaldo.
- **[Trade-off] El PDF crece por las capturas** → Las capturas van en JPEG de buena calidad y no en PNG. El tamaño final se revisa en las tareas.
- **[Riesgo] La marca evoluciona y los mockups quedan viejos** → Los colores salen de un único CSS de tokens y el PDF se regenera con un comando.
