# Buscar título y sinopsis en español antes de traducir

## Spec

**Objetivo**: antes de traducir del inglés, cada episodio con hueco se busca en español en TheTVDB, después en TMDB y después en la plataforma o cadena que lo emite, y queda dicho de dónde salió cada texto.

**Fuera de alcance**: FilmAffinity (decisión del usuario); scrapers por plataforma; buscar en TMDB por nombre de serie y número de episodio; `tvdb_es_helper.user.js`; el formato de `series/*.csv` e `index.json`; guardar en TheTVDB; aportar datos a TMDB; dependencias fuera de la stdlib.

**Decisiones del usuario**: los CSV sacados con el botón de Tidyfin también pasan por TMDB (criterio 9); API key gratuita de TMDB en `.env` (`TMDB_API_KEY`, la añade él); el texto oficial en español se reescribe, no se copia; sin fuente en español se traduce del inglés.

### Criterios de aceptación
1. [ ] Con `TMDB_API_KEY` definida, `traer_huecos.py` consulta TMDB por el `tvdb_id` del episodio para cada fila que sobrevive a los filtros (y a TheTVDB, con `--verificar-tvdb`), y entrega a la skill, por `tvdb_id`, el título y la sinopsis en español hallados con su origen (`TMDB es-ES` / `TMDB es-MX`). Lo descartado por tener ya sinopsis en TheTVDB no genera peticiones a TMDB.
2. [ ] No cuenta como texto en español: un campo vacío, una sinopsis en inglés ni un título genérico (`Episodio 3`, `Episode 3`, `Capítulo 3`). `es-ES` tiene prioridad sobre `es-MX`, que solo sirve como material a reescribir en español de España.
3. [ ] Sin `TMDB_API_KEY`, o con error de TMDB (clave rechazada, sin resultado, 429, red, respuesta no JSON), el script termina con código 0, no pierde filas y dice cuántas quedaron sin consultar y por qué. La clave no aparece en stdout, stderr ni en ningún fichero generado.
4. [ ] `huecos.csv` conserva su cabecera exacta y el texto de la sinopsis de TMDB nunca se escribe en `sinopsis_es`. Un título `es-ES` no genérico sí se precarga en `titulo_es` si está vacío, sin pisar el de TheTVDB.
5. [ ] `traducir_tvdb.py check --final` da error si una `sinopsis_es` es idéntica (ignorando mayúsculas y signos) a la sinopsis en español entregada por TMDB para ese episodio.
6. [ ] La skill fija este orden por episodio: TheTVDB, TMDB, búsqueda web en la plataforma o cadena emisora, traducción de `sinopsis_orig`. La búsqueda web se hace también cuando hay `sinopsis_orig`; lo hallado se reescribe; si no hay texto en español ni en inglés, el campo queda en blanco.
7. [ ] El resumen de la skill indica para cada fila el origen del título y de la sinopsis (TheTVDB, TMDB es-ES/es-MX, plataforma con su URL, traducción del inglés o en blanco).
8. [ ] `python3 -I scripts/test_traer_huecos.py` pasa sin red e incluye los casos de 2, 3 y 4; `.env.example` lista `TMDB_API_KEY` y `README.md` explica cómo obtenerla e incluye la atribución exigida: "This product uses the TMDB API but is not endorsed or certified by TMDB."
9. [ ] Un CSV con la cabecera de `huecos.csv` que no venga de `traer_huecos.py` (botón de Tidyfin) se puede enriquecer con TMDB sin consultar Jellyfin, cumpliendo 1–4; la skill lo hace antes de rellenarlo.

### Preguntas abiertas
Cada una lleva el supuesto con el que están redactados los criterios; aprobar la spec sin más lo acepta.
- **Títulos**: "reescribir" se aplica solo a sinopsis; un título oficial `es-ES` se copia tal cual (criterio 4). ¿Correcto?
- **es-MX**: se usa solo como material para reescribir la sinopsis y su título no se precarga. ¿O prefieres ignorar `es-MX` y traducir del inglés?
- **`--verificar-tvdb`**: se supone que la skill lo usa siempre, para que TheTVDB sea de verdad la primera fuente. Cuesta unos 1,2 s por episodio (unos 7 min para 328).
- **Tandas grandes**: la búsqueda web por episodio se supone sin tope (guiada por serie/temporada: una ficha suele servir para varios episodios). ¿Quieres un límite?
- **Tipo de clave**: se supone la "API Key" v3 de TMDB, no el "API Read Access Token".

### Comportamiento de TMDB

Comprobado en la documentación (developer.themoviedb.org) y con la clave real:
- `GET /3/find/{id}?external_source=tvdb_id` admite episodios de TV y devuelve `tv_episode_results`.
- `GET /3/tv/{serie}/season/{t}/episode/{e}/translations` devuelve una entrada por país, con `ES` y `MX` separados para `es`, cada una con `name` y `overview`.
- Autenticación v3 por parámetro `api_key` (va en la URL: no imprimir URLs) o Bearer con el token de lectura.
- Límite orientativo de unas 40 peticiones/s; hay que respetar el 429.
- Uso no comercial gratuito con atribución.

**Probado con la clave real** (6 episodios: Mono malo S02E03–E04, Solo asesinatos S06E04–E05, Sticks S02E06 y S02E09):
- Los 6 se localizan por TVDB id y todos traen título y sinopsis `es-ES`; `tv_episode_results` incluye `show_id`, `season_number` y `episode_number`.
- `es-MX` puede venir vacío o faltar.

**No verificado**: la cobertura fuera de esas series y qué devuelve `language=es-ES` sin traducción (usar `/translations` evita depender de ello).

### Contexto
- `scripts/traer_huecos.py:24` — `load_env`: ya carga `.env`; `TMDB_API_KEY` no necesita nada nuevo.
- `scripts/traer_huecos.py:54` — `build_rows`: filas como listas en el orden de `HEADER` (`:20`); índices 2 = tvdb_id, 4 = titulo_es, 5 = sinopsis_es, 8 = huecos. Tidyfin no aporta el TVDB id de la serie, solo su nombre.
- `scripts/traer_huecos.py:87` — `tvdb_spanish` / `parse_tvdb` (`:77`): patrón de consulta externa a imitar. Lee solo `data-language="spa"`.
- `scripts/traer_huecos.py:100` — `verify`: descarta lo que ya tiene sinopsis en TheTVDB, precarga el título y marca `TVDB:solo-sinopsis` en `huecos`; conserva la fila si la consulta falla; `lookup` y `pause` inyectables para tests. `--max` se aplica aquí (`:105`).
- `scripts/traer_huecos.py:138` — `_NoRedirect` / `fetch` (`:143`): opener que no reenvía el token a redirecciones.
- `scripts/traer_huecos.py:150` — `main`: opciones, orden de filtros, resumen final y `write_csv` (`:125`).
- `scripts/traducir_tvdb.py:34` — `looks_english`: reutilizable para el criterio 2; exige 6 palabras como mínimo. `norm` (`:24`) sirve para el 5.
- `scripts/traducir_tvdb.py:43` — `check`: exige cabecera exacta `HEAD` (`:13`) sin `--final` (`:49`); una columna nueva en `huecos.csv` lo rompería. `main()` se llama sin guarda `__main__` (`:141`), así que no se puede importar tal cual desde `traer_huecos.py`.
- `.claude/skills/traducir-tvdb/SKILL.md:12` — paso 0 (cómo ejecuta el script); `:15` — paso 3: hoy solo busca en la web si falta `sinopsis_orig`; `:22` — paso 6: resumen de origen solo para lo buscado; `:25` — reglas de títulos.
- `scripts/test_traer_huecos.py:57` — tests de `verify` con `lookup` falso; carga el módulo por ruta (`:10`).
- `.env.example:2` — variables actuales, falta `TMDB_API_KEY`. `.gitignore:1` ignora `incoming/`, donde puede vivir lo que se entregue a la skill.
- `README.md:21` — flujo asistido y opciones.
- `docs/plans/automatizar-traduccion.md:13` — criterios previos que no deben romperse (cabecera, idempotencia por `tvdb_id`).

## Plan
1. `scripts/traer_huecos.py` + tests (criterios 1–4, 9): consulta TMDB (`/find` + `/translations`), `incoming/tmdb.json` por `tvdb_id`, opción `--enriquecer CSV`.
2. `scripts/traducir_tvdb.py` + tests (criterio 5): `check --final` compara con `incoming/tmdb.json` (ubicación fija, para que valga también al partir el CSV por serie).
3. `SKILL.md`, `README.md`, `.env.example` (criterios 6–8).
4. Verificación: tests sin red, prueba real con TMDB y `reviewer`.
