# Spec Delta

## MODIFIED Requirements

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

### Requirement: Orden de arranque por estado de salud
Los contenedores SHALL arrancar en este orden, esperando que la capa anterior esté healthy: `postgres` y `redis`, luego `auth`, `eventos` y `ventas`, luego `gateway` y `eventos-cron`, luego `frontend`. `eventos-cron` SHALL esperar solo a `eventos`, que es quien aplica las migraciones de su base. Los microservicios SHALL NOT esperar unos a otros. `descubrimiento` SHALL esperar a `weaviate` y a `redis`, y al modelo de lenguaje local solo si su perfil está activo. El gateway SHALL NOT esperar a `descubrimiento`.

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

#### Scenario: Descubrimiento lento no frena el sistema
- **WHEN** `weaviate` o el modelo local tardan en arrancar
- **THEN** el gateway y el resto de los servicios arrancan igual, y `/api/descubrimiento` responde 503 hasta que `descubrimiento` esté listo

## ADDED Requirements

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
