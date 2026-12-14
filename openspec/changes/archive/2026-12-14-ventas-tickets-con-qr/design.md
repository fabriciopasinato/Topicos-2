# Design

## Context

- `GET /ventas/compras` arma el historial solo con `ventas_db`: `orden_items` → `tickets` → `inventario_eventos` (copia de `fecha_inicio` y `cancelado` que mantiene `eventos`). Devuelve `evento_id` y `zona_id`, pero no nombres.
- `GET /eventos/{id}` ya es público en el gateway y devuelve `nombre`, `tipo`, `recinto` (con `localidad`) y `sectores[].zonas[]` con `id` y `nombre`. Un evento cancelado sigue visible si llegó a publicarse (`es_publico`), así que toda entrada comprada tiene su detalle disponible.
- Un ticket devuelto vuelve a `disponible` y puede venderse en otra orden: la compra concreta es el `orden_item`, no el ticket.
- En `ventas`, `evento_estado = finalizado` significa `fecha_inicio <= now()`: marca el inicio, no el fin del evento.

## Goals / Non-Goals

**Goals:**
- Que la entrada sea legible sin cambiar ningún contrato existente ni agregar comunicación entre servicios.
- Un código rotativo que se pueda verificar después sin guardar los códigos emitidos.
- Una sola consulta de códigos por ventana, sin importar cuántas entradas tenga el cliente.

**Non-Goals:**
- Validar el código en el acceso o marcar la entrada como usada. Se define el formato para que ese change no tenga que cambiarlo.
- Proteger contra quien tenga acceso a la sesión del cliente: el dueño puede reenviar su QR vigente a otra persona. La rotación solo acota cuánto sirve una captura.
- Un endpoint liviano de `eventos` para varios eventos a la vez (ver Riesgos).
- Cambiar el afiche de la entrada por el de la categoría del evento: se mantiene el actual.

## Decisions

### 1. El frontend compone el ticket con `eventos` y `ventas`

`Compras.jsx` obtiene las compras, junta los `evento_id` distintos y pide `GET /api/eventos/{id}` para cada uno en paralelo, tolerando fallos individuales. El sector y la zona salen de recorrer `sectores[].zonas[]` buscando el `zona_id` del ticket.

- Comunicación: frontend → gateway → `eventos` y frontend → gateway → `ventas`, ambas **sync (HTTP)**. No se agrega comunicación entre servicios.
- **Alternativa descartada: copiar nombre, recinto y zonas en `ventas`** (como `fecha_inicio`). Implica cambiar el contrato del inventario, la actualización versionada y migrar inventarios viejos, para datos que `ventas` no usa en ninguna regla. `ventas` copia `fecha_inicio` y `cancelado` porque decide con ellos; con el nombre no decide nada.
- **Alternativa descartada: que `ventas` consulte a `eventos` al armar el historial.** Acopla el historial a la disponibilidad de `eventos`, en contra de la regla de operar solo con datos propios.

### 2. Secreto por `orden_item`, generado al pagar

Columna nueva `orden_items.secreto` (32 bytes aleatorios de `secrets.token_bytes`, guardados en hex), `NOT NULL`. `pagar` la completa en el mismo `INSERT` que crea los ítems, dentro de la transacción del pago, así que un pago repetido devuelve la orden existente sin tocar los secretos.

- Va en el ítem y no en `tickets` porque un ticket revendido tiene que tener otro secreto: si estuviera en el ticket, el comprador anterior seguiría generando códigos válidos.
- Sin `server_default`: un `INSERT` que se olvide del secreto falla en vez de quedar con un valor predecible.
- **Alternativa descartada: una clave global del servicio** (`HMAC(clave, orden_item_id, ventana)`). No necesita migración, pero si la clave se filtra sirve para todas las entradas, y rotarla invalida todas a la vez.

### 3. Código = HMAC del secreto y el número de ventana (estilo TOTP)

```
ventana   = floor(unix_ahora / QR_VENTANA_SEGUNDOS)
firma     = base32(HMAC-SHA256(secreto, f"{orden_item_id}.{ventana}")[:15])
contenido = f"TQ1.{orden_item_id}.{ventana}.{firma}"
vence_at  = (ventana + 1) * QR_VENTANA_SEGUNDOS
```

- No se guarda ningún código: se recalcula. La validación futura hace la misma cuenta y puede aceptar la ventana anterior como tolerancia.
- `TQ1` versiona el formato. La firma trunca a 120 bits, en base32 son 24 caracteres sin relleno, y el contenido entra en un QR chico (versión 3 o 4) fácil de escanear.
- Las ventanas están alineadas al reloj, así que todas las entradas vencen a la vez y alcanza con una consulta por ventana. Como contrapartida, el primer código puede durar menos de 5 minutos: la cuenta regresiva lo muestra.
- Se usa `hmac` y `hashlib` de la biblioteca estándar, sin agregar una librería TOTP. RFC 6238 pide códigos numéricos de 6 dígitos para tipear, y acá el código se escanea.

### 4. Endpoint `GET /ventas/compras/qr` en lote

Respuesta:

```json
{
  "ventana_segundos": 300,
  "vence_at": "2026-12-20T21:05:00Z",
  "segundos_restantes": 183,
  "codigos": [{ "orden_item_id": 501, "contenido": "TQ1.501.5893412.K7..." }]
}
```

- Una sola consulta SQL selecciona los ítems vigentes del usuario: join `orden_items`–`ordenes`–`tickets`, `LEFT JOIN inventario_eventos`, y `NOT EXISTS` de una devolución `aprobada` del ítem. Excluye `cancelado` y `fecha_inicio + QR_HORAS_TRAS_INICIO <= now()`, y deja pasar `fecha_inicio IS NULL`.
- Al ser una única sentencia de lectura, ve un estado confirmado: una devolución o cancelación commiteada antes de que empiece la consulta la excluye, y una concurrente queda de un lado o del otro, sin error. No hacen falta locks.
- Responde `Cache-Control: no-store`. Reusa la dependencia `cliente`, que da 403 a otros roles, y el gateway ya exige token en `/api/ventas/*`.
- El cálculo vive en un módulo propio (`app/codigo_acceso.py`) con funciones puras que reciben el instante, testeables sin base.
- **Alternativa descartada: un endpoint por ítem.** Con N entradas son N consultas cada 5 minutos y N temporizadores en el front, para el mismo resultado.
- **Alternativa descartada: incluir el código en `GET /ventas/compras`.** Obliga a recargar todo el historial en cada ventana y mezcla una respuesta cacheable con una que no lo es.

### 5. Plazo de acceso después del inicio

`QR_HORAS_TRAS_INICIO` (por defecto 6) deja entrar a quien llega tarde. `ventas` no conoce la hora de fin del evento, así que un plazo fijo es la aproximación más simple. Se decide en `ventas` porque es el dueño del estado del ticket.

### 6. Renovación en el frontend

- La pantalla programa la siguiente consulta con `segundos_restantes + 1`, medido desde la respuesta, sin comparar con el reloj del dispositivo. Así no importa que el reloj del teléfono esté corrido. Si la respuesta nueva trae el mismo `vence_at`, reintenta a los 2 segundos.
- La cuenta regresiva corre con un intervalo de 1 segundo a partir de ese mismo valor. Ambos temporizadores se limpian al desmontar.
- El QR se dibuja con `QRCodeSVG` de `qrcode.react` (SVG puro, sin canvas, funciona en jsdom), con `title` para el texto alternativo. Fondo claro sobre el talón para que el lector lo tome bien.
- El QR del talón es un botón. Abre un `<dialog>` nativo (`showModal`) con el mismo QR en grande: trae el foco atrapado, el cierre con Escape y el fondo inerte sin agregar librerías. El diálogo lee el código del mismo estado que el talón, así que se renueva sin cerrarse. En jsdom `showModal` no existe: el setup de tests lo reemplaza por uno mínimo.
- **El QR se muestra aunque falle la red.** Si una consulta falla, la pantalla conserva los últimos códigos, muestra «Actualizando…» en lugar de la cuenta, sin avisos, y reintenta sola con esperas de 2, 4, 8… hasta 30 segundos. También pide enseguida con los eventos `online` y `visibilitychange`, porque en el celular el temporizador se frena con la pantalla bloqueada. Un QR viejo es mejor que ninguno: la validación futura puede aceptar la ventana anterior como tolerancia. El aviso «No pudimos cargar el QR» queda solo para cuando no hay ningún QR que mostrar.
- **Una entrada anulada nunca muestra QR.** Las compras y los códigos llegan en consultas separadas y pueden reflejar instantes distintos; si `/compras` ya dice que la devolución se aprobó o el evento se canceló, esa entrada no dibuja el código aunque la última respuesta de códigos todavía lo traiga. Se mantiene la decisión 4 de no juntar ambas respuestas.

### 7. Sin insignias de estado del evento en la entrada

La entrada deja de mostrar «Evento finalizado» y «Evento cancelado». Con el plazo de acceso de 6 horas, un evento que ya empezó figura como finalizado en `ventas` y su entrada todavía tiene QR válido, así que la insignia contradecía al QR. Lo que el cliente necesita saber, si la entrada sirve, ya lo dicen la presencia del QR y la presentación anulada (gris) de las entradas de eventos cancelados o con la devolución aprobada. Se mantiene el chip del estado de la devolución, que sí depende de una acción del cliente.

Alternativa descartada: mostrar «En curso» durante el plazo de acceso. Agrega un estado más para explicar algo que el QR ya muestra, y se prefirió no mostrar nada.

## Risks / Trade-offs

- [El detalle de `eventos` trae todos los asientos de cada zona; con estadios grandes la respuesta pesa] → Se pide una vez por evento distinto y en paralelo. Si molesta, un change futuro agrega en `eventos` un resumen liviano o una consulta de varios ids.
- [Muchos clientes con la pantalla abierta renuevan en el mismo segundo, al borde de la ventana] → Escala bien para el TP: es una lectura indexada por `user_id`. Si hiciera falta, se agrega un desfase aleatorio de 0 a 3 segundos en el front.
- [El dueño puede reenviar su QR vigente] → Aceptado (ver Non-Goals). La rotación limita el uso a la ventana en curso, y la validación futura puede marcar la entrada como usada.
- [El secreto queda en `ventas_db` en texto hex] → Solo lo lee `ventas`, nunca sale en la API, y la base no se expone fuera de la red interna. Cifrarlo en reposo queda fuera de alcance.
- [Una entrada con devolución pendiente sigue mostrando QR] → Es correcto, porque el ticket sigue vendido. Si la devolución se aprueba, el código deja de entregarse en la ventana siguiente.

## Migration Plan

1. Migración `0006` (sobre `0005`): agrega `orden_items.secreto` como nullable, completa una fila por vez con `secrets.token_bytes(32).hex()` desde Python (no con `random()` de Postgres, que no es criptográfico) y pasa la columna a `NOT NULL`. El downgrade borra la columna.
2. Desplegar `ventas` con la migración, luego el frontend. El front tolera que `GET /ventas/compras/qr` responda 404 mientras convive con un `ventas` viejo: en ese caso muestra el aviso de QR no disponible.
3. Rollback: volver a la imagen anterior del front y de `ventas`, y ejecutar el downgrade. No hay pérdida de datos de negocio: el secreto solo existe para generar códigos.
