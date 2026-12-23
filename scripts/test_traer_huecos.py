#!/usr/bin/env python3
"""python3 -I scripts/test_traer_huecos.py  (sin red)"""
import csv
import importlib.util
import io
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("th", here / "traer_huecos.py")
th = importlib.util.module_from_spec(spec)
spec.loader.exec_module(th)

items = [
    {"SeriesName": "Serie, \"A\"", "SeasonNumber": 2, "EpisodeNumber": 4, "TvdbId": "100", "Name": "Uno",
     "Overview": "Línea 1\nlínea 2, con \"comillas\"", "Gaps": ["SinopsisNoEspanol", "TituloIncompleto"]},
    {"SeriesName": "B", "SeasonNumber": 1, "EpisodeNumber": 1, "TvdbId": "", "Name": "SinId", "Gaps": ["SinTvdbId"]},
    {"seriesName": "C", "seasonNumber": 1, "episodeNumber": 2, "tvdbId": "200", "name": "Conocido", "gaps": ["SinSinopsis"]},
    {"SeriesName": "D", "SeasonNumber": None, "EpisodeNumber": 12, "TvdbId": "300", "Name": "Especial", "Gaps": ["SinSinopsis"]},
]
rows, no_id, seen = th.build_rows(items, {"200"})
assert (no_id, seen, len(rows)) == (1, 1, 2), (no_id, seen, len(rows))
assert rows[0][1] == "S02E04" and rows[1][1] == "S??E12", [r[1] for r in rows]
assert rows[0][4] == rows[0][5] == "" and rows[0][8] == "SinopsisNoEspanol; TituloIncompleto"

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "x.csv"
    th.write_csv(p, rows)
    raw = p.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "falta BOM"
    back = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    assert back[0] == th.HEADER and back[1][0] == 'Serie, "A"' and back[1][7] == rows[0][7], back[1]
    root = Path(d)
    (root / "series").mkdir(); (root / "archived").mkdir(); (root / "pendiente").mkdir()
    (root / "pendiente" / "c.csv").write_text("serie,season_episode,tvdb_id\nC,S01E01,333\n", encoding="utf-8")
    (root / "series" / "a.csv").write_text("serie,season_episode,tvdb_id\nA,S01E01,111\n", encoding="utf-8")
    (root / "archived" / "b.csv").write_text("serie,season_episode,tvdb_id\nB,S01E01,222\n", encoding="utf-8")
    assert th.known_ids(root) == {"111", "222", "333"}
# idempotencia: lo ya escrito en series/ no vuelve a salir
rows2, _, seen2 = th.build_rows(items, {"100", "200", "300"})
assert rows2 == [] and seen2 == 3
import os
with tempfile.TemporaryDirectory() as d:
    env = Path(d) / ".env"
    env.write_text('# c\nA_TEST=uno\nexport B_TEST="dos y tres"\nC_TEST=\'x\'\nD_TEST=ya\nsin igual\n', encoding="utf-8")
    os.environ["D_TEST"] = "entorno"
    th.load_env(env)
    assert (os.environ["A_TEST"], os.environ["B_TEST"], os.environ["C_TEST"], os.environ["D_TEST"]) == ("uno", "dos y tres", "x", "entorno")
    th.load_env(Path(d) / "noexiste")  # sin fichero: no falla
assert th.auth_headers("k") == {"Authorization": 'MediaBrowser Token="k"'}
page = '<div class="change_translation_text" data-language="eng" data-title="X"><p>English</p></div><div class="change_translation_text" data-language="spa" data-title="Qu&eacute; tal"   style="display:none"  >\n <p>Una   sinopsis\n&ntilde;and&uacute;.</p></div>'
assert th.parse_tvdb(page) == ("Qué tal", "Una sinopsis ñandú."), th.parse_tvdb(page)
assert th.parse_tvdb('<div class="change_translation_text" data-language="eng" data-title="X"><p>E</p></div>') == ("", "")
assert th.parse_tvdb('<div class="change_translation_text" data-language="spa" data-title="Solo"><p></p></div>') == ("Solo", "")
assert [r[0] for r in th.filter_series([["Hora de Aventuras"], ["Looney Tunes"]], "hora de aventuras")] == ["Hora de Aventuras"]
mk = lambda i: ["S", "S01E01", i, "u", "", "", "o", "t", "SinopsisNoEspanol"]
look = {"1": ("T", "S"), "2": ("Solo título", ""), "3": ("", "")}
def lk(i):
    if i == "9": raise OSError
    return look[i]
keep, done, unk = th.verify([mk("1"), mk("2"), mk("3"), mk("9")], lk, pause=0)
assert [r[2] for r in keep] == ["2", "3", "9"] and (done, unk) == (1, 1), (keep, done, unk)
assert keep[0][4] == "Solo título" and keep[0][8].endswith("TVDB:solo-sinopsis") and keep[1][4] == ""
try:
    th.parse_tvdb("<html>Just a moment...</html>")
    raise SystemExit("parse_tvdb debía fallar con una página de bloqueo")
except ValueError:
    pass
calls = []
def lk2(i): calls.append(i); return ("", "")
keep, _, _ = th.verify([mk(str(n)) for n in range(10)], lk2, pause=0, limit=3)
assert len(keep) == 3 and len(calls) == 3, (len(keep), len(calls))
print("OK traer_huecos")
