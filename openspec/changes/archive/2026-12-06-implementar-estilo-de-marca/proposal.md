# Proposal

## Why

El frontend React (`frontend/`) todavía utiliza una hoja de estilos provisoria genérica (`#3b5bdb`, tipografía de sistema, marca textual «Ticketera» y cambio automático a modo oscuro según preferencia del navegador), sin incorporar el manual de identidad visual de **Tik-quet** (`docs/marca/manual-de-marca-tik-quet.pdf`) ni los componentes definidos en `docs/mockups/`. Además, cambios posteriores a `mockups-pantallas` (`eventos-catalogo-ampliado`, `descubrimiento-busqueda-y-relacionados` y `para-vos-recomendaciones`) incorporaron funcionalidades y pantallas en la app real (`/buscar`, `Buscador`, `ParaVos`, `Relacionados`, `TuHistorial`, `EstadoVenta`, géneros por categoría y localidad/provincia en recintos) que faltan o quedaron desactualizadas en los HTML de `docs/mockups/`.

## What Changes

- **Aplicación del manual de marca al frontend React (`frontend/`)**:
  - **Modo claro fijo** como indica `docs/mockups/`: fondo principal `Crema Papel` (`#FFF6EC`), superficies en `Blanco` (`#FFFFFF`), texto principal en `Tinta Noche` (`#1A1423`) y `color-scheme: light` (se elimina `@media (prefers-color-scheme: dark)`), reservando fondos oscuros (`Tinta Noche` y `Grafito` `#2A2233`) únicamente para los bloques puntuales definidos en el manual y los mockups (portada de cartelera, panel lateral de marca en pantallas de acceso, cuerpo de la entrada y temporizador de reserva).
  - Paleta y estados alineados con las páginas 10 a 12 del manual: `Naranja Pulso` `#FF5A1F` (con texto `Tinta Noche` para cumplir WCAG 2.2 AA), `Naranja Profundo` `#C2410C`, `Lima Neón` `#C6F432` (siempre con texto `Tinta Noche`), `Violeta Butaca` `#6D3BEB` (foco en claro y acentos gráficos), neutros (`Humo`, `Bruma`, `Arena`) y colores de estado (`Éxito`, `Error`, `Aviso` `#A35A00`/`#FFC23D`, `Información` `#2563EB`/`#7EA8FF`).
  - Tipografías oficiales (`Bricolage Grotesque`, `DM Sans` y `DM Mono` con pilas de respaldo del sistema), `<title>Tik-quet</title>` y favicon oficial `tikquet-favicon.svg` en `frontend/index.html`.
  - Logotipos SVG oficiales de `docs/marca/logo/` servidos desde `frontend/public/marca/logo/` (sin redibujarlos), reemplazando el texto `"Ticketera"` del encabezado por el logo horizontal con nombre accesible `"Tik-quet"` (**BREAKING** para el selector del link de marca en tests existentes que esperaban `"Ticketera"`).
  - Adaptación de todas las vistas y componentes de React —públicas, de acceso, cliente, event owner y administrador— incluyendo los componentes de descubrimiento (`Buscador`, `Buscar`, `ParaVos`, `Relacionados`, `TuHistorial` y `EstadoVenta` usando estado `Aviso` para «Últimas entradas») y afiches geométricos CSS deterministas por categoría.
- **Actualización integral de todos los HTML y recursos de `docs/mockups/`**:
  - Alinear `docs/mockups/css/tikquet.css` con los valores exactos de `Aviso` e `Información` de la página 11 del manual y agregar estilos para buscador, pastillas de filtros removibles, tarjetas con motivo de recomendación, bloque de historial, selector de géneros y chips de estado de venta.
  - Actualizar `docs/mockups/js/mockup.js` para sumar acceso a `Buscar` (`publico-buscar.html`) en la navegación de escritorio y en la barra inferior móvil.
  - Crear `docs/mockups/pantallas/publico-buscar.html` (1280 px y 390 px) para `/buscar` (`Buscar.jsx`).
  - Actualizar todos los HTML de `docs/mockups/pantallas/` para reflejar las capacidades vigentes (`publico-cartelera.html` con buscador, sección «Para vos» activa y géneros/estados; `publico-evento.html` con géneros, localidad/provincia y «Relacionados»; `cliente-perfil.html` con «Tu historial» y borrado; `owner-evento-form.html` con localidad, provincia y géneros hasta 5) y revisar la consistencia de encabezados, enlaces y variantes en todas las pantallas existentes, `_componentes.html`, `docs/mockups/index.html`, `docs/mockups/README.md` y `docs/mockups/fuente/generar_mockups.py`.

## Capabilities

### New Capabilities
- `interfaz/identidad-visual`: Aplicación de la identidad visual Tik-quet en el frontend React (modo claro fijo con bloques oscuros puntuales, paleta accesible, tipografías, logotipos oficiales, componentes y adaptación de pantallas de descubrimiento) y paridad completa del prototipo HTML en `docs/mockups/`.

### Modified Capabilities
<!-- No cambian capacidades ni contratos funcionales de backend, gateway o infraestructura. -->

## Impact

- **`frontend/`**: `index.html`, nuevos SVG en `public/marca/logo/`, `src/estilos.css`, `src/App.jsx`, componentes (`Buscador.jsx`, `Campo.jsx`, `EstadoVenta.jsx`, `Mensaje.jsx`, `ParaVos.jsx`, `Relacionados.jsx`, `TuHistorial.jsx`, nuevo componente de afiche/tarjeta), páginas en `src/pages/` (`Cartelera.jsx`, `Buscar.jsx`, `Evento.jsx`, `Login.jsx`, `Registro.jsx`, `Verificar.jsx`, `Olvide.jsx`, `Restablecer.jsx`, `Reserva.jsx`, `Compras.jsx`, `Perfil.jsx`, `CambiarContrasenia.jsx`, `owner/*`, `admin/*`, `AdminDevoluciones.jsx`) y tests en Vitest (`App.test.jsx` y cobertura de componentes/pantallas).
- **`docs/mockups/`**: `css/tikquet.css`, `js/mockup.js`, `index.html`, `README.md`, `fuente/generar_mockups.py`, nuevo `pantallas/publico-buscar.html`, actualización de `pantallas/*.html` y regeneración de miniaturas y `mockups-tik-quet.pdf` cuando Playwright esté disponible.
- **Sin cambios** en microservicios backend (`auth`, `eventos`, `ventas`, `descubrimiento`, `embeddings`), `gateway`, bases de datos, migraciones Alembic ni `docker-compose.yml`.
