# Proposal

## Why

La búsqueda espera de 4 a 6 s al modelo de lenguaje en casos donde no aporta nada. El más común es buscar por nombre de un artista, equipo u obra ("los piojos en La Plata"): el diccionario no conoce el nombre, se consulta al modelo, el modelo lo deja como texto libre y la interpretación queda igual que la del diccionario. Además, la cache de interpretaciones guarda también lo que resolvió el diccionario solo, que no ahorra nada, y nadie sabe cuántas veces acierta.

## What Changes

- **El diccionario reconoce los participantes del índice.** Igual que con las localidades, `descubrimiento` lee del índice los nombres de los participantes de los eventos publicados. Si las palabras que el diccionario no reconoce forman el nombre de un participante, no se consulta al modelo.
  - El nombre **no** se usa como filtro: queda en el texto libre y la búsqueda en el índice es la misma de hoy, así que aparecen los mismos eventos (por ejemplo, también un "Tributo a Los Piojos").
  - Las localidades, categorías, géneros y fechas se reconocen primero: si un participante se llama como una de ellas, gana el filtro.
- **Solo se cachean las interpretaciones que consultaron al modelo.** Si el diccionario alcanza, la interpretación se calcula en el momento y no se lee ni se escribe en Redis. Las que consultaron al modelo se guardan igual que hoy (24 h, o 5 min si el modelo falló).
- **Se cuentan los aciertos y fallos de esa cache** en Redis, para decidir con datos si conviene cambiar cómo se arma la clave.
- **Arreglo:** las localidades del índice se leían con el límite por defecto de Weaviate (100 grupos). Con más de 100 localidades, algunas dejaban de reconocerse sin aviso. Se pide un límite explícito, igual que para los participantes.
- **Fuera de este change:** armar la clave de la cache con lo que reconoció el diccionario y las palabras sobrantes, en lugar del texto normalizado. Se decide después, con los números del contador.

## Capabilities

### New Capabilities
<!-- Ninguna. -->

### Modified Capabilities
- `descubrimiento/busqueda-y-relacionados`: el requirement "El modelo de lenguaje solo completa al diccionario" suma el reconocimiento de participantes, y el requirement "Cache de interpretaciones y resultados" pasa a guardar solo las interpretaciones que consultaron al modelo y a contar sus aciertos y fallos.

## Impact

- **`services/descubrimiento`:**
  - `app/catalogo.py`: el catálogo suma los participantes.
  - `app/indice.py`: lectura de participantes y límite explícito en la de localidades.
  - `app/sync.py`: el catálogo se refresca también con los participantes.
  - `app/diccionario.py` y `app/hibrido.py`: reconocimiento de participantes y regla para consultar al modelo.
  - `app/busqueda.py` y `app/cache.py`: el diccionario corre antes de la cache, y el contador.
  - Sus tests.
- **README:** cómo leer el contador.
- **Sin cambios** en la API, el gateway, el frontend, el índice (no se reindexa), `eventos`, `ventas` ni el `docker-compose.yml`.
- **Comunicación entre servicios:** no se agrega ninguna. Los participantes salen del índice que `descubrimiento` ya mantiene.
