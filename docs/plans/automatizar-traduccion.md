# Automatizar el flujo Tidyfin → traducción → helper (A + B + aviso Telegram)

## Contexto
Hoy: botón «CSV para helper» en Tidyfin → se pasa el CSV a Claude → skill `traducir-tvdb` → push → helper en TheTVDB (revisión humana) → refresco en Jellyfin. Se quita la descarga manual del CSV y se avisa por Telegram. El guardado en TheTVDB sigue siendo manual (el helper nunca envía el formulario).

## Decisiones tomadas
- Aviso por Telegram lo envía el flujo del helper, no el plugin (elegido por el usuario).
- La clave de Jellyfin y el token del bot viven solo en variables de entorno locales; nunca en el repo ni en el plugin.
- Solo stdlib de Python (como `traducir_tvdb.py`).

## Criterios de aceptación
1. `scripts/traer_huecos.py` lee `JELLYFIN_URL` y `JELLYFIN_API_KEY` del entorno y pide `Tidyfin/Salud/Episodios?includeOverview=true[&sinceDays=N]`; sin esas variables sale con error claro y sin traceback.
2. Escribe un CSV con la misma cabecera exacta que el botón de Tidyfin (`serie,season_episode,tvdb_id,tvdb_url,titulo_es,sinopsis_es,titulo_orig,sinopsis_orig,huecos`), `_es` vacías, `_orig` detrás, BOM y escapado correctos.
3. Omite episodios sin `TvdbId` numérico (cuenta y avisa) y los ya presentes en `series/*.csv` o `archived/*.csv` por `tvdb_id` (idempotente: dos ejecuciones seguidas no repiten trabajo).
4. Test ejecutable (`scripts/test_traer_huecos.py`, sin red) con respuesta de API simulada: cabecera, omisión de sin-id, omisión de ya traducidos, escapado.
5. La skill `traducir-tvdb` añade el paso 0: si no se le pasa CSV, ejecuta `traer_huecos.py`; si no hay episodios nuevos, lo dice y termina.
6. `scripts/avisar_telegram.py "<mensaje>"` envía por Bot API usando `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`; sin variables, no falla el flujo (aviso por stderr). Nunca imprime el token.
7. La skill avisa por Telegram al terminar: N episodios traducidos, M en blanco, rama y si «falta push/revisión» (comparando con `git rev-list origin/<rama>..<rama>`).
8. La skill no hace `push` ni merge salvo confirmación del usuario en esa sesión (el aviso dice «pendiente de push», no lo ejecuta).
9. README documenta variables de entorno y el flujo en ≤ 15 líneas.
10. Prueba real con el Jellyfin del usuario: la lista traída coincide con el botón de Tidyfin (menos los ya traducidos).

## Fuera de alcance
Ejecución programada (C), cambios en el plugin, enviar nada a TheTVDB.
