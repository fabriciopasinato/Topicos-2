# Tasks

Se implementa en la rama `feature/descubrimiento-interpretacion-sin-esperas`, creada desde `dev`.

## 1. Participantes en el índice y en el catálogo

- [x] 1.1 `Indice.participantes()` agrupando por `participantes`, y límite explícito de 10 000 grupos en `participantes()` y `localidades()` (design §2). Verificar con un test contra el Weaviate de test: con 150 eventos de participantes distintos, las dos lecturas devuelven los 150 valores.
- [x] 1.2 `Catalogo.participantes` (clave normalizada → nombre visible) con `con_participantes()`, y que `con_localidades()` y `con_participantes()` conserven el resto del catálogo. La huella no cambia con los participantes (design §2). Verificar con tests unitarios del catálogo.
- [x] 1.3 `Sincronizador.refrescar_catalogo()` carga también los participantes del índice. Verificar con un test de sincronización: después de un ciclo con un evento publicado con participantes, el catálogo los tiene; después de cancelarlo, ya no.

## 2. El diccionario reconoce participantes

- [x] 2.1 `InterpretacionCruda.reconocidas` y reconocimiento en `InterpreteDiccionario` después de fechas, localidades, categorías y géneros, por nombre completo sin relleno, los más largos primero, dejando las palabras en `texto` (design §3). Verificar con tests del diccionario: "los piojos en la plata" y "piojos en la plata" reconocen "Los Piojos" y dejan `texto` = "piojos"; "rock en la plata" con un participante "Rock" da el género rock; "ciro en la plata" no reconoce "Ciro y los Persas"; "Los Piojos Tributo" gana sobre "Los Piojos".
- [x] 2.2 `hay_que_completar()` descuenta las palabras reconocidas como participante. Verificar con tests de `hibrido`/`llm` con un cliente falso que cuenta llamadas: "los piojos en la plata" no llama al modelo; "los piojos para bailar" sí lo llama por "bailar"; el escenario "El modelo no explica nada" sigue igual sin el participante en el catálogo.

## 3. Cache solo para lo que consulta al modelo, y contadores

- [x] 3.1 `Cache.contar()` con `INCR` sobre `desc:metricas:interpretacion:aciertos` y `:fallos`, con fail-open (design §4). Verificar con tests: dos llamadas suben el contador a 2; 20 llamadas desde hilos en paralelo lo dejan en 20; con Redis caído no lanza.
- [x] 3.2 `Descubrimiento.interpretar()` corre el diccionario antes de la cache: sin intérprete o sin nada que completar responde sin tocar Redis; si no, lee la cache, cuenta acierto o fallo y guarda como hoy (design §1). Ajustar los tests de cache de `test_api.py` que usaban búsquedas que el diccionario resuelve solo ("cumbia", "hoy") para que necesiten al modelo. Verificar con tests de la API: búsqueda repetida que necesita al modelo lo llama una vez y deja 1 acierto y 1 fallo; "cumbia en La Plata" con el modelo configurado no crea claves `desc:interp:*` ni cambia los contadores; respaldo guardado como mucho 5 min; consulta al modelo sin aporte guardada 24 h; "hoy" se reinterpreta otro día; Redis caído responde igual.
- [x] 3.3 Test de la API del escenario "Nombre de un participante": con un recital de "Los Piojos" en La Plata indexado y un intérprete falso, "los piojos en La Plata" no lo llama, responde `interpretacion_por` = `diccionario` con texto libre "piojos" y el recital entre los resultados; con un "Tributo a Los Piojos" de otra banda, "los piojos" devuelve los dos.
- [x] 3.4 README, sección de descubrimiento: qué búsquedas se cachean y cómo leer y reiniciar los contadores con `redis-cli`. Verificar corriendo el comando documentado contra el stack levantado.

## 4. Verificación

- [x] 4.1 Correr toda la suite de `services/descubrimiento` contra la infraestructura de test (`docker compose -f docker-compose.test.yml up -d --wait`) y verificar que pasa completa.
- [x] 4.2 `openspec validate descubrimiento-interpretacion-sin-esperas --strict` sin errores.

## Workflow follow-up

- PR de `feature/descubrimiento-interpretacion-sin-esperas` a `dev`, con el CI en verde.
- Después del merge, archivar el change con `/opsx:archive` en una rama `chore/` y sincronizar `openspec/specs/descubrimiento/busqueda-y-relacionados`.
- Con los contadores de unas semanas de uso, decidir si se arma la clave de la cache con lo que reconoció el diccionario.
