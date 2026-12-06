# Tasks

Se trabaja en la rama `feature/implementar-estilo-de-marca` (creada desde `dev`) y vuelve por PR a `dev` con el CI en verde. Este change no modifica modelos de datos ni agrega migraciones Alembic.

## 1. Assets de marca, documento base y sistema de estilos en `frontend/`

- [x] 1.1 Copiar los logotipos SVG oficiales necesarios desde `docs/marca/logo/` a `frontend/public/marca/logo/` (`tikquet-favicon.svg`, `tikquet-logo-horizontal.svg`, `tikquet-logo-horizontal-fondo-oscuro.svg`, `tikquet-isotipo.svg`) sin modificar su trazado. Actualizar `frontend/index.html` con `<title>Tik-quet</title>`, el favicon SVG y las tipografías `Bricolage Grotesque` (600, 700, 800), `DM Sans` (400, 500, 700) y `DM Mono` (400, 500). Verificar con `npm run build` en `frontend/` que los SVG se copian a `dist/marca/logo/`.
- [x] 1.2 Reescribir `frontend/src/estilos.css` aplicando los tokens del manual en **modo claro fijo** (`color-scheme: light`, sin `@media (prefers-color-scheme: dark)`): paleta (`Crema Papel` `#FFF6EC`, `Blanco` `#FFFFFF`, `Tinta Noche` `#1A1423`, `Grafito` `#2A2233`, `Naranja Pulso` `#FF5A1F` con texto `Tinta Noche`, `Naranja Profundo` `#C2410C`, `Lima Neón` `#C6F432`, `Violeta Butaca` `#6D3BEB`, `Arena` `#EADFD3`, `Humo` `#6B6275`, `Bruma` `#B8AFC2`), estados exactos de la página 11 (`Éxito`, `Error`, `Aviso` `#A35A00`/`#FFC23D`, `Información` `#2563EB`/`#7EA8FF`), jerarquía tipográfica con respaldos, botones píldora (`48 px` / `40 px`) y foco visible `3 px`, paneles, chips, afiches `.afiche.a1..a5`, formularios, tablas, mapa de asientos, `.acceso`, `.entrada` y estilos de descubrimiento (`.buscador`, `.pastillas`, `.para-vos`, `.relacionados`, `.historial`). Verificar en `frontend/` con `npm run build` que el CSS compila sin errores.

## 2. Shell de navegación y componentes compartidos (`frontend/src/`)

- [x] 2.1 Actualizar `Encabezado` y la estructura principal en `frontend/src/App.jsx` para mostrar el logotipo horizontal oficial (`alt="Tik-quet"` enlazado a `/`), acceso directo a `/buscar`, enlaces por rol autenticado y barra inferior móvil `.app-tabbar` renderizada solo cuando coincide `matchMedia("(max-width: 720px)")` (para conservar un único `<nav>` activo en escritorio y `jsdom`). Actualizar `frontend/src/App.test.jsx` (`"Tik-quet"`) y agregar tests en Vitest que verifiquen el logotipo oficial, el enlace a `/buscar` y la navegación por rol.
- [x] 2.2 Crear el componente compartido `AficheEvento` (composición `.afiche.a1..a5` según `tipo`, insignia de categoría en `Lima Neón` y bloque de fecha) y adaptar `Campo.jsx`, `Mensaje.jsx`, `Buscador.jsx` y `EstadoVenta.jsx` (usando estilo de estado `Aviso` para «Últimas entradas» y `Error` para «Agotado») conservando atributos `aria-*` y nombres accesibles. Agregar/actualizar tests unitarios de estos componentes en Vitest.

## 3. Páginas públicas, de acceso y de descubrimiento (`frontend/src/`)

- [x] 3.1 Adaptar `Cartelera.jsx`, `ParaVos.jsx` y `Buscar.jsx` al diseño Tik-quet: portada oscura en `Tinta Noche` con la frase de marca y `<h1>Cartelera</h1>`, buscador estilizado, sección «Para vos» con tarjetas de marca y `.motivo`, filtros de cartelera en `.panel`, pastillas removibles `.pastillas` en `/buscar`, afiches por categoría y chips de `EstadoVenta`. Verificar y ampliar los tests de Vitest y MSW (`Buscar.test.jsx`, `ParaVos.test.jsx` y `App.test.jsx`) asegurando que no se duplica el listado en `jsdom`.
- [x] 3.2 Adaptar `Evento.jsx` y `Relacionados.jsx` con cabecera de evento (afiche `AficheEvento`, bloque de fecha, localidad y provincia del recinto, géneros), mapa de asientos con `.escenario` y leyenda, selector de zona general, resumen lateral y grilla de relacionados. Verificar en Vitest con `Evento.test.jsx` y `ParaVos.test.jsx`.
- [x] 3.3 Adaptar `Login.jsx`, `Registro.jsx`, `Verificar.jsx`, `Olvide.jsx` y `Restablecer.jsx` al diseño `.acceso` con panel lateral `.acceso-marca` (en `Tinta Noche`, isotipo SVG y frase «Tu entrada, en un tik.») y campos/mensajes del sistema de diseño. Verificar en Vitest con `Login.test.jsx`, `Recuperacion.test.jsx` y `SesionAuth.test.jsx`.

## 4. Páginas de cliente, event owner y administrador (`frontend/src/`)

- [x] 4.1 Adaptar `Reserva.jsx` (temporizador `.tiempo` en `DM Mono`, resumen y estados confirmada/vencida), `Compras.jsx` (órdenes con entradas en formato `.entrada` oscuro/claro, precio e id en `DM Mono`, chips de evento/devolución y formulario de solicitud), `Perfil.jsx`, `TuHistorial.jsx` (conteos en `DM Mono`, últimas vistas y confirmación de borrado) y `CambiarContrasenia.jsx`. Verificar en Vitest con `Reserva.test.jsx`, `Compras.test.jsx`, `Perfil.test.jsx` y `ParaVos.test.jsx`.
- [x] 4.2 Adaptar las páginas de event owner (`owner/MisEventos.jsx`, `owner/NuevoEvento.jsx`, `owner/FormularioEvento.jsx`, `owner/Zonas.jsx`, `owner/GestionEvento.jsx`) y administrador (`admin/AdminUsuarios.jsx`, `admin/AdminUsuario.jsx`, `admin/AdminEventOwners.jsx`, `AdminDevoluciones.jsx`) usando paneles, tablas `.tabla`, chips de estado, selector de géneros y formulario de recinto. Verificar en Vitest con `Owner.test.jsx`, `Admin.test.jsx` y `AdminDevoluciones.test.jsx`.

## 5. Actualización integral de `docs/mockups/`

- [x] 5.1 Actualizar `docs/mockups/css/tikquet.css` (unificar `--aviso: #A35A00` / `--aviso-osc: #FFC23D` y `--info: #2563EB` / `--info-osc: #7EA8FF` según página 11 del manual, y sumar estilos para `.buscador`, `.pastillas`, `.para-vos`, `.relacionados`, `.historial`, `.opciones` de géneros y chips de `EstadoVenta`), actualizar `docs/mockups/js/mockup.js` (incorporar `Buscar` -> `publico-buscar.html` en la navegación y tabbar) y actualizar `docs/mockups/pantallas/_componentes.html`.
- [x] 5.2 Crear `docs/mockups/pantallas/publico-buscar.html` (escritorio 1280 px y celular 390 px) representando `/buscar` (`Buscar.jsx`): buscador en lenguaje natural, pastillas removibles de interpretación, tarjetas de resultado con `Últimas entradas` / `Agotado` y variante sin resultados.
- [x] 5.3 Actualizar todas las pantallas HTML existentes en `docs/mockups/pantallas/` para alinearlas con la plataforma vigente y la nueva navegación:
  - `publico-cartelera.html`: sumar buscador en lenguaje natural, activar la sección «Para vos» con recomendaciones y motivos (en escritorio y en el feed móvil, reemplazando el rótulo «Pronto») y mostrar géneros y chips de estado de venta.
  - `publico-evento.html`: sumar géneros del evento, localidad y provincia del recinto, y la sección «Relacionados» al pie.
  - `cliente-perfil.html`: sumar la tarjeta «Tu historial» con conteos, últimas vistas y confirmación de borrado.
  - `owner-evento-form.html`: sumar `Localidad` y `Provincia` en el alta de recinto y el `fieldset` de `Géneros (hasta 5)` con el aviso por cambio de categoría.
  - Revisar y ajustar coherencia visual, enlaces internos y encabezados en todas las restantes pantallas (`publico-login.html`, `publico-registro.html`, `publico-olvide.html`, `publico-restablecer.html`, `cliente-reserva.html`, `cliente-compras.html`, `cliente-contrasenia.html`, `owner-mis-eventos.html`, `owner-zonas.html`, `owner-gestion.html`, `admin-cuentas.html`, `admin-cuenta.html`, `admin-event-owners.html`, `admin-devoluciones.html`).
- [x] 5.4 Actualizar `docs/mockups/index.html` (incluir `publico-buscar.html`, flujo de búsqueda/recomendaciones y tabla de correspondencia completa con `frontend/src/`), `docs/mockups/README.md` y `docs/mockups/fuente/generar_mockups.py` (agregar `publico-buscar.html` en `LISTA`, actualizar notas y sumar `--verificar` para validar enlaces/recursos sin requerir Playwright). Si Playwright con Chromium y conexión a fuentes están disponibles, regenerar `docs/mockups/img/miniaturas/` y `docs/mockups/mockups-tik-quet.pdf`.

## 6. CI y verificación integral

- [x] 6.1 Verificar `.github/workflows/tests.yml` (manteniendo la ejecución de `pytest` de backend y `vitest` + `npm run build` de frontend en cada PR) e incorporar un paso de validación estática de enlaces y recursos de `docs/mockups/` (`python docs/mockups/fuente/generar_mockups.py --verificar`) para detectar referencias rotas en CI.
- [x] 6.2 Ejecutar `npm test` y `npm run build` en `frontend/`, correr `python3 docs/mockups/fuente/generar_mockups.py --verificar` y `docker compose config --quiet` (usando `.env.example` si no hay `.env`), confirmando que todas las comprobaciones pasan sin errores ni regresiones.

## Workflow follow-up

- Crear PR desde `feature/implementar-estilo-de-marca` hacia `dev` con todos los checks de CI en verde.
- Tras el merge, archivar el change con `/opsx:archive`.
