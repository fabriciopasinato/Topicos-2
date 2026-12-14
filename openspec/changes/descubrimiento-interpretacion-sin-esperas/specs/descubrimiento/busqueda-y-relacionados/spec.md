# Spec Delta

## MODIFIED Requirements

### Requirement: El modelo de lenguaje solo completa al diccionario
Con un modelo de lenguaje configurado, la búsqueda SHALL interpretarse primero por diccionario, sin cambiar lo que este reconoce. El diccionario SHALL reconocer además los nombres de los participantes de los eventos indexados: esas palabras SHALL quedar en el texto libre, sin volverse un filtro, y SHALL NOT contar como palabras sin reconocer. El modelo SHALL consultarse solo si quedan palabras sin reconocer y algún filtro vacío, y de su respuesta SHALL usarse solo lo anclado en las palabras de la búsqueda. La respuesta SHALL indicar `llm` solo si el modelo completó algún filtro.

#### Scenario: El diccionario alcanza
- **WHEN** un visitante busca "cumbia hoy en La Plata" con el modelo local configurado
- **THEN** no se consulta al modelo y la respuesta indica que se interpretó por diccionario

#### Scenario: El modelo completa una frase libre
- **WHEN** un visitante busca "algo para reírme en Rosario" y el modelo propone el género "stand-up"
- **THEN** la interpretación tiene la localidad "Rosario" (del diccionario), el género "stand-up" y la categoría "teatro", y la respuesta indica `llm`

#### Scenario: Fecha inventada por el modelo
- **WHEN** un visitante busca "algo para reírme en Rosario" y el modelo propone además "hoy"
- **THEN** la interpretación no tiene fecha, porque la búsqueda no dice cuándo

#### Scenario: El modelo no explica nada
- **GIVEN** que ningún evento indexado tiene a "Los Piojos" entre sus participantes
- **WHEN** un visitante busca "los piojos" y el modelo devuelve "los piojos" como texto libre y el género "rock"
- **THEN** la interpretación no tiene géneros y el texto libre es "piojos"

#### Scenario: Nombre de un participante
- **GIVEN** un recital publicado en La Plata con el participante "Los Piojos", y el modelo local configurado
- **WHEN** un visitante busca "los piojos en La Plata"
- **THEN** no se consulta al modelo, la interpretación tiene la localidad "La Plata", ningún género ni fecha, y el texto libre "piojos", la respuesta indica que se interpretó por diccionario y el recital está entre los resultados

#### Scenario: El participante no se usa como filtro
- **GIVEN** un recital de "Los Piojos" y un "Tributo a Los Piojos" de otra banda, los dos publicados
- **WHEN** un visitante busca "los piojos"
- **THEN** los dos eventos aparecen entre los resultados

#### Scenario: Participante con el nombre de un filtro
- **GIVEN** un evento publicado con el participante "Rock"
- **WHEN** un visitante busca "rock en La Plata"
- **THEN** la interpretación tiene el género "rock", como si ese participante no existiera

#### Scenario: Nombre incompleto
- **GIVEN** un evento publicado con el participante "Ciro y los Persas", y el modelo local configurado
- **WHEN** un visitante busca "ciro en La Plata"
- **THEN** se consulta al modelo, porque "ciro" solo no es el nombre de un participante

### Requirement: Cache de interpretaciones y resultados
El servicio SHALL guardar en Redis, con vencimiento, la interpretación de cada texto de búsqueda que consultó al modelo de lenguaje, los resultados de cada búsqueda y los relacionados de cada evento. Una interpretación que el diccionario resuelve sin el modelo SHALL calcularse en cada búsqueda, sin leerla ni guardarla en Redis. Un cambio en el índice SHALL invalidar los resultados y los relacionados guardados, y la interpretación guardada SHALL depender de la fecha actual. Si Redis no responde, la consulta SHALL resolverse sin cache.

#### Scenario: Búsqueda repetida
- **WHEN** dos visitantes buscan "algo para reírme en La Plata" el mismo día
- **THEN** la segunda búsqueda no llama al modelo de lenguaje

#### Scenario: Búsqueda que resuelve el diccionario
- **GIVEN** el modelo local configurado
- **WHEN** un visitante busca "cumbia en La Plata"
- **THEN** no se guarda ninguna interpretación en Redis y la búsqueda responde con la interpretación por diccionario

#### Scenario: Modelo que no responde
- **GIVEN** que el modelo local no responde
- **WHEN** un visitante busca "algo para reírme"
- **THEN** la interpretación por diccionario se guarda como mucho 5 minutos, para volver a consultar al modelo cuando responda

#### Scenario: Índice actualizado
- **GIVEN** que los relacionados de un evento están en cache
- **WHEN** la sincronización incorpora un evento nuevo parecido
- **THEN** el pedido siguiente de relacionados lo incluye

#### Scenario: "Hoy" al día siguiente
- **GIVEN** que la búsqueda "algo para reírme hoy" se interpretó y guardó el 6/12
- **WHEN** alguien la repite el 7/12
- **THEN** se interpreta de nuevo con las fechas del 7/12

#### Scenario: Redis no disponible
- **WHEN** Redis no responde y llega una búsqueda
- **THEN** la búsqueda se responde igual, sin cache, y la falla queda en el log

## ADDED Requirements

### Requirement: Medición de la cache de interpretaciones
El servicio SHALL contar en Redis, sin vencimiento, cuántas búsquedas que necesitaban al modelo encontraron su interpretación en la cache (aciertos) y cuántas no (fallos). Las búsquedas que resuelve el diccionario solo SHALL NOT contarse. Si Redis no responde, la búsqueda SHALL responderse igual, sin contar.

#### Scenario: Acierto y fallo
- **GIVEN** los contadores en cero
- **WHEN** un visitante busca "algo para reírme en La Plata" dos veces
- **THEN** los contadores quedan en 1 acierto y 1 fallo

#### Scenario: El diccionario alcanza
- **WHEN** un visitante busca "cumbia en La Plata"
- **THEN** los contadores no cambian

#### Scenario: Búsquedas simultáneas
- **GIVEN** los contadores en cero
- **WHEN** llegan al mismo tiempo 20 búsquedas distintas que necesitan al modelo
- **THEN** el contador de fallos queda en 20, sin perder ninguna

#### Scenario: Redis no disponible
- **WHEN** Redis no responde y llega una búsqueda que necesita al modelo
- **THEN** la búsqueda se responde igual y la falla queda en el log
