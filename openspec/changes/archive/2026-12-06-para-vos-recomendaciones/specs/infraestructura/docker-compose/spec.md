# Spec Delta

## MODIFIED Requirements

### Requirement: Inicialización de bases solo con volumen vacío
El contenedor PostgreSQL SHALL crear las bases `auth_db`, `eventos_db`, `ventas_db`, `gateway_db` y `descubrimiento_db` con sus usuarios solo cuando su volumen de datos está vacío. La inicialización SHALL crear únicamente bases, usuarios y permisos, nunca tablas. El mismo script SHALL poder correrse a mano sobre un volumen existente para crear las bases y usuarios que falten, sin modificar los que ya existen.

#### Scenario: Volumen nuevo
- **GIVEN** que el volumen de PostgreSQL no existe
- **WHEN** se levanta el contenedor `postgres`
- **THEN** existen las 5 bases y los 5 usuarios, y ninguna base tiene tablas creadas por la inicialización

#### Scenario: Volumen existente
- **GIVEN** que el volumen de PostgreSQL ya contiene datos
- **WHEN** se levanta el contenedor `postgres`
- **THEN** la inicialización no se vuelve a ejecutar y los datos existentes se conservan

#### Scenario: Base nueva en un volumen existente
- **GIVEN** un volumen con `auth_db`, `eventos_db`, `ventas_db` y `gateway_db` con datos, y sin `descubrimiento_db`
- **WHEN** se corre a mano el script de inicialización dentro del contenedor `postgres`
- **THEN** se crean `descubrimiento_db` y su usuario, y las otras cuatro bases y sus datos quedan iguales
