# ventas/codigo-de-acceso Specification

## Purpose

Darle a cada entrada comprada un código de acceso que solo su dueño puede obtener, que cambia en cada ventana de tiempo y que deja de entregarse cuando la entrada ya no es válida, para que pueda presentarse como QR y verificarse más adelante en el acceso.

## Requirements

### Requirement: Secreto por ítem comprado
Al pagar una reserva, ventas SHALL generar un secreto aleatorio e impredecible por cada ítem de la orden. El secreto SHALL pertenecer a esa compra del ticket y no al ticket, y SHALL NOT aparecer en ninguna respuesta de la API.

#### Scenario: Pago que genera los secretos
- **GIVEN** una reserva vigente de A-1 y A-2
- **WHEN** su dueño la paga
- **THEN** cada uno de los dos ítems de la orden queda con su propio secreto, distinto del otro

#### Scenario: Pago repetido
- **GIVEN** una reserva ya pagada
- **WHEN** su dueño vuelve a pagarla
- **THEN** recibe la misma orden y los secretos de sus ítems no cambian

#### Scenario: Reventa de un ticket devuelto
- **GIVEN** que el cliente A compró A-1, su devolución fue aprobada y el cliente B compró A-1
- **WHEN** ambos piden sus códigos de acceso en la misma ventana
- **THEN** B recibe un código para su ítem, A no recibe ninguno para el suyo, y el código de B no coincide con el que A tenía

#### Scenario: Compras anteriores a este change
- **GIVEN** una orden pagada antes de que existiera el secreto
- **WHEN** se aplica la migración
- **THEN** cada ítem de esa orden queda con su propio secreto y su dueño puede obtener el código

### Requirement: Código de acceso de la ventana actual
`GET /ventas/compras/qr` SHALL devolver el contenido del QR de cada ítem vigente del cliente para la ventana de tiempo actual, junto con el instante en que vence y los segundos que faltan. La duración de la ventana SHALL ser configurable y valer 300 segundos por defecto.

#### Scenario: Códigos de un cliente con entradas vigentes
- **GIVEN** un cliente con dos ítems vigentes
- **WHEN** consulta sus códigos de acceso
- **THEN** recibe 200 con un contenido por ítem, identificado por su `orden_item_id`, y un único `vence_at` y `segundos_restantes` comunes a todos

#### Scenario: Consulta repetida dentro de la misma ventana
- **WHEN** el cliente consulta sus códigos dos veces dentro de la misma ventana
- **THEN** recibe el mismo contenido para cada ítem y el mismo `vence_at`

#### Scenario: Cambio de ventana
- **GIVEN** que el cliente recibió el código de un ítem con un `vence_at`
- **WHEN** vuelve a consultar después de ese instante
- **THEN** recibe un contenido distinto para ese ítem y un `vence_at` posterior

#### Scenario: Duración de ventana configurada
- **GIVEN** que la duración de la ventana está configurada en 60 segundos
- **WHEN** el cliente consulta sus códigos
- **THEN** `segundos_restantes` no supera 60 y el contenido cambia cada 60 segundos

#### Scenario: Respuesta no cacheable
- **WHEN** el cliente consulta sus códigos
- **THEN** la respuesta lleva `Cache-Control: no-store`

#### Scenario: Cliente sin entradas vigentes
- **GIVEN** un cliente sin compras, o con todas sus entradas no vigentes
- **WHEN** consulta sus códigos
- **THEN** recibe 200 con la lista de códigos vacía

### Requirement: Códigos solo para el dueño de la compra
Solo un usuario autenticado con rol `cliente` SHALL poder pedir códigos de acceso, y SHALL recibir únicamente los de sus propias órdenes.

#### Scenario: Ítems de otro cliente
- **GIVEN** que los clientes A y B tienen entradas vigentes
- **WHEN** A consulta sus códigos
- **THEN** la respuesta no incluye ningún ítem de las órdenes de B

#### Scenario: Consulta sin autenticación
- **WHEN** se consultan los códigos sin token
- **THEN** el gateway responde 401

#### Scenario: Rol no autorizado
- **WHEN** un usuario con rol `administrador` o `event_owner` consulta códigos de acceso
- **THEN** se responde 403

### Requirement: Solo las entradas vigentes tienen código
Un ítem SHALL ser vigente mientras su devolución no esté aprobada, su evento no esté cancelado y no hayan pasado más horas desde el inicio del evento que las configuradas (6 por defecto). Los ítems no vigentes SHALL NOT recibir código.

#### Scenario: Devolución aprobada
- **GIVEN** un ítem cuya devolución fue aprobada
- **WHEN** su dueño consulta sus códigos
- **THEN** ese ítem no figura en la respuesta

#### Scenario: Devolución pendiente o rechazada
- **GIVEN** un ítem con una devolución pendiente, o cuya última devolución fue rechazada
- **WHEN** su dueño consulta sus códigos
- **THEN** ese ítem figura con su código, porque el ticket sigue vendido a él

#### Scenario: Evento cancelado
- **GIVEN** un ítem de un evento cancelado en `ventas`
- **WHEN** su dueño consulta sus códigos
- **THEN** ese ítem no figura en la respuesta

#### Scenario: Evento ya iniciado dentro del plazo de acceso
- **GIVEN** un ítem de un evento que empezó hace 2 horas, con el plazo de acceso en 6 horas
- **WHEN** su dueño consulta sus códigos
- **THEN** ese ítem figura con su código

#### Scenario: Plazo de acceso vencido
- **GIVEN** un ítem de un evento que empezó hace 7 horas, con el plazo de acceso en 6 horas
- **WHEN** su dueño consulta sus códigos
- **THEN** ese ítem no figura en la respuesta

#### Scenario: Evento sin fecha de inicio registrada
- **GIVEN** un ítem de un evento cuyo inventario no tiene `fecha_inicio` y no está cancelado
- **WHEN** su dueño consulta sus códigos
- **THEN** ese ítem figura con su código

#### Scenario: Devolución aprobada mientras el cliente consulta
- **GIVEN** un ítem vigente con una devolución pendiente
- **WHEN** un administrador aprueba la devolución al mismo tiempo que el dueño consulta sus códigos
- **THEN** la consulta incluye el ítem o no lo incluye, sin error, y toda consulta que empieza después de la aprobación ya no lo incluye

#### Scenario: Cancelación del evento mientras el cliente consulta
- **GIVEN** un ítem vigente
- **WHEN** `eventos` informa la cancelación del evento al mismo tiempo que el dueño consulta sus códigos
- **THEN** toda consulta que empieza después de registrada la cancelación ya no incluye el ítem

### Requirement: Contenido del QR verificable
El contenido SHALL identificar el ítem y la ventana, y llevar una firma derivada del secreto del ítem y de esa ventana, de modo que con el secreto se pueda verificar y sin él no se pueda calcular el de otra ventana ni el de otro ítem. El contenido SHALL NOT incluir el secreto.

#### Scenario: Ítems distintos en la misma ventana
- **WHEN** un cliente con dos ítems vigentes consulta sus códigos
- **THEN** los dos contenidos tienen firmas distintas

#### Scenario: Verificación con el secreto
- **GIVEN** el contenido entregado para un ítem en una ventana
- **WHEN** se recalcula la firma con el secreto del ítem y la ventana que indica el contenido
- **THEN** coincide con la firma del contenido

#### Scenario: Contenido alterado
- **GIVEN** el contenido entregado para un ítem
- **WHEN** se cambia la ventana o el `orden_item_id` que indica y se recalcula la firma con el secreto correspondiente
- **THEN** la firma del contenido no coincide

### Requirement: Códigos independientes del servicio de eventos
Entregar los códigos de acceso SHALL resolverse solo con los datos de ventas, sin consultar al servicio de eventos.

#### Scenario: Eventos caído
- **GIVEN** que el servicio `eventos` está detenido
- **WHEN** un cliente con entradas vigentes consulta sus códigos
- **THEN** recibe 200 con sus códigos
