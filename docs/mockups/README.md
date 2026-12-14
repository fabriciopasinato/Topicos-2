# Mockups de Tik-quet

Prototipo navegable de todas las pantallas de la ticketera con la marca Tik-quet aplicada, en versión escritorio (1280 px) y celular (390 px). Es documentación de diseño en paridad con las pantallas vigentes del frontend React (incluyendo búsqueda en lenguaje natural, «Para vos», relacionados, historial, géneros y localidad/provincia de recintos).

- `index.html`: índice de pantallas por rol, con la tabla de correspondencia con el frontend.
- `pantallas/`: una página HTML por pantalla (`<rol>-<pantalla>.html`). Cada una se adapta sola a escritorio y celular. `_componentes.html` muestra las piezas comunes.
- `css/tikquet.css`: tokens y componentes con los valores del manual de marca (`docs/marca/`). Es la base para aplicar la marca al frontend.
- `js/mockup.js`: arma el marco común (franja de mockup, encabezado según el rol y barra inferior del celular). No es código de la app.
- `img/qr-decorativo.svg`: QR de adorno, no codifica nada. En la app el QR es rotativo: lo entrega `GET /api/ventas/compras/qr` y cambia cada 5 minutos.
- `fuente/generar_mockups.py`: genera `mockups-tik-quet.pdf`.

## Ver el prototipo

Las páginas cargan las Google Fonts y los logos de `docs/marca/logo/`. Abrí `index.html` en el navegador y recorré las pantallas desde ahí.

Si tu navegador bloquea el CSS al abrir archivos locales, servilos desde la raíz del repo y entrá a http://localhost:8765/mockups/:

```
python -m http.server 8765 --bind 127.0.0.1 --directory docs
```

Para ver la versión celular, achicá la ventana o usá el modo de dispositivo del navegador (F12, ícono del celular, 390 px de ancho).

## Regenerar el PDF

Desde la raíz del repo. Necesita Python 3.10+, Playwright con Chromium (`pip install playwright` y `playwright install chromium`) y conexión para las Google Fonts.

```
python docs/mockups/fuente/generar_mockups.py
```

Tarda alrededor de un minuto. Además del PDF, actualiza las miniaturas de `img/miniaturas/` que usa `index.html`.

Antes de capturar, el script verifica los enlaces entre pantallas, las rutas a los logos y que las fuentes hayan cargado. Si algo falla, corta con un mensaje y no genera el PDF.

Opciones para revisar sin pisar nada o verificar enlaces sin navegador:

```
python3 docs/mockups/fuente/generar_mockups.py --verificar
python docs/mockups/fuente/generar_mockups.py --capturas salida/ --solo cliente-reserva.html
python docs/mockups/fuente/generar_mockups.py --revisar salida/
```

- `--verificar`: valida en Python puro todos los enlaces entre pantallas, recursos CSS/SVG y que cada HTML de `pantallas/` figure en `LISTA` (sin requerir Playwright).
- `--capturas DIR`: solo captura las pantallas (todas, o las de `--solo`) en `DIR`, sin generar el PDF.
- `--revisar DIR`: genera el PDF y guarda en `DIR` una imagen por página, para revisarlo sin abrirlo.

## Agregar o cambiar una pantalla

1. Crear o editar `pantallas/<rol>-<pantalla>.html` partiendo de una existente. En `<body>` van `data-rol`, `data-actual` y `data-titulo`, y al final `<script src="../js/mockup.js"></script>`.
2. Usar las clases de `css/tikquet.css`. Si hace falta un color o un componente nuevo, se agrega ahí, con los valores del manual.
3. Si es una pantalla nueva, sumarla a `LISTA` en `fuente/generar_mockups.py` y a `index.html`.
4. Regenerar el PDF.

## Datos ficticios

Todas las pantallas usan el mismo set inventado. Ningún artista, lugar, persona ni código es real. La Plata aparece solo como ciudad.

| Evento | Tipo | Recinto | Fecha | Zonas y precios | Estado |
|---|---|---|---|---|---|
| Marea Alta en vivo | Recital | Anfiteatro Laguna Azul, La Plata | Sáb 14/3/2027 · 21:00 | Platea A (numerada, filas A a F × 12) $ 45.000 · Campo (general, 800) $ 32.000 | Publicado |
| Ola Sur Fest 2027 | Festival | Predio Costa Este, La Plata | Vie 5/2/2027 · 16:00 | Acceso general (2.000) $ 25.000 | Publicado |
| La tempestad | Teatro | Teatro Bosque Chico, La Plata | Vie 26/2/2027 · 20:30 | Platea baja (numerada) $ 30.000 · Pullman (numerada) $ 18.000 | Publicado |
| Final Liga Sur | Deporte | Estadio Río Claro, Berisso | Dom 15/3/2027 · 17:00 | Platea (numerada) $ 40.000 · Popular (general) $ 15.000 | Publicado, reprogramado (antes Dom 8/3) |
| Jornada Dev Ribera 2027 | Conferencia | Centro de Convenciones Ribera | Jue 11/3/2027 · 09:00 | Acceso general (400) $ 12.000 | Publicado |
| Dúo Aurora acústico | Recital | Sala Nébula | Sáb 20/2/2027 · 21:30 | Platea (numerada) $ 22.000 | Cancelado |
| Noche de Jazz | Recital | Centro de Convenciones Ribera | Sáb 10/4/2027 · 21:00 | sin zonas todavía | Borrador |

| Persona | Rol | Email |
|---|---|---|
| Ana Pérez (DNI 30.123.456) | Cliente | ana.perez@example.com |
| Producciones Faro | Event owner | contacto@faro.example.com |
| Administración | Administrador | admin@tik-quet.example.com |

Compra de ejemplo: orden **004218** de Ana, 2 entradas de Campo para Marea Alta en vivo, códigos `TQ-7F3K-29QX` y `TQ-7F3K-31MD`, total $ 64.000. Una segunda orden, **004102**, tiene 1 entrada de Platea baja para La tempestad, fila C asiento 7, con devolución pendiente.
