# Spec Delta

## ADDED Requirements

### Requirement: Estado de venta del evento
Cada evento con inventario SHALL tener un estado de venta, independiente de su ciclo de vida: `disponible`, `ultimas` cuando las entradas pagadas llegan al 90 % del total (umbral configurable) o `agotado` cuando están todas pagadas. Las reservas SHALL NOT contar. El estado SHALL recalcularse después de cada pago y de cada devolución aprobada, y registrar el instante en que cambió.

#### Scenario: Se paga la última entrada
- **GIVEN** un evento con 100 entradas y 99 pagadas
- **WHEN** se paga la última
- **THEN** su estado de venta pasa a `agotado` y queda registrado el instante del cambio

#### Scenario: Reservas sin pagar
- **GIVEN** un evento con 100 entradas, 50 pagadas y las otras 50 reservadas sin pagar
- **WHEN** se consulta su estado de venta
- **THEN** es `disponible`

#### Scenario: Devolución de un evento agotado
- **GIVEN** un evento `agotado`
- **WHEN** se aprueba la devolución de una de sus entradas
- **THEN** su estado de venta pasa a `ultimas`

#### Scenario: Venta que no cambia el estado
- **GIVEN** un evento `disponible` con 100 entradas y 10 pagadas
- **WHEN** se paga otra entrada
- **THEN** su estado de venta sigue `disponible` y el instante del último cambio no se modifica

#### Scenario: Pagos simultáneos de las últimas entradas
- **GIVEN** un evento con 100 entradas y 98 pagadas
- **WHEN** dos clientes pagan al mismo tiempo las dos entradas restantes
- **THEN** el estado de venta final es `agotado`

### Requirement: Feed de cambios del estado de venta
`ventas` SHALL ofrecer a la red interna la lista de eventos cuyo estado de venta cambió después de un instante dado, con el estado y el instante del cambio. La consulta SHALL NOT ser accesible a través del gateway, y su costo SHALL NOT depender de la cantidad de ventas del período.

#### Scenario: Cambios desde un instante
- **GIVEN** que el evento 3 se agotó a las 10:00 y el evento 5 pasó a `ultimas` a las 10:05
- **WHEN** el servicio de descubrimiento pide los cambios desde las 10:02
- **THEN** recibe solo el evento 5, con estado `ultimas`

#### Scenario: Muchas ventas sin cambios de estado
- **GIVEN** que en el último minuto se pagaron 5.000 entradas de un evento sin que cambiara su estado de venta
- **WHEN** se piden los cambios de ese minuto
- **THEN** la respuesta no incluye ese evento

#### Scenario: Consulta desde afuera
- **WHEN** alguien pide el feed de cambios a través del gateway
- **THEN** el gateway responde 404 sin llamar a `ventas`
