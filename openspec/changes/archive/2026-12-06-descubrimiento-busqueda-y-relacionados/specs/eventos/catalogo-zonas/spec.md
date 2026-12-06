# Spec Delta

## MODIFIED Requirements

### Requirement: Gestión de eventos por su owner
Un usuario `event owner` SHALL poder crear eventos indicando nombre, fecha de inicio, recinto, tipo y organizador, y opcionalmente descripción, participantes y hasta 5 géneros del catálogo. SHALL poder modificar solo los eventos de los que es dueño. Un `administrador` SHALL poder gestionar cualquier evento.

#### Scenario: Owner crea un evento
- **WHEN** un event owner crea un evento con nombre, fecha, recinto, tipo `recital`, organizador "DF Entertainment" y participantes "Los Piojos" y "Ciro"
- **THEN** el evento se crea en estado `borrador` con ese usuario como dueño y con esos datos

#### Scenario: Owner crea un evento con géneros
- **WHEN** un event owner crea un evento de categoría `recital` con los géneros `rock` y `pop`
- **THEN** el evento se crea con esos dos géneros y la cartelera y el detalle muestran la categoría y los géneros

#### Scenario: Evento sin tipo u organizador
- **WHEN** un event owner crea un evento sin tipo o sin organizador
- **THEN** se responde 422 y el evento no se crea

#### Scenario: Evento con fecha sin zona horaria
- **WHEN** un event owner crea un evento con una fecha de inicio sin zona horaria, por ejemplo `2027-05-01T20:00:00`
- **THEN** se responde 422 y el evento no se crea

#### Scenario: Owner edita un evento ajeno
- **WHEN** un event owner intenta modificar un evento cuyo dueño es otro usuario
- **THEN** se responde 403 y el evento no cambia

#### Scenario: Cliente intenta crear un evento
- **WHEN** un usuario con rol `cliente` intenta crear un evento
- **THEN** se responde 403

### Requirement: Edición de datos descriptivos
La edición de un evento SHALL permitir cambiar nombre, descripción, tipo, géneros, organizador y participantes mientras el evento esté en `borrador` o `publicado`. El recinto SHALL poder cambiarse solo en `borrador`. La fecha de inicio SHALL NOT cambiarse por edición, solo por reprogramación.

#### Scenario: Edición de un evento publicado
- **WHEN** el owner cambia la descripción y los participantes de un evento publicado
- **THEN** los cambios se guardan y ventas no recibe ningún aviso

#### Scenario: Cambio de géneros de un evento publicado
- **WHEN** el owner cambia los géneros de un evento publicado
- **THEN** los géneros nuevos se guardan y el evento queda marcado como modificado para el índice de búsqueda

#### Scenario: Fecha en la edición
- **WHEN** el owner envía una fecha en la edición de un evento
- **THEN** se responde 422 indicando que la fecha se cambia por reprogramación, y el evento no cambia

#### Scenario: Recinto de un evento publicado
- **WHEN** el owner intenta cambiar el recinto de un evento publicado
- **THEN** se responde 409 y el evento no cambia

#### Scenario: Edición de un evento finalizado
- **WHEN** el owner intenta editar un evento finalizado
- **THEN** se responde 409 y el evento no cambia

## ADDED Requirements

### Requirement: Géneros definidos en un catálogo
Los géneros de un evento SHALL ser códigos de un catálogo de géneros del servicio, cada uno con un código, un nombre visible y las categorías (tipos de evento) en las que se puede usar, consultable públicamente. Un evento SHALL tener entre 0 y 5 géneros distintos, todos admitidos por su categoría. La categoría `otro` SHALL admitir cualquier género.

#### Scenario: Consulta del catálogo de géneros
- **WHEN** un visitante consulta los géneros disponibles
- **THEN** recibe la lista con código, nombre y categorías de cada uno, incluidos al menos cumbia, rock y pop para recital y festival, drama, comedia y stand-up para teatro, y fútbol para deporte

#### Scenario: Géneros de una categoría
- **WHEN** un visitante consulta los géneros de la categoría `teatro`
- **THEN** recibe solo los géneros que esa categoría admite

#### Scenario: Género inexistente
- **WHEN** un owner crea o edita un evento con un género que no está en el catálogo
- **THEN** se responde 422 y el evento no cambia

#### Scenario: Género que no corresponde a la categoría
- **WHEN** un owner crea un evento de categoría `recital` con el género `futbol`
- **THEN** se responde 422 indicando que ese género no corresponde a la categoría, y el evento no se crea

#### Scenario: Cambio de categoría con géneros incompatibles
- **GIVEN** un evento `recital` con el género `rock`
- **WHEN** el owner lo edita a categoría `teatro` sin cambiar los géneros
- **THEN** se responde 422 y el evento no cambia

#### Scenario: Más de 5 géneros
- **WHEN** un owner envía 6 géneros para un evento
- **THEN** se responde 422 y el evento no cambia

### Requirement: Localidad de los recintos
Un recinto SHALL tener una localidad y una provincia, además de su nombre y dirección. La provincia SHALL ser una de las 24 jurisdicciones de Argentina. La cartelera y el detalle de un evento SHALL informar la localidad y la provincia de su recinto.

#### Scenario: Alta de un recinto
- **WHEN** un owner crea el recinto "Anfiteatro Laguna Azul" con localidad "La Plata" y provincia "Buenos Aires"
- **THEN** el recinto se crea con esos datos y los eventos que lo usan los informan

#### Scenario: Recinto sin localidad o con provincia inválida
- **WHEN** un owner crea un recinto sin localidad o con una provincia que no existe
- **THEN** se responde 422 y el recinto no se crea

#### Scenario: Recintos creados antes de este cambio
- **GIVEN** un recinto creado antes de que existiera la localidad
- **WHEN** se consulta un evento que lo usa
- **THEN** el evento se informa con localidad y provincia vacías, sin error

### Requirement: Cambios de eventos para el índice de búsqueda
El servicio SHALL registrar el instante de la última modificación de cada evento, incluidas las que hace el proceso periódico, y SHALL ofrecer a la red interna la lista de eventos modificados después de un instante dado, con los datos que necesita el índice de búsqueda. Esta consulta SHALL NOT ser accesible a través del gateway.

#### Scenario: Cambios desde un instante
- **GIVEN** que el evento 3 se publicó a las 10:00 y el evento 5 se editó a las 10:05
- **WHEN** el servicio de descubrimiento pide los cambios desde las 10:02
- **THEN** recibe el evento 5 con su estado, fecha, recinto con localidad, tipo, géneros, organizador, participantes y descripción, y no recibe el evento 3

#### Scenario: Cancelación confirmada por el proceso periódico
- **WHEN** el proceso periódico confirma la cancelación de un evento
- **THEN** el evento aparece en la consulta siguiente de cambios, con estado `cancelado`

#### Scenario: Consulta desde afuera
- **WHEN** alguien pide la lista de cambios a través del gateway
- **THEN** el gateway responde 404 sin llamar a `eventos`
