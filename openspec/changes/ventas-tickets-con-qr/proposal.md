# Propuesta: Tickets con datos del evento y QR rotativo

## Why

Hoy cada entrada de `Mis compras` muestra solo el asiento, el precio y la fecha: no dice de qué evento es, ni en qué recinto ni en qué zona, porque `GET /ventas/compras` devuelve `evento_id` y `zona_id` y el frontend no los resuelve. Además la entrada no tiene nada que se pueda presentar en el acceso. Este change completa la entrada con los datos del evento y le agrega un QR que cambia cada 5 minutos, para que una captura de pantalla compartida deje de servir enseguida.

## What Changes

- **Datos del evento en cada entrada (`frontend/`)**:
  - `Mis compras` pide `GET /api/eventos/{id}` una vez por evento distinto de las órdenes y muestra en cada entrada el nombre del evento, el recinto (nombre y localidad), el sector y la zona.
  - `eventos` sigue siendo el dueño de esos datos: `ventas` no los copia ni los consulta.
  - Si `eventos` no responde para un evento, sus entradas muestran `Evento #<id>` y el resto de los datos que ya trae `ventas` (asiento, precio, fecha y estado de la devolución), sin bloquear la pantalla.
- **Código de acceso rotativo (`services/ventas`)**:
  - Al pagar una reserva, `ventas` genera un secreto aleatorio por cada ítem de la orden (`orden_items`). El secreto nunca sale de `ventas`.
  - Nuevo endpoint `GET /ventas/compras/qr` (cliente): devuelve, para cada ítem vigente del cliente, el contenido del QR de la ventana de tiempo actual, junto con el instante en que vence y los segundos que faltan.
  - El código se deriva del secreto del ítem y del número de ventana (5 minutos por defecto, configurable por variable de entorno), así que cambia solo al pasar de ventana y no se guarda ningún código.
  - Un ítem es vigente si la orden es del cliente, su devolución no fue aprobada, el evento no está cancelado y no pasaron más de 6 horas desde el inicio (configurable). Así quien llega tarde todavía puede entrar. Los ítems no vigentes no reciben código.
  - Migración Alembic `0006` que agrega el secreto a `orden_items` y lo completa para las compras ya existentes.
- **QR en la entrada (`frontend/`)**:
  - Cada entrada vigente muestra su QR chico en el talón, con una cuenta regresiva hasta el próximo cambio. Al tocarlo se abre ampliado para escanearlo en el acceso. Al vencer, la pantalla pide los códigos nuevos con una sola llamada para todas las entradas. Si falla la red, sigue mostrando el último QR y reintenta sola.
  - Las entradas no vigentes (devueltas, de eventos cancelados o cuyo plazo de acceso ya pasó) no muestran QR y conservan su número, su orden y el estado de su devolución.
  - La entrada deja de mostrar el estado del evento (insignias «Evento finalizado» y «Evento cancelado»): con el plazo de acceso, «Evento finalizado» aparecía junto a un QR válido. Se mantienen el estado de la devolución y la presentación anulada.
  - Nueva dependencia `qrcode.react` para dibujar el QR en el navegador.
- **Mockups**: la pantalla `cliente-compras.html` se actualiza con la entrada completa y el QR.
- **Fuera de alcance**: validar el código en la puerta (check-in) y marcar la entrada como usada. El formato del contenido del QR queda definido para que ese change futuro pueda verificarlo sin cambiar lo que se muestra.

## Capabilities

### New Capabilities
- `ventas/codigo-de-acceso`: secreto por ítem comprado y código de acceso rotativo por ventana de tiempo, entregado solo al dueño de la compra y solo mientras la entrada está vigente.

### Modified Capabilities
- `interfaz/identidad-visual`: se agregan dos requirements sobre la entrada de `Mis compras`, que suma el nombre del evento, recinto, sector y zona, y el QR rotativo con su cuenta regresiva y su vista ampliada, y define qué se muestra si `eventos` no responde. Además se modifica el escenario «Entradas compradas en Mis compras» del requirement «Componentes de interfaz y navegación por rol»: la entrada ya no muestra el estado del evento.

## Impact

- **Código afectado**:
  - `services/ventas/app/models.py`, `services/ventas/app/servicio.py`, `services/ventas/app/routers/ventas.py`, `services/ventas/app/config.py` y un módulo nuevo para el cálculo del código.
  - Nueva migración `services/ventas/alembic/versions/0006_secreto_orden_items.py`.
  - Tests en `services/ventas/tests/`.
  - `frontend/src/pages/Compras.jsx`, `frontend/src/estilos.css`, `frontend/package.json` y tests en `frontend/src/pages/Compras.test.jsx`.
  - `docs/mockups/` (fuente y HTML generado de `cliente-compras.html`).
- **APIs**:
  - Nuevo `GET /api/ventas/compras/qr` (cliente). Responde con `Cache-Control: no-store`.
  - `GET /api/ventas/compras` y `GET /api/eventos/{id}` no cambian su contrato.
- **Gateway**: sin cambios. `/api/ventas/*` ya exige token y reenvía la identidad; el nuevo endpoint cae en el grupo de rate limit general.
- **Configuración**: nuevas variables `QR_VENTANA_SEGUNDOS` (por defecto 300) y `QR_HORAS_TRAS_INICIO` (por defecto 6) en `ventas`.
- **Comunicación entre servicios**: no se agrega ninguna. El frontend consulta a `eventos` y a `ventas` por separado a través del gateway.
