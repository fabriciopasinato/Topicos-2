# Spec Delta

## MODIFIED Requirements

### Requirement: Punto de entrada único
El gateway SHALL ser el único componente del backend accesible desde el host y SHALL reenviar cada request al microservicio correspondiente según el prefijo de ruta (`/api/auth`, `/api/eventos`, `/api/ventas`, `/api/descubrimiento`).

#### Scenario: Ruteo a un microservicio
- **WHEN** el frontend envía `GET /api/eventos`
- **THEN** el gateway reenvía la solicitud a `eventos` y devuelve su respuesta al cliente

#### Scenario: Ruteo a descubrimiento
- **WHEN** el frontend envía `GET /api/descubrimiento/buscar?q=cumbia`
- **THEN** el gateway reenvía la solicitud a `descubrimiento` y devuelve su respuesta al cliente

#### Scenario: Ruta inexistente
- **WHEN** llega una solicitud a un prefijo que no corresponde a ningún servicio
- **THEN** el gateway responde 404 sin llamar a ningún microservicio

#### Scenario: Ruta con caracteres no permitidos
- **WHEN** llega una solicitud cuya ruta, después del prefijo del servicio, tiene un segmento vacío o con caracteres fuera de letras ASCII, dígitos, `-` y `_` (por ejemplo `PUT /api/ventas/../internal/eventos/1`, `..;/` o `//internal`), o tiene codificación porcentual en cualquier parte de la ruta (`%2e%2e`, `%5c`), aunque traiga un token válido
- **THEN** el gateway responde 404 sin llamar a ningún microservicio y registra la solicitud en la bitácora

### Requirement: Validación local del token de acceso
El gateway SHALL validar la firma y la expiración del JWT de acceso con el secreto compartido, sin consultar a `auth` ni guardar sesiones, y SHALL rechazar los tokens emitidos antes de la marca de revocación del usuario publicada en Redis.

#### Scenario: Token válido
- **WHEN** llega una solicitud con un JWT de acceso válido en `Authorization: Bearer`
- **THEN** el gateway reenvía la solicitud agregando `X-User-Id` y `X-User-Role` tomados del token

#### Scenario: Token expirado o con firma inválida
- **WHEN** llega una solicitud a una ruta protegida con un JWT expirado o adulterado
- **THEN** el gateway responde 401 sin llamar al microservicio

#### Scenario: Ruta pública sin token
- **WHEN** llega una solicitud sin token a una ruta pública (login, registro, refresh, verificación de email, reenvío de verificación, olvidé y restablecer contraseña, consulta de cartelera, búsqueda de eventos y eventos relacionados)
- **THEN** el gateway la reenvía sin headers de identidad

#### Scenario: Auth caído
- **GIVEN** que el servicio `auth` está detenido
- **WHEN** llega una solicitud a `eventos` con un JWT válido
- **THEN** la solicitud se procesa normalmente

#### Scenario: Token emitido antes de la revocación
- **GIVEN** que el usuario 7 tiene una marca de revocación de las 10:30
- **WHEN** llega una solicitud con un token del usuario 7 emitido a las 10:00
- **THEN** el gateway responde 401 sin llamar al microservicio

#### Scenario: Token emitido después de la revocación
- **GIVEN** que el usuario 7 tiene una marca de revocación de las 10:30
- **WHEN** llega una solicitud con un token del usuario 7 emitido a las 10:45
- **THEN** la solicitud se procesa normalmente

#### Scenario: Redis no disponible al verificar la revocación
- **GIVEN** que Redis no responde
- **WHEN** llega una solicitud con un token válido
- **THEN** la solicitud se procesa (fail-open) y la falla queda registrada en el log

### Requirement: Rate limit por IP antes de llamar a los servicios
El gateway SHALL limitar las solicitudes por IP y por grupo de rutas usando contadores en Redis, antes de validar el token o llamar a un microservicio. Al superar el límite SHALL responder 429 con `Retry-After` igual a los segundos que faltan para que termine la ventana.

#### Scenario: Límite general superado
- **GIVEN** el límite general por defecto de 100 solicitudes por minuto
- **WHEN** una IP envía la solicitud número 101 a rutas de consulta dentro del mismo minuto
- **THEN** el gateway responde 429 con `Retry-After` y no llama al microservicio

#### Scenario: Límite estricto en login
- **WHEN** una IP supera el límite del grupo auth con solicitudes de login
- **THEN** el gateway responde 429 con `Retry-After` antes de llamar a `auth`

#### Scenario: Límite estricto en registro
- **WHEN** una IP supera el límite del grupo auth con solicitudes de registro
- **THEN** el gateway responde 429 con `Retry-After` antes de llamar a `auth`

#### Scenario: Límite estricto en compra
- **WHEN** una IP supera el límite del grupo compra con solicitudes de reserva, pago o cancelación
- **THEN** el gateway responde 429 con `Retry-After` antes de llamar a `ventas`

#### Scenario: Límite propio de la búsqueda
- **GIVEN** el límite por defecto de 30 búsquedas por minuto del grupo busqueda
- **WHEN** una IP envía la búsqueda número 31 dentro del mismo minuto
- **THEN** el gateway responde 429 con `Retry-After` antes de llamar a `descubrimiento`, y los relacionados siguen respondiéndose dentro del límite general

#### Scenario: Grupos independientes
- **WHEN** una IP agotó el límite del grupo auth
- **THEN** sus consultas de cartelera siguen respondiéndose mientras no superen el límite general

#### Scenario: Retry-After refleja el tiempo restante
- **WHEN** una IP supera el límite cuando faltan 20 segundos para terminar la ventana
- **THEN** el header `Retry-After` vale 20 o menos, nunca la duración completa de la ventana

#### Scenario: Límites configurables
- **WHEN** se cambian los límites en las variables de entorno y se reinicia el gateway
- **THEN** se aplican los nuevos valores sin cambiar el código
