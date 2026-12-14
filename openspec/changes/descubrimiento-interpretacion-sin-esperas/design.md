# Design

## Context

Hoy, en `Descubrimiento.interpretar()`, se lee la cache por el texto normalizado **antes** de interpretar, y recién si no está se llama al intérprete. Con un modelo configurado, el intérprete (`InterpreteLLM.interpretar_con_origen()`) corre el diccionario y decide con `hay_que_completar()` si consulta al modelo. Por eso la cache no puede distinguir una interpretación cara de una gratis, y guarda las dos.

El catálogo contra el que interpreta el diccionario (`Catalogo`) tiene categorías y géneros de `eventos` y las localidades del índice, que el sincronizador refresca en cada ciclo con una agregación de Weaviate agrupada por `localidad`. Los participantes ya están indexados en cada evento (`participantes`, lista de texto) y entran en la búsqueda por palabras y en el vector.

Motivación y alcance: ver `proposal.md`. Comportamiento: ver la delta spec de `descubrimiento/busqueda-y-relacionados`.

## Goals / Non-Goals

**Goals:**
- Que una búsqueda por nombre completo de un participante no espere al modelo.
- Que la cache de interpretaciones solo guarde lo que ahorra una consulta al modelo, y que se pueda medir cuánto acierta.

**Non-Goals:**
- Reconocer nombres de eventos u organizadores, o nombres incompletos ("ciro" por "Ciro y los Persas").
- Usar el participante como filtro o cambiar cómo se ordenan los resultados.
- Cambiar cómo se arma la clave de la cache: se decide después, con los contadores.
- Exponer los contadores por la API o en `/health`.

## Decisions

### 1. El diccionario corre antes de la cache

`Descubrimiento.interpretar()` corre primero el diccionario sobre el catálogo vigente:
- Si no hay intérprete (`LLM_PROVEEDOR=ninguno`) o `hay_que_completar()` da falso, valida y devuelve la interpretación por diccionario, sin tocar Redis.
- Si no, recién ahí lee la cache por la clave de hoy (sin cambios). Si no está, llama al intérprete y guarda el resultado como hoy: 24 h, o 5 min si fue respaldo.

`InterpreteLLM.interpretar_con_origen()` no cambia de firma y vuelve a correr el diccionario adentro.
- *Por qué:* el diccionario es determinístico y tarda microsegundos, así que repetirlo no cuesta nada. A cambio, no cambia la interfaz que usan los dobles de prueba (`InterpreteFalso`), `app.evaluar` y los tests de `test_llm.py` y `test_hibrido.py`.
- *Alternativa descartada:* pasarle al intérprete el resultado del diccionario (`completar(q, dic, ...)`). Evita la repetición, pero obliga a cambiar todos esos lugares por una ganancia que no se mide.

### 2. Participantes en el catálogo, leídos del índice

`Indice.participantes()` agrega la colección agrupando por `participantes`, igual que `localidades()`. Weaviate agrupa por cada valor de la lista. El sincronizador refresca los dos en cada ciclo, en `refrescar_catalogo()`, y el catálogo nuevo reemplaza al anterior de una vez (una asignación en `EstadoCompartido`), así que una búsqueda en curso ve el catálogo viejo o el nuevo completo, nunca uno a medias.

- **Límite explícito:** sin límite, la agregación agrupada de Weaviate 1.40 devuelve como mucho 100 grupos (verificado contra el Weaviate de test con 150 valores distintos). Las dos lecturas pasan un límite de 10 000. Esto arregla también `localidades()`, que hoy perdería localidades a partir de la 101.
- *Alternativa descartada:* pedir los participantes a `eventos` por un endpoint nuevo. Agregaría una dependencia y un endpoint, cuando el índice ya tiene exactamente los participantes de los eventos que se pueden encontrar.
- **La huella del catálogo no incluye los participantes.** Como el diccionario corre antes de la cache, una búsqueda que pasa a reconocer un participante ya no llega a leer la cache. Y si un participante sale del índice, la búsqueda vuelve a necesitar al modelo, y lo que haya en cache para ese texto también fue una consulta al modelo. Incluirlos invalidaría todas las interpretaciones guardadas cada vez que se publica un evento con un participante nuevo.

### 3. Cómo reconoce el diccionario un participante

- **Después de los filtros:** primero se reconocen fechas, localidades, categorías y géneros, como hoy. Los participantes se buscan en lo que queda. Así, si un participante se llama "Rock", "rock" sigue siendo el género.
- **Por nombre completo, sin relleno:** el nombre y el texto se comparan como secuencias de palabras normalizadas, sin las palabras de relleno del diccionario (`los`, `de`, `y`...). "Los Piojos" queda como `piojos`, y "Ciro y los Persas" como `ciro persas`. Hay coincidencia si esa secuencia aparece seguida en el texto. Así, "piojos en la plata" y "los piojos en la plata" reconocen a "Los Piojos", y "ciro en la plata" no reconoce a "Ciro y los Persas".
- **Los nombres más largos primero**, como ya hace el diccionario con las frases, para que "Los Piojos Tributo" gane sobre "Los Piojos" si existen los dos.
- **No se vuelve filtro:** las palabras reconocidas quedan en `InterpretacionCruda.texto`, como hoy, y se anotan en un campo nuevo `InterpretacionCruda.reconocidas`. `hay_que_completar()` descuenta esas palabras de las sobrantes. El campo no pasa a `Interpretacion`: la respuesta de la API no cambia.
- *Alternativa descartada:* coincidencia parcial o aproximada (por ejemplo, "ciro"). Una sola palabra común de un nombre ("Los Gatos" → "gatos") taparía consultas al modelo que sí aportaban.

### 4. Contadores en Redis

`Cache.contar(metrica)` hace `INCR` sobre `desc:metricas:interpretacion:aciertos` o `desc:metricas:interpretacion:fallos`, sin vencimiento y con el mismo fail-open que el resto de la cache.
- `INCR` es atómico en Redis: con búsquedas simultáneas no se pierde ninguna cuenta.
- Se cuenta solo en la rama que necesita al modelo (decisión 1): acierto si la clave estaba, fallo si no.
- Se leen con `docker compose exec redis redis-cli mget desc:metricas:interpretacion:aciertos desc:metricas:interpretacion:fallos`, documentado en el README. Se reinician borrando las dos claves.
- *Alternativa descartada:* informarlos en `/health`. Cambiaría el contrato de un requirement que no hace falta tocar para esto.

### Comunicaciones

No se agrega ninguna comunicación entre servicios. `descubrimiento` → Weaviate (HTTP y gRPC, sync) suma una agregación por ciclo de sincronización. `descubrimiento` → Redis (TCP, sync) suma un `INCR` por búsqueda que necesita al modelo.

## Risks / Trade-offs

- **[Riesgo] Un participante con el nombre de una palabra común** (por ejemplo, una banda llamada "Bailar") hace que esa palabra deje de llevar al modelo: "algo para bailar" ya no se completaría con un género. → Los filtros se reconocen antes, la búsqueda por palabras y vectores sigue encontrando eventos, y el caso queda en un test que fija el comportamiento.
- **[Riesgo] Muchos participantes:** el diccionario recorre todos los nombres en cada búsqueda. Con miles de participantes son miles de comparaciones de pocas palabras, despreciables frente a la consulta a Weaviate. → Si creciera mucho, se indexan los nombres por su primera palabra.
- **[Trade-off] El diccionario se corre dos veces** cuando se consulta al modelo (decisión 1). Es determinístico y barato.
- **[Trade-off] Los contadores no vencen y no distinguen por día.** Alcanzan para decidir si la cache sirve. Si se necesita una serie en el tiempo, se reinician a mano.

## Migration Plan

- Sin migraciones de base ni reindexado: los participantes ya están en el índice.
- Despliegue: reconstruir la imagen de `descubrimiento` (`docker compose up -d --build descubrimiento`). En el primer ciclo de sincronización el catálogo ya tiene los participantes.
- Las interpretaciones por diccionario que quedaron en Redis de antes vencen solas en 24 h y ya no se leen.
- Rollback: volver a la imagen anterior. Los contadores quedan en Redis sin efecto.
