# tvdb-es-helper

Asistente en Tampermonkey + catálogo de traducciones al español (`ES`) para rellenar títulos y sinopsis de episodios en [TheTVDB](https://thetvdb.com).

> El script **nunca envía formularios automáticamente**: abre/rellena los campos en tu navegador para que revises y pulses *Guardar* manualmente.

## Instalación en Tampermonkey

1. Instala el userscript directamente desde la URL raw:
   `https://raw.githubusercontent.com/ManuFA94/tvdb-es-helper/main/tvdb_es_helper.user.js`
2. Entra en cualquier página de `thetvdb.com`: verás el panel flotante **TVDB ES Helper** abajo a la derecha.
3. Pulsa **Sincronizar GitHub**, elige una serie del desplegable y pulsa **Cargar**.

## Estructura

- `tvdb_es_helper.user.js` — userscript genérico con `@updateURL` / `@downloadURL` y sincronización contra `index.json`.
- `index.json` — listado de series pendientes (`series`) y completadas (`archived`).
- `series/<slug>.csv` — CSV por serie pendiente con columnas `serie,season_episode,tvdb_id,titulo_es,sinopsis_es` (opcionalmente `tvdb_url` y `titulo_en`).
- `archived/<slug>.csv` — CSVs ya procesados y subidos a TheTVDB.
