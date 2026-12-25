# tvdb-es-helper

Asistente en Tampermonkey + catálogo de traducciones al español (`ES`) para rellenar títulos y sinopsis de episodios en [TheTVDB](https://thetvdb.com) y sinopsis de películas en [TMDB](https://www.themoviedb.org).

> El script rellena el formulario en tu navegador y **lo guarda solo a los 4 segundos**; cualquier tecla o clic lo cancela. Para guardar siempre a mano, desmarca *Auto-guardar* en el panel.

## Instalación en Tampermonkey

1. Instala el userscript directamente desde la URL raw:
   `https://raw.githubusercontent.com/ManuFA94/tvdb-es-helper/main/tvdb_es_helper.user.js`
2. Entra en cualquier página de `thetvdb.com` o `www.themoviedb.org`: verás el panel flotante **TVDB ES Helper** o **TMDB ES Helper** abajo a la derecha.
3. Pulsa **Sincronizar GitHub**, elige una serie del desplegable y pulsa **Cargar**.

## Estructura

- `tvdb_es_helper.user.js` — userscript genérico con `@updateURL` / `@downloadURL` y sincronización contra `index.json`.
- `index.json` — listado de series pendientes (`series`) y completadas (`archived`).
- `series/<slug>.csv` — CSV por serie pendiente con columnas `serie,season_episode,tvdb_id,titulo_es,sinopsis_es` (opcionalmente `tvdb_url` y `titulo_en`).
- `archived/<slug>.csv` — CSVs ya procesados y subidos a TheTVDB.
- `tmdb/<slug>.csv` — películas pendientes para TMDB (clave `tmdb`), con columnas `pelicula,anio,tmdb_id,tmdb_url,titulo_es,sinopsis_es`. Las ya subidas van a `tmdb/archived/` (clave `tmdb_archived`).
- `pendiente/<slug>.csv` — CSVs bloqueados que hay que comprobar más tarde; van en la clave `pendiente` de `index.json`, que el helper no muestra.

## Flujo asistido (Tidyfin → traducción → helper)

1. Copia `.env.example` a `.env` (ignorado por git; `chmod 600 .env`) y rellénalo: `JELLYFIN_URL`, `JELLYFIN_API_KEY`, `TMDB_API_KEY` (opcional) y, para avisos, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` y, si es un supergrupo con temas, `TELEGRAM_THREAD_ID`. Una variable ya definida en el entorno tiene prioridad.
2. `python3 -I scripts/traer_huecos.py` genera `incoming/huecos.csv` con los huecos de Tidyfin (Salud → Episodios) que aún no están en `series/`, `pendiente/` ni `archived/`.
3. La skill `traducir-tvdb` (`.claude/skills/`) traduce, valida con `scripts/traducir_tvdb.py check` y publica en `series/` + `index.json`. Cada texto sale de la primera fuente en español que lo tenga: TheTVDB, TMDB, la web de la plataforma y, si no, traducción del inglés.
4. `scripts/avisar_telegram.py` avisa de lo traducido y de si falta push o revisión. Nunca hace push solo.
5. Revisas y guardas en TheTVDB con el userscript; Jellyfin refresca después. Test: `python3 -I scripts/test_traer_huecos.py`.

Opciones de `traer_huecos.py`: `--since-days N` (30 por defecto, 0 = todo el histórico), `--serie "texto"`, `--max N` para trabajar por tandas, y `--verificar-tvdb` (1 petición por episodio a TheTVDB) para descartar lo que ya está traducido allí, y `--enriquecer CSV` para añadir TMDB a un CSV exportado con el botón de Tidyfin.

### Películas

1. `python3 -I scripts/traer_huecos.py --peliculas` genera `incoming/peliculas.csv` con las películas sin sinopsis en español en Salud que TMDB tampoco tiene en es-ES.
2. La skill `traducir-tvdb` las traduce y publica en `tmdb/`. El título se deja en blanco salvo que haya uno oficial en España: es norma de TMDB.
3. En `www.themoviedb.org`, con la sesión iniciada, sincroniza, carga la lista y pulsa *Ir al siguiente*. Si la ficha ya tiene otra sinopsis en es-ES, el helper no la toca. Tras guardar, vuelve a leer la ficha y solo marca la película como hecha si TMDB devuelve el texto.
4. Refresca las películas en Jellyfin con el botón de Salud de Tidyfin.

Test: `python3 -I scripts/test_peliculas.py`.

### Clave de TMDB

Crea una cuenta en [themoviedb.org](https://www.themoviedb.org), pide una API key en *Ajustes → API* y copia la «API Key» (v3) en `TMDB_API_KEY`. Lo hallado se guarda en `incoming/tmdb.json`.

This product uses the TMDB API but is not endorsed or certified by TMDB.
