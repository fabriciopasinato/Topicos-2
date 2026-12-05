# Cómo contribuir

Reglas para trabajar en el repo. El contexto completo del proyecto (stack, arquitectura, reglas de los artefactos) está en `openspec/config.yaml`.

## Ramas y PR

- `main`: versión estable/entregable. `dev`: integración.
- Nunca se hace push directo a `main` ni a `dev`.
- Todo trabajo sale de `dev` en una rama propia y vuelve por PR a `dev`:
  - `feature/<nombre>`: funcionalidad nueva (cada change de OpenSpec va en `feature/<change>`).
  - `fix/<nombre>`: corrección de un error.
  - `chore/<nombre>`: documentación, CI, scripts o configuración, sin change de OpenSpec.
- La única rama que puede abrir PR a `main` es `dev`, y solo cuando `dev` está estable.
- Un PR se mergea solo con el CI en verde.

```bash
git switch dev
git pull
git switch -c feature/<nombre>
# ... cambios y commits ...
git push -u origin feature/<nombre>
gh pr create --base dev
```

## Ciclo de un change de OpenSpec

Cada etapa o funcionalidad es un change de OpenSpec, trabajado en su rama `feature/<change>` creada desde `dev`. Los artefactos se escriben en español.

1. **proposal**: qué se cambia y por qué.
2. **specs**: requirements con al menos un escenario WHEN/THEN cada uno, y escenarios de concurrencia cuando aplique.
3. **design**: decisiones técnicas; para cada comunicación entre servicios, si es sync (HTTP) o async (cola).
4. **tasks**: toda tarea que agrega o cambia código incluye sus tests, y todo cambio de modelo de datos tiene su tarea de migración Alembic.
5. **implement**: se recorren las tasks.
6. **archive**: el change pasa a `openspec/changes/archive/<fecha>-<change>/` y sus specs se sincronizan en `openspec/specs/`.

### ¿Change de OpenSpec o fix directo?

- **Fix directo** (rama `fix/<nombre>`, sin change): el código no cumple algo que la spec ya exige. El PR trae el test que reproduce el bug y puede **agregar escenarios** a un requirement existente en `openspec/specs/` para dejar explícito el caso que fallaba.
- **Change de OpenSpec**: hay que agregar, modificar o eliminar un requirement, o tomar una decisión de diseño nueva. Un fix nunca cambia el texto de un requirement.

Con Claude Code, el ciclo se recorre con los comandos de `.claude/commands/opsx/`: `/opsx:propose` (genera proposal, specs, design y tasks), `/opsx:apply` (implementa), `/opsx:archive` (archiva y sincroniza specs). También están `/opsx:explore`, `/opsx:update` y `/opsx:sync`.

## Tests

- Toda PR con código trae sus tests.
- Backend: pytest por servicio (`services/auth`, `services/eventos`, `services/ventas`, `gateway`), con tests unitarios de la lógica de negocio y de integración con FastAPI TestClient contra una base PostgreSQL de test (termina en `_test`, nunca la de desarrollo). Cada test hace rollback para arrancar con la base limpia.
- Frontend: Vitest + Testing Library, con MSW para simular la API; no dependen del backend real.
- Todo cambio de modelo de datos viene con su migración Alembic. Nunca se modifica el esquema a mano.

Cómo correrlos: sección [Tests](README.md#tests) del README.

## CI

Dos workflows en `.github/workflows/`:

- **`tests.yml`**, en todo pull request (a `dev` y a `main`):
  - `pytest`: un job por servicio (auth, eventos, ventas, gateway) con PostgreSQL 16 y Redis 7 como servicios. Crea las bases `_test` con el mismo script que el entorno local (`docker/postgres/01-init-databases.sh`) y corre `python -m pytest -v`.
  - `vitest (frontend)`: `npm ci`, `npm test` y `npm run build`.
  - `docker compose config`: valida `docker-compose.yml` (con `.env.example`) y `docker-compose.test.yml`.
- **`solo-dev-a-main.yml`**, en los pull request a `main`: falla si la rama de origen no es `dev`.

## Commits

Mensajes en español, con la forma `tipo(alcance): descripción`. El alcance es el servicio o área tocada y se omite si el cambio es transversal. Tipos usados: `feat`, `fix`, `docs`, `refactor`, `chore`.

Ejemplos del historial:

```
fix(ventas): un inventario reenviado con otro contenido ya no se ignora
feat(eventos): proceso eventos-cron para reintentar operaciones pendientes
docs(eventos): archivar change eventos-catalogo-ampliado y sincronizar specs
chore: script para cargar datos de demo por la API (#21)
```
