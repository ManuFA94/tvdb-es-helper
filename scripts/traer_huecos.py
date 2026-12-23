#!/usr/bin/env python3
"""Trae de Tidyfin (Jellyfin) los episodios con hueco y genera el CSV que espera la skill traducir-tvdb.

Entorno o .env: JELLYFIN_URL (p. ej. http://host:8096) y JELLYFIN_API_KEY. Solo stdlib.
Formato idéntico al botón «CSV para helper» de Tidyfin (_es vacías, _orig detrás).
"""
import argparse
import csv
import html as htmllib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        w.writerow(HEADER)
        w.writerows(rows)


def auth_headers(key):
    """Jellyfin 12 solo acepta este esquema; X-Emby-Token devuelve 401."""
    return {"Authorization": f'MediaBrowser Token="{key}"'}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # el token no debe viajar a otro destino


def fetch(url, key, since):
    q = "includeOverview=true" + ("&sinceDays=%d" % since if since else "")
    req = urllib.request.Request(url.rstrip("/") + "/Tidyfin/Salud/Episodios?" + q, headers=auth_headers(key))
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=120) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "incoming" / "huecos.csv"))
    ap.add_argument("--since-days", type=int, default=30, help="solo altas recientes; 0 = sin límite de fecha")
    ap.add_argument("--serie", help="solo series cuyo nombre contenga este texto")
    ap.add_argument("--max", type=int, default=0, help="tope de episodios en el CSV (0 = sin tope)")
    ap.add_argument("--verificar-tvdb", action="store_true",
                    help="consulta TheTVDB (1 petición por episodio) y descarta los que ya tienen sinopsis en español")
    a = ap.parse_args()
    if a.since_days < 0 or a.max < 0:
        ap.error("--since-days y --max deben ser >= 0")
    load_env()
    url, key = os.environ.get("JELLYFIN_URL"), os.environ.get("JELLYFIN_API_KEY")
    if not url or not key:
        print("Faltan JELLYFIN_URL y/o JELLYFIN_API_KEY en el entorno o en .env.", file=sys.stderr)
        return 2
    try:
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
    write_csv(Path(a.out), rows)
    print(f"{len(rows)} episodios -> {a.out} ({seen} ya conocidos, {no_id} sin TVDB id omitidos{extra}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
