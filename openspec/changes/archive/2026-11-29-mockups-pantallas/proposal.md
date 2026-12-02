# Proposal

## Why

La Etapa I incluye los mockups de las pantallas, y todavía no existen. Además, la app ya tiene marca propia, **Tik-quet**, con un manual de identidad en `docs/marca/` que nunca se aplicó a ninguna pantalla y que todavía no está en el repositorio. Los mockups muestran cómo se ve la ticketera completa con esa marca. Sirven como entregable de la etapa y como referencia para el change que después la aplique al frontend real.

## What Changes

- **Prototipo navegable** en `docs/mockups/`: una página HTML por pantalla, con la paleta, las tipografías, los botones, las tarjetas y la entrada que define el manual. Las páginas están enlazadas entre sí siguiendo los flujos reales, por ejemplo cartelera → evento → reserva → pago → mis compras.
- **Todas las pantallas que hoy tiene la app, agrupadas por rol**, cada una en versión escritorio (1280 px) y celular (390 px):
  - **Público**: cartelera (en celular, como el feed vertical «Descubrí» del manual), detalle del evento con mapa de asientos y zonas generales, login, registro, olvidé mi contraseña y restablecer.
  - **Cliente**: reserva con el tiempo restante y pago, mis compras con sus entradas, pedido de devolución, perfil y cambio de contraseña.
  - **Event owner**: mis eventos, crear y editar evento, sectores y zonas, y la gestión del evento (publicar, reprogramar, cancelar).
  - **Administrador**: listado y detalle de cuentas, alta de event owners y gestión de devoluciones.
- **PDF de mockups** (`docs/mockups/mockups-tik-quet.pdf`) generado desde esas páginas, con las dos versiones de cada pantalla y una nota de qué muestra y qué estados contempla.
- **Script reproducible** que captura las pantallas y arma el PDF, con la misma herramienta que ya usa el manual de marca.
- **El manual de marca entra al repositorio** (`docs/marca/`) en este mismo change, porque los mockups dependen de él.

Este change no modifica la app: el frontend React sigue como está.

## Capabilities

### New Capabilities

Ninguna. Los mockups son documentación de diseño y no cambian el comportamiento del sistema, por eso el change no lleva specs (`skip_specs: true`). Cuando la marca se aplique al frontend, ese change sí va a modificar las specs que correspondan.

### Modified Capabilities

Ninguna.

## Impact

- **Archivos nuevos**: `docs/mockups/` (páginas HTML, hoja de estilos con los tokens de la marca, script de generación y PDF) y `docs/marca/` (manual, logos y scripts, que hoy no están en el repositorio).
- **README**: un enlace a la marca y a los mockups.
- **Sin cambios** en servicios, gateway, frontend, base de datos ni CI.
- **Dependencias**: solo para regenerar el PDF hacen falta Python, Playwright con Chromium y conexión para las Google Fonts, igual que el manual. Para ver los mockups alcanza con abrir los HTML en el navegador.
