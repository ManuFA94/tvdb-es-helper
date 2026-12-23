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

# TMDB (sin red)
assert not th._traducir.looks_english("Rick y Morty viajan a otra dimensión a buscar comida.")
for short in ("Homer gets fired.", "Mabel learns something new about herself today."):
    assert th.pick_spanish([{"iso_639_1": "es", "iso_3166_1": "ES", "data": {"name": "", "overview": short}}]) == {}, short
tr = lambda c, n, o: {"iso_639_1": "es", "iso_3166_1": c, "data": {"name": n, "overview": o}}
english = "The trio follows the clue and finds that the killer is in the building"
assert th.pick_spanish([tr("MX", "Mx", "Sinopsis mx"), tr("ES", "Es", "Sinopsis es")]) == {
    "titulo": "Es", "titulo_origen": "TMDB es-ES", "sinopsis": "Sinopsis es", "sinopsis_origen": "TMDB es-ES"}
assert th.pick_spanish([tr("ES", "Episodio 3", ""), tr("MX", "Capítulo 3", english)]) == {}
assert th.pick_spanish([tr("ES", "Episode 3", english), tr("MX", "Real", "Texto")])["titulo_origen"] == "TMDB es-MX"

def fake_get(path, key, **kw):
    if path == "/find/1":
        return {"tv_episode_results": [{"show_id": 5, "season_number": 1, "episode_number": 2}]}
    if path.endswith("/translations"):
        assert path == "/tv/5/season/1/episode/2/translations", path
        return {"translations": [tr("ES", "Título", "Sinopsis")]}
    return {"tv_episode_results": []}
assert th.tmdb_spanish("1", "k", fake_get)["titulo"] == "Título" and th.tmdb_spanish("2", "k", fake_get) is None

def tl(i):
    if i == "9": raise OSError("https://api?api_key=SECRETO")
    if i == "401": raise th._KeyRejected()
    if i == "0": return None
    return {"titulo": "T" + i, "titulo_origen": "TMDB es-" + ("MX" if i == "2" else "ES"), "sinopsis": "S"}
data = [mk(i) for i in ("1", "2", "9", "0", "401", "3")]
data.insert(1, ["S", "S01E01", "4", "u", "De TVDB", "", "o", "t", ""])
found, failed = th.enrich(data, tl, pause=0)
assert [r[4] for r in data] == ["T1", "De TVDB", "", "", "", "", ""] and all(r[5] == "" for r in data), data
assert sorted(found) == ["1", "2", "4"] and failed == {"OSError": 1, "no está en TMDB": 1, "clave rechazada": 2}, (found, failed)
assert "SECRETO" not in str(failed)
_, failed = th.enrich([mk("9") for _ in range(5)], tl, pause=0)
assert failed == {"OSError": 3, "abandonado tras 3 fallos seguidos": 2}, failed
os.environ.pop("TMDB_API_KEY", None)
data = [mk("1")]
assert "sin TMDB_API_KEY" in th.add_tmdb(data) and data == [mk("1")]

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "c.csv"
    th.write_csv(p, [mk("1")])
    assert th.read_rows(p) == [mk("1")]
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    try:
        th.read_rows(p)
        raise SystemExit("read_rows debía rechazar la cabecera")
    except ValueError:
        pass
    # check --final rechaza la sinopsis copiada de TMDB
    tv = th._traducir
    tv.ROOT = Path(d)
    (Path(d) / "incoming").mkdir()
    (Path(d) / "incoming" / "tmdb.json").write_text('{"1": {"sinopsis": "Santi cambia, de representante."}}', encoding="utf-8")
    def final(text):
        row = mk("1")
        row[4], row[5] = "T", text
        th.write_csv(p, [row])
        return tv.check(p, True)
    assert final("santi cambia de representante") == 1 and final("Santi busca nuevo agente.") == 0
assert th._traducir.looks_english("A wolf uses a decoy to trap Daffy Duck.")

# --enriquecer: no pisa el CSV si se descartan filas y rechaza opciones de Jellyfin
import sys
th.load_env = lambda *a, **k: None
th.add_tmdb = lambda rows: ""
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "c.csv"
    th.write_csv(p, [mk("1"), mk("2")])
    original = p.read_bytes()
    th.verify = lambda rows, lookup: (rows[:1], 1, 0)
    sys.argv = ["x", "--enriquecer", str(p), "--verificar-tvdb"]
    assert th.main() == 0 and p.read_bytes() == original
    assert th.read_rows(Path(d) / "c_pendientes.csv") == [mk("1")]
    sys.argv = ["x", "--enriquecer", str(p), "--max", "1"]
    try:
        th.main()
        raise SystemExit("debía rechazar --max")
    except SystemExit as e:
        assert e.code == 2, e
print("OK traer_huecos")
