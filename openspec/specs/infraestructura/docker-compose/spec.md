# infraestructura/docker-compose Specification

## Purpose

Proveer el entorno de ejecución completo de la plataforma con un solo comando: contenedores, red interna, bases aisladas por servicio, orden de arranque y persistencia de datos entre ejecuciones.

## Requirements

### Requirement: Arranque con un solo comando
El sistema SHALL levantarse completo con `docker compose up -d`, creando la red, los volúmenes, las imágenes y los contenedores que falten y reutilizando los que ya existen.

#### Scenario: Primer arranque en una máquina limpia
- **GIVEN** que no existen contenedores, volúmenes ni red del proyecto y existe un `.env` copiado de `.env.example`
- **WHEN** se ejecuta `docker compose up -d`
- **THEN** se crean la red, los volúmenes y todos los contenedores, y todos llegan al estado healthy

#### Scenario: Arranque con contenedores existentes
- **GIVEN** que el entorno ya fue levantado y luego detenido con `docker compose stop`
- **WHEN** se ejecuta `docker compose up -d`
- **THEN** los contenedores existentes se inician sin recrearse y los datos guardados siguen disponibles

### Requirement: Exposición de puertos restringida
Solo los contenedores `frontend` y `gateway` SHALL publicar puertos al host. PostgreSQL, Redis, los microservicios y los contenedores de búsqueda (`weaviate`, `embeddings` y `llm`) SHALL ser accesibles únicamente desde la red interna de Compose.

#### Scenario: Acceso directo a la base desde el host
- **WHEN** desde el host se intenta conectar a PostgreSQL (5432) o a un microservicio (8001-8004)
- **THEN** la conexión falla porque esos puertos no están publicados

#### Scenario: Acceso directo a los contenedores de búsqueda
- **WHEN** desde el host se intenta conectar a Weaviate, al servicio de embeddings o al modelo de lenguaje local
- **THEN** la conexión falla porque esos puertos no están publicados

#### Scenario: Comunicación interna por nombre de servicio
- **WHEN** el gateway se conecta a `auth:8001` o un servicio se conecta a `postgres:5432`
- **THEN** la conexión se resuelve por la red interna de Compose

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

### Requirement: Aislamiento de credenciales de base por servicio
Cada usuario de base de datos SHALL poder conectarse únicamente a la base de su servicio.

#### Scenario: Usuario accede a su base
- **WHEN** el usuario `auth` se conecta a `auth_db`
- **THEN** la conexión es aceptada

#### Scenario: Usuario intenta acceder a una base ajena
- **WHEN** el usuario `ventas` intenta conectarse a `auth_db`, `eventos_db` o `gateway_db`
- **THEN** PostgreSQL rechaza la conexión por falta de permiso

### Requirement: Esquema aplicado por migraciones al arrancar
Cada servicio con base SHALL aplicar sus migraciones pendientes al arrancar, antes de aceptar requests. El esquema SHALL modificarse solo mediante migraciones.

#### Scenario: Arranque con migraciones pendientes
- **GIVEN** que existe una migración nueva no aplicada en `ventas_db`
- **WHEN** se inicia el contenedor `ventas`
- **THEN** la migración se aplica y luego el servicio empieza a responder

#### Scenario: Arranque sin migraciones pendientes
- **WHEN** se inicia un servicio cuya base ya está al día
- **THEN** el servicio arranca sin modificar el esquema

### Requirement: Orden de arranque por estado de salud
Los contenedores SHALL arrancar en este orden, esperando que la capa anterior esté healthy: `postgres` y `redis`, luego `auth`, `eventos` y `ventas`, luego `gateway` y `eventos-cron`, luego `frontend`. `eventos-cron` SHALL esperar solo a `eventos`, que es quien aplica las migraciones de su base. Los microservicios SHALL NOT esperar unos a otros.

#### Scenario: Servicios esperan a la base
- **WHEN** se ejecuta `docker compose up -d` y PostgreSQL todavía no acepta conexiones
- **THEN** `auth`, `eventos` y `ventas` no inician hasta que `postgres` está healthy

#### Scenario: Gateway espera a los servicios
- **WHEN** algún microservicio todavía no está healthy
- **THEN** el gateway no inicia hasta que `auth`, `eventos`, `ventas` y Redis están healthy

#### Scenario: Microservicios independientes entre sí
- **WHEN** `eventos` tarda en arrancar
- **THEN** `ventas` arranca igual, sin esperarlo

#### Scenario: El proceso periódico espera las migraciones de eventos
- **WHEN** `eventos` todavía no terminó de aplicar sus migraciones
- **THEN** `eventos-cron` no inicia hasta que `eventos` está healthy

#### Scenario: El proceso periódico no espera a ventas
- **GIVEN** que `ventas` está detenido
- **WHEN** se ejecuta `docker compose up -d`
- **THEN** `eventos-cron` arranca igual y sus reenvíos quedan pendientes hasta que `ventas` responda

### Requirement: Arranque del servicio de descubrimiento
`descubrimiento` SHALL esperar a que `postgres`, `redis`, `weaviate` y `embeddings` estén healthy, y al modelo de lenguaje local solo si su perfil está activo. El gateway SHALL NOT esperar a `descubrimiento`.

#### Scenario: Descubrimiento espera su base
- **WHEN** se ejecuta `docker compose up -d` y PostgreSQL todavía no acepta conexiones
- **THEN** `descubrimiento` no inicia hasta que `postgres` está healthy, porque aplica sus migraciones al arrancar

#### Scenario: Descubrimiento lento no frena el sistema
- **WHEN** `weaviate` o el modelo local tardan en arrancar
- **THEN** el gateway y el resto de los servicios arrancan igual, y `/api/descubrimiento` responde 503 hasta que `descubrimiento` esté listo

### Requirement: Healthchecks que reflejan dependencias
Cada servicio SHALL exponer `GET /health`, que responde 200 solo si sus dependencias están disponibles. El de los microservicios SHALL verificar su base; el del gateway SHALL verificar `gateway_db` y Redis.

#### Scenario: Servicio sano
- **WHEN** se consulta `/health` de `eventos` con su base disponible
- **THEN** responde 200

#### Scenario: Base caída
- **WHEN** se consulta `/health` de `eventos` con PostgreSQL detenido
- **THEN** responde un código de error y Docker marca el contenedor como unhealthy

### Requirement: Recuperación automática
Todos los contenedores SHALL reiniciarse solos ante una caída, y los servicios SHALL recuperar la conexión a la base sin reinicio manual.

#### Scenario: Caída de un microservicio
- **WHEN** el proceso de `ventas` termina inesperadamente
- **THEN** Docker lo reinicia automáticamente

#### Scenario: Reinicio de PostgreSQL con servicios en marcha
- **WHEN** PostgreSQL se reinicia mientras los servicios siguen corriendo
- **THEN** los servicios vuelven a atender requests que usan la base sin ser reiniciados

### Requirement: Configuración por variables de entorno
Toda la configuración (credenciales, secretos, límites, expiraciones) SHALL leerse de variables de entorno. El repositorio SHALL incluir `.env.example` con valores de desarrollo y SHALL NOT incluir `.env`.

#### Scenario: Clon nuevo del repositorio
- **WHEN** alguien clona el repositorio, copia `.env.example` a `.env` y ejecuta `docker compose up -d`
- **THEN** el sistema levanta sin modificar ningún archivo versionado

#### Scenario: Credenciales fuera del código
- **WHEN** se busca en el repositorio una contraseña o secreto real
- **THEN** solo aparecen valores de ejemplo en `.env.example`

### Requirement: Servidor de email de desarrollo
El entorno SHALL incluir un servidor de email de desarrollo que reciba por SMTP, desde la red interna, todos los emails que envía el sistema y SHALL NOT entregarlos a destinatarios reales. Como el resto de los servicios internos, SHALL NOT publicar puertos al host: su bandeja SHALL consultarse solo desde la red interna de Compose.

#### Scenario: Email enviado por auth
- **WHEN** auth envía un email de verificación a `ana@example.com`
- **THEN** el email queda en la bandeja del servidor de desarrollo y no sale de la máquina

#### Scenario: Sin puertos publicados
- **WHEN** desde el host o desde otra máquina de la red se intenta conectar al SMTP (1025) o a la bandeja web (8025) del servidor de email
- **THEN** la conexión falla porque esos puertos no están publicados

#### Scenario: Lectura de la bandeja desde la red interna
- **WHEN** se consulta la API de la bandeja desde otro contenedor de la red de Compose
- **THEN** se obtienen los emails recibidos con sus links

#### Scenario: Arranque con el resto del entorno
- **WHEN** se ejecuta `docker compose up -d`
- **THEN** el servidor de email arranca junto con los demás contenedores, con healthcheck y reinicio automático

#### Scenario: Cambio a un proveedor real
- **WHEN** se configuran las variables SMTP con los datos de un proveedor externo
- **THEN** auth envía los emails a ese proveedor sin cambios de código

### Requirement: Contenedor del proceso periódico de eventos
El contenedor `eventos-cron` SHALL usar la misma imagen que `eventos`, SHALL conectarse solo a `eventos_db` con las credenciales de eventos, SHALL NOT publicar puertos al host y SHALL reiniciarse solo ante una caída.

#### Scenario: Sin puertos publicados
- **WHEN** se inspeccionan los puertos publicados por `eventos-cron`
- **THEN** no publica ninguno

#### Scenario: Caída del proceso
- **WHEN** el proceso de `eventos-cron` termina inesperadamente
- **THEN** Docker lo reinicia sin intervención manual

#### Scenario: Proceso colgado
- **GIVEN** que `eventos-cron` dejó de completar ciclos de reintento
- **WHEN** Docker ejecuta su healthcheck
- **THEN** el contenedor figura como unhealthy

### Requirement: Modelo de lenguaje local opcional
El contenedor del modelo de lenguaje local SHALL arrancar solo cuando su perfil de Compose está activo, elegido desde el `.env`. El modelo SHALL descargarse la primera vez que se lo usa, guardarse en un volumen y SHALL poder cambiarse por otro editando el `.env`. Los archivos del modelo SHALL NOT versionarse en el repositorio.

#### Scenario: Perfil local activo
- **GIVEN** un `.env` con el perfil del modelo local activo
- **WHEN** se ejecuta `docker compose up -d` por primera vez
- **THEN** se descarga el modelo configurado, el contenedor queda healthy y la búsqueda lo usa

#### Scenario: Proveedor en la nube
- **GIVEN** un `.env` sin el perfil del modelo local y con un proveedor en la nube
- **WHEN** se ejecuta `docker compose up -d`
- **THEN** el contenedor del modelo local no se crea ni descarga nada

#### Scenario: Cambio por otro modelo local
- **GIVEN** que ya se descargó un modelo
- **WHEN** se cambia en el `.env` el repositorio y el archivo del modelo y se reinicia el contenedor
- **THEN** se descarga y sirve el modelo nuevo, y el anterior sigue en el volumen

### Requirement: Contenedores del índice de búsqueda
El entorno SHALL incluir una base vectorial (`weaviate`) con sus datos en un volumen y un servicio de embeddings (`embeddings`) con un modelo multilingüe fijo, ambos con healthcheck y reinicio automático.

#### Scenario: Reinicio con datos indexados
- **GIVEN** que hay eventos indexados
- **WHEN** se reinicia el contenedor `weaviate`
- **THEN** los eventos siguen indexados sin reindexar

#### Scenario: Embeddings sin conexión
- **GIVEN** que las imágenes ya están descargadas
- **WHEN** se levanta el entorno sin acceso a internet y con el perfil del modelo local inactivo
- **THEN** la búsqueda y los relacionados funcionan con la interpretación por diccionario
