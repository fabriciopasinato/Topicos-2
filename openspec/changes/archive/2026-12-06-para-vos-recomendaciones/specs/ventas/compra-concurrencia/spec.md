# Spec Delta

## ADDED Requirements

### Requirement: Feed de compras y devoluciones por cliente
`ventas` SHALL ofrecer a la red interna, desde un instante dado y paginadas en orden, las compras pagadas (cliente, evento y cantidad de entradas) y las devoluciones aprobadas (cliente, evento y una entrada menos), cada una con un identificador estable y su instante. La consulta SHALL NOT ser accesible a través del gateway.

#### Scenario: Compras y devoluciones desde un instante
- **GIVEN** que a las 10:00 un cliente pagó 3 entradas del evento 7 y a las 10:20 le aprobaron la devolución de una
- **WHEN** el servicio de descubrimiento pide los movimientos desde las 09:00
- **THEN** recibe la compra de 3 entradas del evento 7 y la devolución de 1, cada una con su identificador y su instante

#### Scenario: Reservas sin pagar y devoluciones pendientes
- **GIVEN** una reserva que no se pagó y una devolución pendiente
- **WHEN** se piden los movimientos de ese período
- **THEN** la respuesta no incluye ninguna de las dos

#### Scenario: Movimientos con el mismo instante
- **GIVEN** 5 compras pagadas con el mismo instante y un límite de 2 por página
- **WHEN** se piden las páginas siguientes desde la última recibida
- **THEN** se reciben las 5 compras, cada una una sola vez

#### Scenario: Consulta desde afuera
- **WHEN** alguien pide el feed de compras a través del gateway
- **THEN** el gateway responde 404 sin llamar a `ventas`
