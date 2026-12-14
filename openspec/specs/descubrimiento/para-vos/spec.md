# descubrimiento/para-vos Specification

## Purpose
Recomendar a cada cliente eventos publicados que todavía puede comprar, a partir de lo que compró, vio y buscó, y dejar que el propio cliente vea y borre el historial que se usa para eso.

## Requirements

### Requirement: Recomendaciones «Para vos»
Un cliente con sesión SHALL poder pedir sus recomendaciones: hasta 6 eventos publicados, que todavía no empezaron y no están agotados, ordenados por cercanía a sus compras, vistas y búsquedas. Las recomendaciones SHALL NOT incluir eventos para los que el cliente tiene entradas vigentes.

#### Scenario: Cliente que compró rock
- **GIVEN** un cliente que compró entradas para un recital de rock y hay publicados otro recital de rock, una obra de teatro y un partido de fútbol
- **WHEN** pide sus recomendaciones
- **THEN** el otro recital de rock aparece antes que la obra y el partido, y el recital que compró no aparece

#### Scenario: Eventos que no se pueden comprar
- **GIVEN** que el evento más parecido a las compras del cliente está agotado y el segundo ya empezó
- **WHEN** pide sus recomendaciones
- **THEN** ninguno de los dos aparece

#### Scenario: Sin sesión
- **WHEN** alguien pide recomendaciones sin token
- **THEN** el gateway responde 401

### Requirement: Peso de cada señal
Las compras SHALL pesar más que las vistas, y las señales recientes SHALL pesar más que las viejas. Un evento cuyas entradas el cliente devolvió todas SHALL dejar de contar como compra.

#### Scenario: Compra frente a vista
- **GIVEN** un cliente que compró entradas para un recital de cumbia y vio una vez una obra de teatro, en la misma semana
- **WHEN** pide sus recomendaciones
- **THEN** los eventos de cumbia aparecen antes que los de teatro

#### Scenario: Devolución aprobada
- **GIVEN** un cliente que compró 2 entradas para un partido de fútbol y le aprobaron la devolución de las 2
- **WHEN** pide sus recomendaciones
- **THEN** ese partido ya no cuenta como compra para sus recomendaciones

### Requirement: Motivo de cada recomendación
Cada recomendación SHALL incluir un motivo que nombre la señal que más se le parece: un evento comprado, un evento visto o los géneros buscados.

#### Scenario: Motivo por compra
- **GIVEN** un cliente que compró entradas para "Noche de Cumbia Platense"
- **WHEN** se le recomienda otro evento de cumbia por esa compra
- **THEN** el motivo dice "Porque compraste entradas para Noche de Cumbia Platense"

#### Scenario: Motivo por búsquedas
- **GIVEN** un cliente sin compras ni vistas que buscó varias veces "jazz"
- **WHEN** se le recomienda un recital de jazz
- **THEN** el motivo dice "Por tus búsquedas de Jazz"

### Requirement: Cliente sin historial
Si el cliente no tiene señales que se puedan usar, la respuesta SHALL indicar que no hay recomendaciones personalizadas y la cartelera SHALL NOT mostrar la sección «Para vos».

#### Scenario: Cliente nuevo
- **GIVEN** un cliente recién registrado, sin compras, vistas ni búsquedas
- **WHEN** abre la cartelera
- **THEN** la cartelera se muestra sin la sección «Para vos»

### Requirement: Registro de vistas
Cuando un cliente con sesión abre el detalle de un evento publicado, el sistema SHALL registrar que lo vio, con una sola fila por cliente y evento que guarda la última vez y cuántas veces. Las vistas de event owners y administradores SHALL NOT registrarse, y una falla al registrar SHALL NOT afectar el detalle.

#### Scenario: Vistas repetidas
- **WHEN** un cliente abre tres veces el detalle del mismo evento
- **THEN** queda una sola vista de ese evento, con 3 veces y la fecha de la última

#### Scenario: Dos vistas al mismo tiempo
- **WHEN** llegan a la vez dos avisos de vista del mismo cliente y el mismo evento
- **THEN** queda una sola vista con 2 veces, y ninguno de los dos avisos falla

#### Scenario: Event owner mirando su evento
- **WHEN** un event owner abre el detalle de su propio evento
- **THEN** no se registra ninguna vista

#### Scenario: Base de señales caída
- **GIVEN** que la base de `descubrimiento` no responde
- **WHEN** un cliente abre el detalle de un evento
- **THEN** el detalle se muestra igual

### Requirement: Registro de búsquedas
Cuando un cliente con sesión busca en lenguaje natural, el sistema SHALL guardar solo los filtros interpretados (categorías, géneros y localidad), nunca el texto escrito. Las búsquedas sin filtros interpretados SHALL NOT guardarse, y una falla al guardar SHALL NOT afectar la búsqueda.

#### Scenario: Búsqueda con filtros
- **WHEN** un cliente con sesión busca "rock en La Plata"
- **THEN** se guarda una búsqueda con el género "rock" y la localidad "La Plata", sin el texto "rock en La Plata"

#### Scenario: Búsqueda sin sesión
- **WHEN** un visitante sin sesión busca "rock en La Plata"
- **THEN** no se guarda ninguna búsqueda y los resultados son los mismos

### Requirement: Registro de compras desde ventas
El sistema SHALL incorporar las compras pagadas y las devoluciones aprobadas de cada cliente leyendo periódicamente el feed interno de `ventas`, sin duplicarlas aunque lea dos veces el mismo período. Si `ventas` no responde, SHALL seguir recomendando con las señales ya guardadas.

#### Scenario: Compra nueva
- **WHEN** un cliente paga entradas para un evento
- **THEN** en menos de 30 segundos sus recomendaciones toman en cuenta esa compra

#### Scenario: Relectura del mismo período
- **WHEN** la sincronización vuelve a leer compras que ya había incorporado
- **THEN** la cantidad de entradas de cada cliente y evento no cambia

#### Scenario: Ventas caído
- **GIVEN** que `ventas` no responde
- **WHEN** un cliente con compras anteriores pide sus recomendaciones
- **THEN** las recibe, calculadas con lo que ya estaba guardado

### Requirement: Historial visible y borrable
Un cliente con sesión SHALL poder ver un resumen de su historial (cuántos eventos vio y cuántas búsquedas hizo, con los últimos) y borrarlo. Borrar SHALL eliminar sus vistas y búsquedas y hacer que sus compras anteriores dejen de usarse para recomendar; las señales posteriores al borrado SHALL volver a contar.

#### Scenario: Ver el historial
- **GIVEN** un cliente que vio 4 eventos e hizo 2 búsquedas
- **WHEN** abre «Mi perfil»
- **THEN** ve "4 eventos vistos" y "2 búsquedas", con los últimos eventos vistos

#### Scenario: Borrar el historial
- **GIVEN** un cliente con compras, vistas y búsquedas
- **WHEN** borra su historial
- **THEN** su historial queda vacío y la sección «Para vos» deja de mostrarse hasta que tenga señales nuevas

#### Scenario: Señal nueva después de borrar
- **GIVEN** un cliente que borró su historial
- **WHEN** vuelve a ver un evento
- **THEN** sus recomendaciones se calculan solo con esa vista

#### Scenario: Historial de otro cliente
- **WHEN** un cliente pide o borra el historial
- **THEN** solo ve o borra el suyo, identificado por su sesión, sin poder indicar otro cliente

### Requirement: Recomendaciones actualizadas
Las recomendaciones SHALL reflejar una señal nueva del cliente en su próxima consulta, y SHALL dejar de incluir un evento que se agotó, se canceló o empezó en menos de 30 segundos desde el cambio.

#### Scenario: Vista nueva
- **GIVEN** un cliente que ya pidió sus recomendaciones
- **WHEN** ve un evento de un género que no aparecía en ellas y las vuelve a pedir
- **THEN** las nuevas recomendaciones toman en cuenta esa vista

#### Scenario: Recomendado que se agota
- **GIVEN** un evento que está en las recomendaciones de un cliente
- **WHEN** se venden sus últimas entradas
- **THEN** en menos de 30 segundos deja de aparecer en las recomendaciones del cliente
