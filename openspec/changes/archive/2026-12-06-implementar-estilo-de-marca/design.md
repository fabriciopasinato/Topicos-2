# Design

## Context

El frontend React actual (`frontend/`) mantiene la hoja de estilos provisoria original (`frontend/src/estilos.css`: paleta azul `#3b5bdb`, fuente `system-ui`, encabezado con texto `"Ticketera"` y cambio automático por `@media (prefers-color-scheme: dark)`), mientras que en `docs/marca/` y `docs/mockups/` ya existen el manual de marca de **Tik-quet**, los 13 SVG oficiales del logotipo, `docs/mockups/css/tikquet.css` y `docs/mockups/css/acceso.css`.

Al mismo tiempo, los mockups (`mockups-pantallas`) quedaron desfasados respecto a los cambios implementados después en `frontend/src/` (`eventos-catalogo-ampliado`, `descubrimiento-busqueda-y-relacionados` y `para-vos-recomendaciones`): falta la pantalla `/buscar` (`Buscar.jsx`), «Para vos» sigue rotulada como «próximamente» en `publico-cartelera.html`, `publico-evento.html` no muestra «Relacionados» ni géneros, `cliente-perfil.html` no muestra «Tu historial», y `owner-evento-form.html` no incluye localidad/provincia en el alta de recinto ni el selector de géneros por categoría. En `tikquet.css` también hay dos desvíos menores respecto a la página 11 del manual: `--aviso` usa `#B45309`/`#FBBF24` en vez de `#A35A00`/`#FFC23D`, y `--info` usa `#6D3BEB`/`#B79CFF` en vez de `#2563EB`/`#7EA8FF`.

**Comunicación entre servicios:** este change no agrega, modifica ni elimina comunicaciones entre servicios (ni sync HTTP ni async por colas). El frontend conserva exactamente las mismas llamadas HTTP sync al `gateway` bajo `/api/...`, y `docs/mockups/` continúa siendo un prototipo HTML/CSS/JS estático sin llamadas de red a APIs.

## Goals / Non-Goals

**Goals:**
- Incorporar todos los tokens, tipografías, logotipos SVG, contrastes WCAG 2.2 y componentes del manual de marca en `frontend/`, fijando el modo claro (`Crema Papel` `#FFF6EC`) y reservando los fondos oscuros (`Tinta Noche` / `Grafito`) únicamente para bloques puntuales.
- Adaptar tanto las pantallas originales como las nuevas vistas y componentes de descubrimiento (`Buscador`, `Buscar`, `ParaVos`, `Relacionados`, `TuHistorial`, `EstadoVenta`) sin alterar contratos de API ni romper las aserciones accesibles de Vitest.
- Actualizar todos los HTML de `docs/mockups/pantallas/`, `tikquet.css`, `mockup.js`, `index.html`, `README.md` y `generar_mockups.py` para lograr paridad con la aplicación actual y validar todos sus recursos y enlaces.

**Non-Goals:**
- Implementar un selector de tema claro/oscuro o mantener soporte para `prefers-color-scheme: dark`.
- Inventar datos en el frontend React que el backend no provee hoy (por ejemplo, imágenes subidas por evento, videos en loop, o precio «Desde $ X» en `Cartelera`, `Buscar`, `ParaVos` y `Relacionados` cuyos DTOs no informan precio).
- Modificar microservicios backend, esquemas de PostgreSQL o contratos del gateway.

## Decisions

### 1. Modo claro fijo (`color-scheme: light`) con superficies oscuras puntuales
Se elimina `@media (prefers-color-scheme: dark)` de `frontend/src/estilos.css` y se fija `:root { color-scheme: light; }`. El fondo general es `Crema Papel` (`#FFF6EC`), las tarjetas y paneles son `Blanco` (`#FFFFFF`), y los fondos oscuros (`Tinta Noche` `#1A1423` y `Grafito` `#2A2233` mediante la clase `.oscuro` o bloques específicos) se aplican únicamente en la portada de cartelera, el panel lateral de marca `.acceso-marca`, el cuerpo de la entrada `.entrada .cuerpo` y la píldora de cuenta regresiva `.tiempo`.

- *Alternativa descartada*: mantener `prefers-color-scheme: dark` invirtiendo toda la app. Se descartó porque el usuario definió fijar el modo claro como en `docs/mockups/` y porque la mayoría de los componentes de entrada y acceso ya combinan claro y oscuro de forma intencional.

### 2. Alineación de tokens en `tikquet.css` y CSS plano en `frontend/src/estilos.css`
Ambos archivos comparten la misma definición de variables CSS y clases de componentes, corrigiendo en `docs/mockups/css/tikquet.css` los valores de estado para que coincidan con la página 11 del manual (`--aviso: #A35A00`, `--aviso-osc: #FFC23D`, `--info: #2563EB`, `--info-osc: #7EA8FF`). En `frontend/src/estilos.css` se conserva CSS plano sin agregar Tailwind ni librerías de componentes, aprovechando que Vite ya empaqueta la hoja única importada desde `main.jsx`.

- *Alternativa descartada*: importar `docs/mockups/css/tikquet.css` directamente desde fuera de `frontend/`. Se descartó porque `frontend/Dockerfile` copia únicamente el directorio `frontend/` en el contexto de build de la imagen Docker.

### 3. Copiar los SVG requeridos a `frontend/public/marca/logo/` y cargar Google Fonts con fallback
Los archivos SVG del logotipo (`tikquet-favicon.svg`, `tikquet-logo-horizontal.svg`, `tikquet-logo-horizontal-fondo-oscuro.svg`, `tikquet-isotipo.svg`) se copian desde `docs/marca/logo/` a `frontend/public/marca/logo/` para que Vite y Nginx los sirvan en `/marca/logo/...` sin depender de rutas fuera de `frontend/`. Las familias `Bricolage Grotesque` (600, 700, 800), `DM Sans` (400, 500, 700) y `DM Mono` (400, 500) se cargan desde Google Fonts en `frontend/index.html` con las pilas de respaldo definidas en la página 13 del manual (`system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` y `ui-monospace, monospace`).

- *Alternativa descartada*: empaquetar fuentes locales `.woff2` dentro del repo. Agrega peso binario innecesario y se puede incorporar más adelante sin cambiar las declaraciones `--f-titulo`, `--f-texto` y `--f-dato`.

### 4. Afiches geométricos CSS por categoría y fidelidad a los DTOs reales
Como los endpoints de eventos y descubrimiento no incluyen URL de imagen, se crea un componente `AficheEvento` que asigna la composición CSS de `tikquet.css` según el código `tipo` del evento (`recital` → `a1`, `teatro` → `a2`, `deporte` → `a3`, `festival` → `a4`, `conferencia` → `a5`, cualquier otro → base violeta con franjas), mostrando la insignia de categoría en `Lima Neón` y el bloque de fecha en `Tinta Noche` cuando aplica.

En las tarjetas de listado (`Cartelera`, `Buscar`, `ParaVos`, `Relacionados`), no se muestran precios simulados; en `Compras.jsx`, cada entrada usa el diseño `.entrada` del manual mostrando los datos reales del ticket (asiento o entrada general, precio en `DM Mono`, fecha, estado de evento y devolución, y el talón claro con el identificador real disponible y sin QR codificado).

### 5. Compatibilidad semántica y accesibilidad con la suite de Testing Library
El análisis de los tests actuales en `frontend/src/` detectó tres restricciones concretas de DOM y accesibilidad que guían la implementación de las vistas React:
1. **Enlace de marca (`App.test.jsx`)**: reemplazar el texto `"Ticketera"` por `<img src="/marca/logo/tikquet-logo-horizontal.svg" alt="Tik-quet" />` cambia el nombre accesible del enlace a `"Tik-quet"`, por lo que se actualiza esa aserción en `App.test.jsx`.
2. **Único `<nav>` activo (`Admin.test.jsx`)**: `Admin.test.jsx` consulta `screen.getByRole("navigation")` en singular. Si se renderizaran simultáneamente `<nav>` en `.app-barra` y otro `<nav>` en `.app-tabbar` oculto solo por CSS (`display: none` no siempre evita ambigüedad o exige media queries), `getByRole("navigation")` fallaría al encontrar dos elementos. Por eso, la barra inferior móvil `.app-tabbar` se renderiza únicamente cuando `window.matchMedia("(max-width: 720px)")` coincide (con listener de `change` y fallback seguro en `jsdom` donde el default es escritorio), garantizando un único `navigation` activo por viewport.
3. **Nombre accesible de tarjetas y un único árbol en `Cartelera`**: en `Cartelera`, `Buscar`, `ParaVos` y `Relacionados`, el `<Link to="/eventos/...">` permanece exclusivamente sobre el título (`evento.nombre`) dentro de `<h2>`/`<h3>` (pudiendo ampliar el área clicable de la tarjeta por CSS), de modo que `getByRole("link", { name: evento.nombre })` siga coincidiendo exactamente. Además, `Cartelera.jsx` mantiene un único árbol DOM responsivo y el encabezado `<h1>Cartelera</h1>` visible dentro de la portada.

### 6. Actualización de `docs/mockups/` y verificación de enlaces sin navegador
Se actualiza `docs/mockups/` de punta a punta para reflejar la plataforma actual:
- `js/mockup.js`: agrega `Buscar` (`publico-buscar.html`) a la navegación de escritorio y a la barra móvil de los roles correspondientes.
- `pantallas/publico-buscar.html`: nueva pantalla con buscador en lenguaje natural, pastillas removibles de filtros interpretados, resultados con chips de `EstadoVenta` (`Últimas entradas` con estilo `Aviso` y `Agotado` con estilo `Error`) y variante sin resultados.
- `pantallas/publico-cartelera.html`: incorpora el buscador arriba del catálogo, activa la sección «Para vos» con tarjetas y motivos (eliminando el rótulo «próximamente» de Etapa I tanto en escritorio como en la pestaña del feed móvil) y muestra géneros y estado de venta.
- `pantallas/publico-evento.html`: agrega géneros, localidad/provincia del recinto y la sección «Relacionados» al pie.
- `pantallas/cliente-perfil.html`: agrega la tarjeta «Tu historial» con conteos, últimas vistas y confirmación de borrado.
- `pantallas/owner-evento-form.html`: agrega `Localidad` y `Provincia` en el alta de recinto y el `fieldset` de `Géneros (hasta 5)` según categoría.
- Resto de `docs/mockups/pantallas/*.html`, `_componentes.html`, `index.html` y `README.md`: actualización de enlaces, tabla de correspondencia con `frontend/src/` y nuevos chips/componentes.
- `fuente/generar_mockups.py`: suma `publico-buscar.html` a `LISTA`, actualiza las notas de cada pantalla y agrega un subcomando/flag `--verificar` que ejecuta `verificar_enlaces(estricto=True)` sin requerir Playwright instalado (dejando la regeneración de miniaturas y PDF para entornos con Playwright y Chromium instalados).

## Risks / Trade-offs

- **[Riesgo] Selectores en tests de Vitest tras reestructurar JSX** → Mitigación: preservar etiquetas (`<label>`), roles ARIA, textos de botones/mensajes y nombres de links en todos los componentes, corriendo `npm test` después de cada bloque de pantallas.
- **[Riesgo] Playwright/Chromium no instalado en el entorno local o de CI** → Mitigación: desacoplar `--verificar` en `generar_mockups.py` para validar 100 % de los HTML, enlaces internos, CSS y SVG en Python puro sin dependencias externas, y regenerar `mockups-tik-quet.pdf` y `img/miniaturas/` cuando Playwright esté disponible.
- **[Trade-off] Fuentes servidas desde Google Fonts en lugar de autoalojadas** → Mitigación: se definen exactamente las pilas de respaldo recomendadas en el manual para no degradar legibilidad sin conexión y evitar cargar archivos binarios de fuentes en esta etapa.
