---
name: traducir-tvdb
description: Traduce al español los títulos y sinopsis de episodios de un CSV exportado desde el plugin Tidyfin («CSV para helper») y lo deja listo para tvdb_es_helper.user.js en series/. Úsala cuando el usuario pase un CSV con columnas titulo_es/sinopsis_es vacías y titulo_orig/sinopsis_orig.
---

# Traducir episodios para TheTVDB

Entrada: CSV con cabecera `serie,season_episode,tvdb_id,tvdb_url,titulo_es,sinopsis_es,titulo_orig,sinopsis_orig,huecos`. `titulo_es` y `sinopsis_es` vienen vacías. Salida: `series/<slug>.csv` con `serie,season_episode,tvdb_id,tvdb_url,titulo_es,sinopsis_es` y una entrada en `index.json`. El helper de Tampermonkey rellena TheTVDB; **nunca** se escribe en TheTVDB desde aquí.

## Pasos

0. **Sin CSV:** si el usuario no pasa ninguno, ejecuta `python3 -I scripts/traer_huecos.py  # opciones: --since-days N (30 por defecto, 0 = todo), --serie "texto", --max N, --verificar-tvdb (descarta lo que TheTVDB ya tiene con sinopsis en español; si solo hay título lo precarga en titulo_es y marca TVDB:solo-sinopsis en huecos)` (necesita `JELLYFIN_URL` y `JELLYFIN_API_KEY`, del entorno o del `.env` del repo; nunca leas, muestres ni commitees `.env`). Deja `incoming/huecos.csv` con solo los episodios que aún no están en `series/` ni `archived/`. Si dice «Nada nuevo», díselo al usuario y termina. Úsalo como CSV de entrada.
1. **Rama:** crea `feat/<slug>` antes de tocar nada si estás en `main`.
2. **Revisa el CSV:** `python3 scripts/traducir_tvdb.py check <csv>` (cabecera, `tvdb_id` numérico, filas sin texto original).
3. **Rellena `titulo_es` y `sinopsis_es` fila a fila**, editando el CSV (no inventes columnas):
   - Con `sinopsis_orig`: tradúcela a español natural de España. Respeta nombres propios, no añadas datos que no estén en el original. `titulo_orig` ya en español o nombre propio: cópialo tal cual.
   - Sin `sinopsis_orig` (hueco `SinSinopsis`): busca la sinopsis **en español** con WebSearch (TheTVDB, fichas oficiales de la plataforma o la cadena). Usa solo lo que dice la fuente, reescribiéndolo con tus palabras. Si no hay fuente fiable, **deja `sinopsis_es` en blanco** y dilo al usuario; nunca la inventes.
   - Estilo: mira 2-3 filas de `archived/` de la misma serie (o de otra similar): una o dos frases, tono neutro, sin spoilers añadidos. Máximo 1000 caracteres (límite de TheTVDB que aplica el helper).
   - Si traduces una serie con varios episodios de sinopsis parecida, mantén coherencia de nombres entre filas.
4. **Valida:** `python3 scripts/traducir_tvdb.py check <csv> --final`. Debe quedar sin errores; los avisos (sinopsis vacía, parece inglés) se comentan con el usuario.
5. **Publica en local:** `python3 scripts/traducir_tvdb.py publish <csv> --slug <slug> --title "<Serie>" [--tvdb-id <id de la serie>]`. Quita `titulo_orig`, `sinopsis_orig` y `huecos`, escribe `series/<slug>.csv` y añade la entrada a `index.json` (`series`).
6. **No commitees ni subas** salvo que el usuario lo pida. Resume: filas traducidas, filas en blanco y de dónde salió cada sinopsis buscada.
7. **Avisa por Telegram** (si hay variables, si no se omite solo): `python3 -I scripts/avisar_telegram.py "<mensaje>"` con: N episodios traducidos, M en blanco, rama actual y estado de subida. Estado: `git rev-list --count @{u}..HEAD` (>0 → «pendiente de push»; sin upstream → «rama sin subir»; commits sin hacer → «cambios sin commitear»). Es un aviso: el push y el merge solo los haces si el usuario lo confirma en esta sesión. Recuerda que falta revisar y guardar en TheTVDB con el helper.

## Reglas

- Tidyfin antepone una comilla `'` a los campos que empiezan por `=`, `+`, `-` o `@` (defensa contra inyección en hojas de cálculo). En `titulo_orig`, `sinopsis_orig` y `serie` **quítala** al leer/copiar: `'-30-` es `-30-`. `check` falla si queda en `titulo_es`/`sinopsis_es`.
- Si `titulo_es` queda igual a `titulo_orig`, `check --final` avisa: confírmalo con el usuario en el resumen (nombre propio o ya en español) y no lo dejes pasar en silencio.
- `publish` rechaza colas sin traducciones, `tvdb_id` duplicados y sobrescribir un `series/<slug>.csv` existente (`--overwrite` solo si el usuario lo pide).
- Una fila sin `tvdb_id` numérico no sirve al helper: avisa, no la rellenes.
- Nunca rellenes `titulo_es`/`sinopsis_es` con el texto original en inglés para «salir del paso».
- Si el título original es genérico («Episode 3») y no hay fuente, déjalo en blanco.
