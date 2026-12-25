# Películas en TMDB con el mismo flujo que TheTVDB

## Spec

**Objetivo**: las películas que Tidyfin marca en Salud sin sinopsis o con la sinopsis sin traducir se traducen, se encolan y se guardan en TMDB (es-ES) con el helper, igual que hoy los episodios en TheTVDB.

**Alcance medido (2026-12-25)**: 64 películas en toda la biblioteca (54 con sinopsis en otro idioma y 10 sin sinopsis). Al menos una no tiene ID de TMDB y casi ninguna tiene creada la traducción es-ES.

**Fuera de alcance**: episodios y series (siguen en TheTVDB); pósteres, géneros y eslogan; escribir en TMDB desde los scripts; dependencias fuera de la stdlib; cambios en Tidyfin.

### Normas de TMDB que condicionan el diseño
- Título: «The translated title field should be left blank if there is no official translation» (https://www.themoviedb.org/bible/movie). Los títulos **no se traducen por nuestra cuenta**, al contrario que en TheTVDB.
- Sinopsis: se admite traducción propia; no se copia de otras webs; breve, sin spoilers, enlaces ni firma. No recomiendan Google Translate. Las páginas leídas no dicen nada sobre texto de IA ni sobre scripts; las condiciones de uso no se han leído.
- El idioma-región (es-ES) tiene que existir en la ficha antes de añadirle datos.

### Criterios de aceptación
1. [x] `traer_huecos.py --peliculas` genera `incoming/peliculas.csv` con las películas con hueco de sinopsis en Salud, respetando sus exclusiones, y dice cuántas omite por no tener ID de TMDB o por estar ya en cola o archivadas.
2. [x] Consulta TMDB por cada película: descarta la que ya tenga sinopsis es-ES (basta refrescarla en Jellyfin; se cuentan aparte), entrega la es-MX solo como material para reescribir, y ante un error conserva la fila y lo dice. La clave no aparece en ninguna salida.
3. [x] El CSV usa las columnas `tmdb_id` y `tmdb_url`, nunca `tvdb_id`: un mismo número en los dos sitios no se confunde.
4. [x] `titulo_es` queda vacío salvo título oficial en España con su fuente. `check --final` avisa de cada fila con título para confirmarlo.
5. [x] `check --final` rechaza la sinopsis en inglés sin traducir, la copiada de TMDB, la que lleve enlaces y la que pase de 1000 caracteres (límite nuestro: TMDB solo pide «unas líneas»).
6. [x] `publish` escribe en `tmdb/<slug>.csv` y en la clave `tmdb` de `index.json`. Las claves `series`, `archived` y `pendiente` no cambian, así que ni la cola de TheTVDB ni la tarea diaria de Tidyfin ven estas filas.
7. [ ] En themoviedb.org, el userscript sincroniza solo la clave `tmdb` y recorre la cola abriendo la edición es-ES de cada película.
8. [ ] Rellena la sinopsis en el formulario es-ES y el título solo si la fila lo trae. Si la página no está en es-ES (no existe el campo `es_ES_overview`), no rellena ni guarda: lo dice en el panel.
9. [ ] Si el campo ya tiene otro texto en TMDB, no lo pisa ni autoguarda: pide revisión.
10. [ ] Autoguardado de 4 s cancelable y salto a la siguiente, igual que en TheTVDB. Una película solo se marca hecha cuando se ha enviado el guardado.
11. [x] En thetvdb.com el comportamiento no cambia.
12. [ ] Tests sin red para 1-6. 7-10 se prueban en TMDB con Pícaros (67697, es-ES ya creada) y con una película sin es-ES.
13. [x] La skill y el README explican el flujo de películas.

### Decisiones del usuario (spec aprobada el 2026-12-25)
- **Solo películas**: los episodios y las series siguen en TheTVDB, que es donde ya funcionan.
- **Autoguardado en TMDB**: activado como en TheTVDB. La alternativa es rellenar y que el usuario pulse guardar.
- **Refresco en Jellyfin**: la tarea diaria de Tidyfin solo mira episodios; las películas se refrescan con el botón de Salud. Ampliar la tarea sería un cambio aparte en Tidyfin.

### Formulario de edición (volcado del usuario, 2026-12-25)
Comprobado en Pícaros (67697, con es-ES) y A2 (111913, sin ninguna traducción al español según la API): los campos son los mismos.
- URL: `/movie/<id>/edit?language=es-ES`; TMDB redirige a `/movie/<id>-<slug>/edit`, así que el id se saca del número inicial.
- Formulario `#primary_facts_form`; sinopsis `textarea#es_ES_overview`; título `input#es_ES_translated_title`; guardar `input#submit[name=commit]`. El campo `#title` es otro: no se toca.
- El botón se llama `submit` y tapa `form.submit()`: hay que guardar con `.click()`, como ya hace el userscript.
- `fetch` a raw.githubusercontent.com responde 200 con `@grant none`: no hace falta `GM_xmlhttpRequest`.

### Cambios durante la ejecución
- Criterio 10, más estricto: tras guardar, el userscript relee la edición es-ES y solo marca la película como hecha si TMDB devuelve el texto. Si no puede confirmarlo, lo dice y no salta.
- Criterio 2: una sinopsis de Jellyfin vacía o recortada («...») se sustituye por la inglesa de TMDB.
- Prueba real (2026-12-25): sin traducción es-ES, TMDB lleva a `/translate/movie/<id>` y hay que pulsar «Crear traducción». El userscript lo pulsa con la misma cuenta atrás cancelable, una vez por película (2.8.1).
- Títulos (2.9.0): 9 de las 61 llevan título con fuente que lo da para España; el resto, en blanco. La clave de «hecha» incluye el título, así que esas 9 vuelven a quedar pendientes al recargar la lista, y el guardado se confirma con sinopsis y título. Fuentes:
  - 130251 El león de Mongolia: https://lumiere.obs.coe.int/movie/254069/
  - 128049 El moderno mosquetero: https://www.allmovie.com/movie/v102652
  - 47190 El padre Sergio: https://silentera.com/PSFL/data/O/OtetsSergii1918.html
  - 184497 El perfecto payaso: https://silentbeauties.blogspot.com/2012/09/the-perfect-clown-1925.html
  - 174885 Tomasín con vida y sin boda: https://www.allmovie.com/movie/huns-and-hyphens-am72745
  - 175395 Jaimito juez: https://silentera.com/PSFL/data/R/RentCollector1921.html
  - 185579 La sexta parte del mundo: https://allmovie.com/movie/v139411
  - 956443 El asesinato de un periodista: https://www.filmin.es/pelicula/el-asesinato-de-un-periodista
  - 255666 Doctor Caligari…: https://www.themoviedb.org/movie/255666/titles
- Lote 1: 61 películas. Fuera 2 con el ID retirado de TMDB (10614 y 1824935) y 1 sin ID.

### Sin verificar (se prueba con el primer guardado real)
- Si guardar en una película sin es-ES crea la traducción sin pasos extra.
- Si el guardado lanza el evento `submit` y qué página queda después; de eso depende marcar la película como hecha (criterio 10).

### Contexto
- `tvdb_es_helper.user.js`: reutilizables la cola, `parseCSV`, `scheduleAutoSave` y el panel; propios de TheTVDB `currentTargetId`, `findTranslationFields`, `findTranslationLink`, `buildNextUrl` y `fetchIndex`. localStorage es por dominio: lo hecho en un sitio no afecta al otro.
- `scripts/traer_huecos.py`: reutilizables `tmdb_get`, `_is_spanish`, `fetch`/`_NoRedirect`. `GET /Tidyfin/Salud?applyExclusions=true` da las películas sin sinopsis ni IDs; se completan con `GET /Items?ids=…&fields=Overview,ProviderIds,OriginalTitle`.
- `scripts/traducir_tvdb.py`: `check` y `publish` tienen fija la cabecera de TheTVDB.

## Plan

**CSV de películas** (`incoming/peliculas.csv`): `pelicula,anio,tmdb_id,tmdb_url,titulo_es,sinopsis_es` y, solo en el de trabajo, `titulo_orig,sinopsis_orig,huecos`. `check` y `publish` reconocen el tipo por la cabecera; no hay comandos nuevos. Lo archivado va a `tmdb/archived/<slug>.csv` y a la clave `tmdb_archived`: Tidyfin solo lee `archived/*.csv` en la raíz.

1. **Traer** (`scripts/traer_huecos.py`, criterios 1-3): `--peliculas`; `Salud` → `Items` → TMDB. La sinopsis en español que no sirva para descartar la fila va a `incoming/tmdb_peliculas.json`.
2. **Validar y publicar** (`scripts/traducir_tvdb.py`, criterios 3-6).
3. **Tests sin red** (`scripts/test_peliculas.py`, criterio 12).
4. **Userscript** (criterios 7-11): sitio detectado por `location.hostname`; en TMDB cambian el id, los campos, la URL siguiente y la clave del índice.
5. **Traducir** las películas que queden y pasarles `check --final`. `publish` en local.
6. **Skill y README** (criterio 13) y `reviewer`.
7. **Prueba real** del usuario desde Firefox: Pícaros y A2 antes que el resto. Requiere subir la rama (se pide aparte).
