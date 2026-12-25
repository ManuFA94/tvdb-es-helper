#!/usr/bin/env python3
"""Trae de Tidyfin (Jellyfin) los episodios con hueco y genera el CSV que espera la skill traducir-tvdb.

Entorno o .env: JELLYFIN_URL (p. ej. http://host:8096) y JELLYFIN_API_KEY. Solo stdlib.
Con TMDB_API_KEY deja además en incoming/tmdb.json el título y la sinopsis en español que tenga TMDB.
Formato idéntico al botón «CSV para helper» de Tidyfin (_es vacías, _orig detrás).
"""
import argparse
import csv
import html as htmllib
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Por ruta: con `python3 -I` la carpeta del script no está en sys.path.
_spec = importlib.util.spec_from_file_location("traducir_tvdb", ROOT / "scripts" / "traducir_tvdb.py")
_traducir = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_traducir)
HEADER = ["serie", "season_episode", "tvdb_id", "tvdb_url", "titulo_es", "sinopsis_es",
          "titulo_orig", "sinopsis_orig", "huecos"]


def load_env(path=ROOT / ".env"):
    """Carga KEY=VALUE de .env sin pisar variables ya presentes en el entorno o en .env."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip().removeprefix("export "), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        os.environ.setdefault(k.strip(), v)


def pick(d, name):
    """Los campos llegan en PascalCase o camelCase según el serializador."""
    return d.get(name, d.get(name[:1].lower() + name[1:]))


def known_ids(root=ROOT):
    ids = set()
    for folder in ("series", "pendiente", "archived"):
        for f in (root / folder).glob("*.csv"):
            with open(f, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    ids.add((r.get("tvdb_id") or "").strip())
    return ids


def build_rows(items, known):
    """Devuelve (filas, sin_tvdb_id, ya_conocidos)."""
    rows, no_id, seen = [], 0, 0
    for it in items:
        tvdb = str(pick(it, "TvdbId") or "").strip()
        if not re.fullmatch(r"\d+", tvdb):
            no_id += 1
            continue
        if tvdb in known:
            seen += 1
            continue
        s, e = pick(it, "SeasonNumber"), pick(it, "EpisodeNumber")
        code = "S%02dE%02d" % (s, e) if isinstance(s, int) and isinstance(e, int) else "S??E??"
        if isinstance(e, int) and not isinstance(s, int):
            code = "S??E%02d" % e
        rows.append([pick(it, "SeriesName") or "", code, tvdb, "https://thetvdb.com/episodes/" + tvdb, "", "",
                     pick(it, "Name") or "", pick(it, "Overview") or "", "; ".join(pick(it, "Gaps") or [])])
    return rows, no_id, seen


_SPA = re.compile(r'data-language="spa"(?:\s+data-title="([^"]*)")?[^>]*>\s*<p>(.*?)</p>', re.S)


def parse_tvdb(page):
    """(titulo_es, sinopsis_es) de la traducción española de una página de episodio de TheTVDB; ("", "") si no hay."""
    if 'class="change_translation_text"' not in page:
        raise ValueError("no es una página de episodio de TheTVDB")
    m = _SPA.search(page)
    if not m:
        return "", ""
    return htmllib.unescape(m.group(1) or "").strip(), re.sub(r"\s+", " ", htmllib.unescape(m.group(2))).strip()


def tvdb_spanish(tvdb_id):
    req = urllib.request.Request("https://thetvdb.com/dereferrer/episode/" + tvdb_id,
                                 headers={"User-Agent": "Mozilla/5.0 (compatible; tvdb-es-helper)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return parse_tvdb(r.read().decode("utf-8", "replace"))


def filter_series(rows, name):
    """Filas cuya serie contiene `name` (sin distinguir mayúsculas ni signos)."""
    n = re.sub(r"\W+", "", name.lower())
    return [r for r in rows if n in re.sub(r"\W+", "", r[0].lower())]


def verify(rows, lookup, pause=1.2, limit=0):
    """Descarta las que TheTVDB ya tiene con sinopsis en español y precarga titulo_es cuando solo hay título.
    Devuelve (pendientes, ya_traducidas, no_verificadas). Si no se puede consultar, la fila se conserva."""
    keep, done, unknown = [], 0, 0
    for r in rows:
        if limit and len(keep) >= limit:
            break
        try:
            title, overview = lookup(r[2])
        except Exception:
            keep.append(r)
            unknown += 1
            continue
        finally:
            time.sleep(pause)
        if overview:
            done += 1
            continue
        if title:
            r[4] = title
            r[8] = (r[8] + "; " if r[8] else "") + "TVDB:solo-sinopsis"
        keep.append(r)
    return keep, done, unknown


_GENERIC = re.compile(r"(episodio|episode|cap[ií]tulo)\s*#?\d+", re.I)


class _KeyRejected(Exception):
    pass


def tmdb_get(path, key, **params):
    """JSON de la API v3. La clave va en la URL: no imprimir nunca la URL ni el texto de las excepciones."""
    url = "https://api.themoviedb.org/3" + path + "?" + urllib.parse.urlencode({**params, "api_key": key})
    for attempt in (1, 2):
        try:
            with urllib.request.build_opener(_NoRedirect).open(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise _KeyRejected() from None
            if e.code != 429 or attempt == 2:
                raise
            wait = e.headers.get("Retry-After", "")
            time.sleep(min(int(wait), 10) if wait.isdigit() else 2)


def _is_spanish(text):
    """El inglés muy corto no lo detecta looks_english: se exige además algún rasgo de español."""
    # LIMIT: una frase corta en español sin tildes ni artículos se descarta y se pasa a la siguiente fuente;
    # y al revés, un inglés corto con un nombre acentuado («Pokémon») cuela como español.
    words = set(re.findall(r"\w+", text.lower()))
    marked = re.search(r"[áéíóúñ¿¡]", text.lower()) or words & _traducir.ES_WORDS
    return bool(marked) and not _traducir.looks_english(text)


def pick_spanish(translations):
    """Elige título y sinopsis por separado, es-ES antes que es-MX. {} si no hay nada aprovechable."""
    es = {t.get("iso_3166_1"): t.get("data") or {} for t in translations if t.get("iso_639_1") == "es"}
    found = {}
    for country in ("ES", "MX"):
        data = es.get(country, {})
        title, overview = (data.get("name") or data.get("title") or "").strip(), (data.get("overview") or "").strip()
        if title and not _GENERIC.fullmatch(title) and "titulo" not in found:
            found.update(titulo=title, titulo_origen="TMDB es-" + country)
        if overview and _is_spanish(overview) and "sinopsis" not in found:
            found.update(sinopsis=overview, sinopsis_origen="TMDB es-" + country)
    return found


def tmdb_spanish(tvdb_id, key, get=tmdb_get):
    """Texto en español del episodio según TMDB; None si TMDB no conoce ese TVDB id."""
    eps = get("/find/" + tvdb_id, key, external_source="tvdb_id").get("tv_episode_results")
    if not eps:
        return None
    e = eps[0]
    path = "/tv/%d/season/%d/episode/%d/translations" % (e["show_id"], e["season_number"], e["episode_number"])
    return pick_spanish(get(path, key)["translations"])


def enrich(rows, lookup, pause=0.05):
    """Precarga titulo_es (solo es-ES y si está vacío) y devuelve (hallazgos por tvdb_id, {motivo: nº sin consultar}).
    Nunca escribe la sinopsis en la fila ni descarta filas."""
    found, failed, streak = {}, {}, 0
    for i, r in enumerate(rows):
        try:
            data = lookup(r[2])
        except _KeyRejected:
            failed["clave rechazada"] = len(rows) - i
            break
        except Exception as e:  # solo el tipo: el mensaje puede incluir la URL con la clave
            reason = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
            failed[reason] = failed.get(reason, 0) + 1
            streak += 1
            if streak == 3 and i + 1 < len(rows):
                failed["abandonado tras 3 fallos seguidos"] = len(rows) - i - 1
                break
            continue
        finally:
            time.sleep(pause)
        streak = 0
        if data is None:
            failed["no está en TMDB"] = failed.get("no está en TMDB", 0) + 1
            continue
        if data:
            found[r[2]] = data
        if data.get("titulo_origen") == "TMDB es-ES" and not r[4]:
            r[4] = data["titulo"]
    return found, failed


def save_json(path, found):
    """Acumula `found` en el JSON de `path`."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
    except (OSError, ValueError, AssertionError):
        data = {}
    data.update(found)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def add_tmdb(rows):
    """Consulta TMDB, acumula en incoming/tmdb.json y devuelve la frase para el resumen."""
    key = os.environ.get("TMDB_API_KEY")
    if not key:
        return f"; {len(rows)} sin consultar en TMDB (sin TMDB_API_KEY)"
    out = ROOT / "incoming" / "tmdb.json"
    found, failed = enrich(rows, lambda i: tmdb_spanish(i, key))
    save_json(out, found)
    text = f"; TMDB: {len(found)} con texto en español"
    if failed:
        text += ", sin dato: " + ", ".join(f"{n} {why}" for why, n in failed.items())
    return text


def read_rows(path):
    """Filas de un CSV con la cabecera de huecos.csv (el propio o el del botón de Tidyfin)."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        data = list(csv.reader(f))
    if not data or data[0] != HEADER or any(len(r) != len(HEADER) for r in data[1:]):
        raise ValueError("cabecera o columnas inesperadas")
    return data[1:]


def write_csv(path, rows, header=HEADER):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        w.writerow(header)
        w.writerows(rows)


def auth_headers(key):
    """Jellyfin 12 solo acepta este esquema; X-Emby-Token devuelve 401."""
    return {"Authorization": f'MediaBrowser Token="{key}"'}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # el token no debe viajar a otro destino


def jellyfin_get(url, key, path):
    req = urllib.request.Request(url.rstrip("/") + path, headers=auth_headers(key))
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=120) as r:
        return json.load(r)


def fetch(url, key, since):
    q = "includeOverview=true" + ("&sinceDays=%d" % since if since else "")
    return jellyfin_get(url, key, "/Tidyfin/Salud/Episodios?" + q)


_OVERVIEW_GAPS = {"SinopsisNoEspanol", "SinSinopsis"}


def _guid(value):
    return str(value or "").replace("-", "").lower()


def known_movie_ids(root=ROOT):
    """tmdb_id en cola o archivados. Aparte de known_ids: un mismo número es otra cosa en TheTVDB."""
    ids = set()
    for folder in ("tmdb", "tmdb/archived"):
        for f in (root / folder).glob("*.csv"):
            with open(f, encoding="utf-8-sig", newline="") as fh:
                ids.update((r.get("tmdb_id") or "").strip() for r in csv.DictReader(fh))
    return ids


def movie_gaps(items):
    """Películas de /Tidyfin/Salud con hueco de sinopsis."""
    return [it for it in items if pick(it, "Type") == "Movie" and _OVERVIEW_GAPS & set(pick(it, "Gaps") or [])]


def build_movie_rows(movies, details, known):
    """(filas, sin_tmdb_id, ya_conocidas). `details` son los Items de Jellyfin, con ProviderIds y Overview."""
    by_id = {_guid(pick(d, "Id")): d for d in details}
    rows, no_id, seen = [], 0, 0
    for it in movies:
        d = by_id.get(_guid(pick(it, "Id")), {})
        tmdb = str(pick(pick(d, "ProviderIds") or {}, "Tmdb") or "").strip()
        if not re.fullmatch(r"\d+", tmdb):
            no_id += 1
            continue
        if tmdb in known:
            seen += 1
            continue
        known = known | {tmdb}  # dos versiones de la misma película: una sola fila
        rows.append([pick(it, "Name") or "", str(pick(it, "Year") or ""), tmdb, "https://www.themoviedb.org/movie/" + tmdb,
                     "", "", pick(d, "OriginalTitle") or "", pick(d, "Overview") or "", "; ".join(pick(it, "Gaps") or [])])
    return rows, no_id, seen


def verify_movies(rows, lookup, pause=0.05):
    """Descarta las que TMDB ya tiene con sinopsis es-ES. Devuelve (pendientes, ya_traducidas, material, fallos).
    Si no se puede consultar, la fila se conserva y el motivo queda en `huecos`."""
    keep, done, material, failed = [], 0, {}, {}
    rejected = False
    for r in rows:
        why = "clave rechazada" if rejected else ""
        if not rejected:
            try:
                translations = lookup(r[2])
            except _KeyRejected:
                rejected, why = True, "clave rechazada"
            except Exception as e:  # solo el tipo: el mensaje puede incluir la URL con la clave
                why = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
            time.sleep(pause)
        if why:
            failed[why] = failed.get(why, 0) + 1
            r[8] += "; TMDB:" + why
            keep.append(r)
            continue
        found = pick_spanish(translations)
        if found.get("sinopsis_origen") == "TMDB es-ES":
            done += 1
            continue
        if found:
            material[r[2]] = found
        if any((t.get("iso_639_1"), t.get("iso_3166_1")) == ("es", "ES") and (t.get("data") or {}).get("overview") for t in translations):
            r[8] += "; TMDB:es-ES en otro idioma"
        if not r[7] or r[7].endswith(("...", "…")):  # vacía o recortada: mejor la inglesa completa de TMDB
            r[7] = next((t["data"]["overview"] for t in translations
                         if t.get("iso_639_1") == "en" and (t.get("data") or {}).get("overview")), r[7])
        keep.append(r)
    return keep, done, material, failed


def movies_main(a, url, key):
    data = jellyfin_get(url, key, "/Tidyfin/Salud?applyExclusions=true")
    movies = movie_gaps(pick(data, "Items") or [])
    details = []
    for i in range(0, len(movies), 50):
        ids = ",".join(_guid(pick(m, "Id")) for m in movies[i:i + 50])
        details += pick(jellyfin_get(url, key, "/Items?fields=ProviderIds,Overview,OriginalTitle&ids=" + ids), "Items") or []
    rows, no_id, seen = build_movie_rows(movies, details, known_movie_ids())
    extra = f"{seen} ya en cola o archivadas, {no_id} sin ID de TMDB"
    tmdb_key = os.environ.get("TMDB_API_KEY")
    if not tmdb_key:
        extra += f"; {len(rows)} sin consultar en TMDB (sin TMDB_API_KEY)"
    else:
        rows, done, material, failed = verify_movies(
            rows, lambda i: tmdb_get("/movie/" + i + "/translations", tmdb_key)["translations"])
        extra += f"; {done} ya con sinopsis es-ES en TMDB (refréscalas en Jellyfin)"
        if failed:
            extra += "; sin consultar: " + ", ".join(f"{n} {why}" for why, n in failed.items())
        save_json(ROOT / "incoming" / "tmdb_peliculas.json", material)
    if a.max and len(rows) > a.max:
        extra += f"; recortado a {a.max} de {len(rows)}"
        rows = rows[: a.max]
    if not rows:
        print(f"Ninguna película que traducir ({extra}).")
        return 0
    out = Path(a.out or ROOT / "incoming" / "peliculas.csv")
    write_csv(out, rows, _traducir.MOVIE_HEAD)
    print(f"{len(rows)} películas -> {out} ({extra}).")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="por defecto incoming/huecos.csv (con --enriquecer, el propio CSV, o <nombre>_pendientes.csv si se descartan filas)")
    ap.add_argument("--enriquecer", metavar="CSV", help="añade TMDB a un CSV ya exportado, sin consultar Jellyfin")
    ap.add_argument("--since-days", type=int, help="solo altas recientes; 0 = sin límite de fecha")
    ap.add_argument("--serie", help="solo series cuyo nombre contenga este texto")
    ap.add_argument("--max", type=int, default=0, help="tope de episodios en el CSV (0 = sin tope)")
    ap.add_argument("--verificar-tvdb", action="store_true",
                    help="consulta TheTVDB (1 petición por episodio) y descarta los que ya tienen sinopsis en español")
    ap.add_argument("--peliculas", action="store_true",
                    help="películas sin sinopsis en español, para TMDB (por defecto en incoming/peliculas.csv)")
    a = ap.parse_args()
    if a.peliculas and (a.enriquecer or a.serie or a.verificar_tvdb or a.since_days is not None):
        ap.error("--peliculas solo admite --max y --out")
    if a.enriquecer and (a.serie or a.max or a.since_days is not None):
        ap.error("--enriquecer no admite --serie, --max ni --since-days")
    a.since_days = 30 if a.since_days is None else a.since_days
    if a.since_days < 0 or a.max < 0:
        ap.error("--since-days y --max deben ser >= 0")
    load_env()
    if a.enriquecer:
        try:
            rows = read_rows(a.enriquecer)
        except (OSError, ValueError, csv.Error) as e:
            print(f"No se pudo leer el CSV: {type(e).__name__}.", file=sys.stderr)
            return 1
        extra, total = "", len(rows)
        if a.verificar_tvdb:
            rows, done, unknown = verify(rows, tvdb_spanish)
            extra = f", {done} ya traducidos en TheTVDB, {unknown} sin verificar"
        if not rows:
            print(f"Nada que traducir{extra}.")
            return 0
        extra += add_tmdb(rows)
        src = Path(a.enriquecer)
        # Si se han descartado filas, no pisar el CSV original.
        out = Path(a.out or (src if len(rows) == total else src.with_name(src.stem + "_pendientes.csv")))
        write_csv(out, rows)
        print(f"{len(rows)} episodios -> {out}{extra}.")
        return 0
    url, key = os.environ.get("JELLYFIN_URL"), os.environ.get("JELLYFIN_API_KEY")
    if not url or not key:
        print("Faltan JELLYFIN_URL y/o JELLYFIN_API_KEY en el entorno o en .env.", file=sys.stderr)
        return 2
    try:
        if a.peliculas:
            return movies_main(a, url, key)
        data = fetch(url, key, a.since_days)
    except urllib.error.HTTPError as e:
        print(f"Jellyfin respondió HTTP {e.code}.", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"No se pudo consultar Jellyfin: {type(e).__name__}.", file=sys.stderr)
        return 1
    rows, no_id, seen = build_rows(pick(data, "Items") or [], known_ids())
    if a.serie:
        rows = filter_series(rows, a.serie)
    extra = ""
    if a.verificar_tvdb and rows:
        print(f"Verificando {len(rows)} episodios en TheTVDB (~{len(rows) * 1.2 / 60:.1f} min)...", file=sys.stderr)
        rows, done, unknown = verify(rows, tvdb_spanish, limit=a.max)
        extra = f", {done} ya traducidos en TheTVDB, {unknown} sin verificar"
    if a.max and len(rows) > a.max:
        extra += f", recortado a {a.max} de {len(rows)}"
        rows = rows[: a.max]
    if not rows:
        print(f"Nada nuevo que traducir ({seen} ya conocidos, {no_id} sin TVDB id{extra}).")
        return 0
    extra += add_tmdb(rows)
    out = Path(a.out or ROOT / "incoming" / "huecos.csv")
    write_csv(out, rows)
    print(f"{len(rows)} episodios -> {out} ({seen} ya conocidos, {no_id} sin TVDB id omitidos{extra}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
