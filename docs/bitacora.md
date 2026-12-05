# Bitácora de documentación

Registro cronológico del proyecto Tik-quet: qué se hizo, qué se decidió y por qué, qué problemas aparecieron, cuándo y con qué evidencia. La autoría y las aprobaciones están en cada PR. Va de lo más viejo a lo más nuevo, agrupado por etapa. Cada entrada es un hito (un PR mergeado, un change de OpenSpec o un conjunto de commits relacionados), no un commit.

No es la bitácora HTTP del gateway (`gateway/app/bitacora.py`), que registra cada solicitud en `gateway_db`. Esta es documentación del proceso.

**Regla:** cada PR que cierra un hito suma su entrada en este archivo. Las fechas son las del merge según `git log`. Los detalles de diseño quedan en el `design.md` de cada change; acá solo se resumen y se enlazan. La arquitectura vigente está en [`arquitectura.md`](arquitectura.md).

Plantilla para una entrada nueva:

```markdown
### AAAA-MM-DD — Título corto (PR #N)
- **Hecho:** qué se entregó, en 1 o 2 líneas.
- **Decisiones:** cada decisión clave con su porqué y el link a la sección del design.md.
- **Problemas:** solo si hay evidencia (commits fix, review del PR, change de corrección).
- **Evidencia:** PR, change archivado, commits.
```

---

## Puesta en marcha

### 2026-11-07 — Repositorio, OpenSpec y flujo de ramas (PR #4, #5, #10 a #13)
- **Hecho:** se configuró OpenSpec con el contexto del proyecto (`openspec/config.yaml`: stack, etapas, reglas de testing y de ramas) y un workflow de CI que solo deja abrir PR a `main` desde `dev`. Se probó el flujo con PRs de prueba y se sumó `.agents/skills.json`.
- **Decisiones:** ramas permanentes `main` (entregable) y `dev` (integración), todo trabajo entra por PR a `dev`, y un change de OpenSpec por etapa ([config.yaml](../openspec/config.yaml)).
- **Evidencia:** commits `76bd0cb`, `5e960cf`, `01a2696`; PR #4, #5, #10, #11, #12, #13.

## Etapa I — Arquitectura base y core

### 2026-11-07 — Arquitectura base y core (PR #14, archivado en PR #16)
- **Hecho:** docker-compose con red interna, un PostgreSQL con una base por servicio, gateway (JWT, rate limit, bitácora), auth, eventos, ventas, frontend React y CI de tests. El change se archivó el 2026-11-09 y creó las 5 specs principales.
- **Decisiones:**
  - Solo frontend y gateway publican puertos; el aislamiento lo da no publicar puertos, no una segunda red ([design §1](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#1-topología-una-red-interna-y-puertos-publicados-solo-en-el-borde)).
  - Eventos define el inventario y ventas es la única fuente de verdad de lo vendido, para no partir la regla de no sobreventa entre dos bases ([design §10](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#10-propiedad-del-inventario-eventos-define-ventas-vende)).
  - Rate limit de ventana fija en Redis, compartido entre réplicas, con fail-open si Redis cae ([design §7](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#7-rate-limit-con-ventana-fija-en-redis)).
  - Bitácora HTTP escrita en `gateway_db` antes de responder, no en archivos, para que el gateway siga siendo stateless ([design §8](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#8-bitácora-síncrona-en-gateway_db)).
  - JWT de acceso validado localmente y refresh token opaco con rotación atómica ([design §9](../openspec/changes/archive/2026-11-09-etapa-1-core/design.md#9-tokens-acceso-jwt-corto-y-refresh-token-rotativo)).
- **Evidencia:** PR #14 (`1d8de59`, `435a0ae`), PR #15 (`dev` → `main`), PR #16 (`409cc73`), [change archivado](../openspec/changes/archive/2026-11-09-etapa-1-core/proposal.md).

### 2026-11-22 — Catálogo ampliado y ciclo de vida de eventos (PR #18)
- **Hecho:** tipo, organizador, participantes y descripción del evento; cancelar, reprogramar y borrar; `finalizado` calculado; cartelera con filtros; contenedor `eventos-cron`; pantallas del event owner. Ventas recibe la fecha de inicio y cierra la venta de eventos cancelados o iniciados.
- **Decisiones:**
  - Reprogramar y cancelar un evento publicado pasan por un outbox con versión por evento: los reintentos son idempotentes y toleran el desorden ([design §5](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#5-outbox-de-operaciones-hacia-ventas)).
  - El reintento corre en un proceso propio (`eventos-cron`) y no dentro de la API, para que no se duplique por réplica; corta el ciclo si ventas no responde ([design §6](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#6-proceso-eventos-cron)).
  - `finalizado` se calcula con el reloj de PostgreSQL en lugar de guardarse, para que no quede desfasado ([design §4](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#4-estado-guardado-y-estado-calculado)).
  - Tipos de evento en una tabla, para agregar tipos por migración sin tocar código ([design §3](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/design.md#3-tipos-de-evento-en-una-tabla-con-el-código-como-clave)).
- **Evidencia:** PR #18 (`09fbc3d` a `d7f0705`), [change archivado](../openspec/changes/archive/2026-11-21-eventos-catalogo-ampliado/proposal.md).

### 2026-11-23 — Devoluciones de tickets en ventas (PR #19, archivado en PR #22)
Alcance de la Etapa III según `openspec/config.yaml`, hecho durante la Etapa I.
- **Hecho:** el cliente pide la devolución de un ticket pagado y el administrador la aprueba o rechaza; al aprobar, el asiento o el cupo de zona vuelve a estar disponible. Pantallas "Mis compras" y `/admin/devoluciones`.
- **Decisiones:**
  - La devolución apunta a `orden_item_id` y las reservas pagadas se leen desde `orden_items`, así un ticket devuelto se puede revender sin borrar la compra original ([design §1](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#1-vincular-devoluciones-a-orden_item_id-y-preservar-reservas-pagadas-desde-orden_items)).
  - Índice único parcial en PostgreSQL contra solicitudes duplicadas bajo concurrencia ([design §2](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#2-unicidad-parcial-en-postgresql-para-evitar-solicitudes-duplicadas-bajo-concurrencia)).
  - Aprobar y rechazar con UPDATE condicional atómico, seguro con dos administradores a la vez ([design §5](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#5-actualización-condicional-atómica-en-aprobación-y-rechazo)).
  - Un evento cancelado habilita la devolución aunque ya haya pasado su fecha; uno finalizado no ([design §4](../openspec/changes/archive/2026-11-23-ventas-devoluciones/design.md#4-reglas-frente-al-ciclo-de-vida-del-evento-inventario_eventos)).
- **Problemas:** la review del PR #19 encontró 7 hallazgos; los 2 importantes eran que un ticket devuelto desaparecía de la reserva original y que el listado del admin podía mostrar el resultado de un filtro anterior. Se corrigieron en `c24dce2` y se actualizó el change. Aparte, `4418074` corrigió que las respuestas de error salían sin headers CORS.
- **Evidencia:** PR #19 (`36308bd`, `adf906a`, `c24dce2`, `4418074`), PR #22 (`749a1be`), [change archivado](../openspec/changes/archive/2026-11-23-ventas-devoluciones/proposal.md).

### 2026-11-23 — Cuentas, perfil y recuperación en auth (PR #17)
- **Hecho:** registro con datos personales y verificación por email, política de contraseñas, bloqueo al quinto intento fallido, recuperación de contraseña, perfil, administración de cuentas, revocación inmediata de tokens y Mailpit para los emails de desarrollo. El change se archivó el 2026-11-10.
- **Decisiones:**
  - Revocación inmediata con una marca en Redis que el gateway consulta, en lugar de llamar a auth en cada request, para que el sistema siga funcionando con auth caído ([design §8](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md#8-revocación-inmediata-con-redis)).
  - El login solo revela el estado de la cuenta a quien conoce la contraseña ([design §3](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md#3-login-sin-revelar-qué-cuentas-existen)).
  - Mailpit sin puertos publicados, porque la bandeja contiene links de restablecimiento ([design §7](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/design.md#7-servidor-de-email-de-desarrollo-mailpit)).
- **Problemas:** la review del PR (8 hallazgos) dio lugar a la entrada siguiente.
- **Evidencia:** PR #17 (`fbef893`, `9488316`, `2b5a6ef`), [change archivado](../openspec/changes/archive/2026-11-10-auth-cuentas-y-perfil/proposal.md).

### 2026-11-23 — Correcciones de la review de auth (PR #17)
- **Hecho:** dos changes de corrección dentro del mismo PR. `auth-correcciones-review` resolvió los 8 hallazgos de la primera review, con un test por punto. `auth-perfil-parcial-y-cartelera` resolvió dos problemas del frontend que encontró la segunda revisión.
- **Decisiones:**
  - El frontend no manda token a las 7 rutas públicas de auth y renueva el token en las protegidas; el gateway no cambia ([design §1](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md#1-rutas-públicas-de-auth-como-lista-explícita-en-el-frontend), [§2](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md#2-el-gateway-no-cambia)).
  - Una cuenta bloqueada recibe siempre el 401 genérico, para no confirmar la contraseña ([design §4](../openspec/changes/archive/2026-11-22-auth-correcciones-review/design.md#4-login-el-estado-se-evalúa-después-de-la-contraseña-con-respuestas-iguales-para-bloqueada)).
  - El perfil envía solo los campos modificados, en vez de aflojar la validación del backend ([design §1](../openspec/changes/archive/2026-11-23-auth-perfil-parcial-y-cartelera/design.md#1-el-perfil-envía-solo-los-campos-modificados)).
- **Problemas:** perfil y administración cerraban la sesión en vez de renovar el token; un token revocado rompía el link de restablecimiento; el cambio de contraseña podía revocar la sesión recién emitida; owners y admins no podían guardar su perfil; la cartelera llevaba al login con la sesión revocada.
- **Evidencia:** PR #17 (`114aa30`, `6f9b22f`, `0b6e9eb`), changes archivados [auth-correcciones-review](../openspec/changes/archive/2026-11-22-auth-correcciones-review/proposal.md) y [auth-perfil-parcial-y-cartelera](../openspec/changes/archive/2026-11-23-auth-perfil-parcial-y-cartelera/proposal.md).

### 2026-11-23 — Script de datos de demo (PR #21)
- **Hecho:** `scripts/cargar_datos_demo.py` carga usuarios, recintos y 9 eventos en todos los estados.
- **Decisiones:** carga por la API y no por SQL, para que cada evento publicado llegue a ventas con su inventario; se corre a mano y es idempotente (PR #21).
- **Evidencia:** PR #21 (`742f591`); el PR #20, con el mismo contenido, se cerró sin mergear.

### 2026-12-02 — Marca y mockups (PR #23)
- **Hecho:** entra al repo el manual de marca Tik-quet (`docs/marca/`) y un prototipo navegable de todas las pantallas por rol, en escritorio y celular, con su PDF (`docs/mockups/`). No cambia la app.
- **Decisiones:**
  - Una página HTML responsive por pantalla, no dos dibujos, para que las versiones no se desincronicen ([design §1](../openspec/changes/archive/2026-11-29-mockups-pantallas/design.md#1-una-página-html-responsive-por-pantalla-no-dos-dibujos)).
  - Los tokens de la marca viven en un solo CSS, base para aplicarla después al frontend ([design §2](../openspec/changes/archive/2026-11-29-mockups-pantallas/design.md#2-tokens-de-la-marca-en-una-hoja-de-estilos-compartida)).
  - PDF generado con Playwright, la misma herramienta que el manual ([design §6](../openspec/changes/archive/2026-11-29-mockups-pantallas/design.md#6-generación-del-pdf-con-playwright-igual-que-el-manual)).
- **Evidencia:** PR #23 (`0159163`), [change archivado](../openspec/changes/archive/2026-11-29-mockups-pantallas/proposal.md).

### 2026-12-02 — Inventario reenviado con otro contenido (PR #24)
- **Hecho:** ventas compara el inventario reenviado con el guardado: si es igual no hace nada, si cambió y nunca hubo reservas lo reemplaza, y si hubo reservas responde 409. Eventos informa ese 409 en lugar de un 503.
- **Decisiones:** "tuvo reservas" es estricto (alcanza una cancelada o vencida), para no borrar tickets que alguna vez se reservaron; la comparación toma `FOR UPDATE` sobre la fila del evento (PR #24).
- **Problemas:** el design de la Etapa I suponía que reintentar la publicación tras un timeout era idempotente y lo corregía, pero ventas ignoraba un reenvío con otro contenido y seguía vendiendo el inventario viejo. En la revisión del fix (`cc9347a`) se agregó la validación de precio y fecha, porque un precio inválido daba 500.
- **Evidencia:** PR #24 (`85be7e5`, `cc9347a`); specs `ventas/compra-concurrencia` y `eventos/catalogo-zonas` actualizadas.

### 2026-12-03 — Integración de `dev` en `main` (PR #25)
- **Hecho:** pasa a `main` todo lo integrado desde el PR #15: auth, eventos, devoluciones, script de demo, marca y mockups, y el fix de inventario.
- **Evidencia:** PR #25 (`70ec726`).

### 2026-12-04 — Correcciones de seguridad de la revisión del 2026-12-02 (PR #26, #27, #28)
- **Hecho:** se corrigieron los hallazgos más graves que seguían abiertos de una revisión de seguridad sobre `dev`: el acceso a `/internal/*` de ventas a través del gateway (S1, con el bypass del rate limit S3, misma causa), un login en curso que sobrevivía al restablecimiento de contraseña (S2) y un 500 con fechas sin zona horaria (M1). Cada PR pasó por una revisión independiente y por pruebas de mutación antes del merge.
- **Decisiones:**
  - Gateway: las rutas reenviadas se validan con una **lista blanca de caracteres** (rechazo por defecto), no con una lista negra de `.` y `..`, que dejaba pasar variantes como `..;`, `\` o unicode. Se descartó declarar en el gateway una lista blanca de rutas por endpoint, por costo de mantenimiento. La alternativa más robusta, un **secreto compartido entre servicios en `/internal/*`**, queda para después: protegería esas rutas aunque apareciera otra forma de colarse por la ruta.
  - Auth: los UPDATE de login y de cambio de contraseña se condicionan al hash verificado y al estado activo, y todas las operaciones toman la fila de `users` primero. Así se cierra la carrera y, de paso, desaparece un deadlock que ya existía entre restablecimiento y bloqueo por admin.
  - Fechas: las fechas de entrada exigen zona horaria (`AwareDatetime`) en eventos y en ventas.
  - Criterio para las specs: un fix puede agregar escenarios a un requirement existente; cambiar un requirement exige un change de OpenSpec (ver `CONTRIBUTE.md`).
- **Problemas:** el error del gateway apareció al documentar la arquitectura (`arquitectura.md`): los endpoints `/internal/*` no tenían autenticación y confiaban en que el gateway nunca los reenviara. Se reprodujo contra el entorno levantado (un cliente canceló un evento ajeno).
- **Evidencia:** PR #26, #27, #28.

---

## Pendiente

Según las etapas de `openspec/config.yaml`:

- Etapa II: sistema de recomendación.
- Etapa II: cache con Redis.
- Etapa III: colas de venta con RabbitMQ.
- Etapa III: búsqueda avanzada.
- Etapa III: nginx como balanceador frente a varias réplicas del gateway.
- Etapa III: stress test, incluida la caída de una instancia del gateway bajo carga.

Mejoras de seguridad postergadas:

- Secreto compartido entre servicios en las rutas `/internal/*` de ventas (defensa en profundidad del fix del PR #26).
