#!/usr/bin/env python3
"""python3 -I scripts/test_peliculas.py  (sin red)"""
import contextlib
import csv
import importlib.util
import io
import json
import tempfile
import urllib.error
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("th", here / "traer_huecos.py")
th = importlib.util.module_from_spec(spec)
spec.loader.exec_module(th)
tr = th._traducir

# ── Traer ──
health = [
    {"Id": "AA-1", "Type": "Movie", "Name": "Uno", "Year": 1949, "Gaps": ["SinopsisNoEspanol", "SinPoster"]},
    {"Id": "a2", "Type": "Movie", "Name": "Solo póster", "Gaps": ["SinPoster"]},
    {"Id": "a3", "Type": "Series", "Name": "Serie", "Gaps": ["SinSinopsis"]},
    {"Id": "a4", "Type": "Movie", "Name": "Sin id", "Gaps": ["SinSinopsis"]},
    {"Id": "a5", "Type": "Movie", "Name": "En cola", "Gaps": ["SinSinopsis"]},
    {"Id": "a6", "Type": "Movie", "Name": "Vacía", "Gaps": ["SinSinopsis"]},
]
details = [
    {"Id": "aa1", "ProviderIds": {"Tmdb": "10"}, "Overview": "A duck cuts down a tree.", "OriginalTitle": "One"},
    {"Id": "a4", "ProviderIds": {"Imdb": "tt1"}},
    {"Id": "a5", "ProviderIds": {"Tmdb": "50"}},
    {"Id": "a6", "ProviderIds": {"Tmdb": "60"}},
]
movies = th.movie_gaps(health)
assert [m["Id"] for m in movies] == ["AA-1", "a4", "a5", "a6"]
rows, no_id, seen = th.build_movie_rows(movies, details, {"50"})
assert (no_id, seen) == (1, 1) and [r[2] for r in rows] == ["10", "60"], rows
assert rows[0] == ["Uno", "1949", "10", "https://www.themoviedb.org/movie/10", "", "", "One",
                   "A duck cuts down a tree.", "SinopsisNoEspanol; SinPoster"]


def tr_(lang, country, overview, title=""):
    return {"iso_639_1": lang, "iso_3166_1": country, "data": {"title": title, "overview": overview}}


def row(i):
    return ["P", "2000", i, "u", "", "", "", "", "SinSinopsis"]


def lookup(i):
    if i == "4":
        raise urllib.error.HTTPError("https://x/?api_key=SECRETA", 404, "SECRETA", {}, None)
    return {"1": [tr_("es", "ES", "Un pato tala un árbol en el bosque.")],
            "2": [tr_("es", "ES", "", "Pícaros"), tr_("es", "MX", "Un pato corta un árbol en el bosque.")],
            "3": [tr_("en", "US", "A duck cuts down a tree.")],
            "5": [tr_("es", "ES", "The duck cuts down a tree and takes it to his house.")]}[i]


keep, done, material, failed = th.verify_movies([row(i) for i in "12345"], lookup, pause=0)
assert done == 1 and [r[2] for r in keep] == ["2", "3", "4", "5"]
assert material["2"] == {"titulo": "Pícaros", "titulo_origen": "TMDB es-ES",
                         "sinopsis": "Un pato corta un árbol en el bosque.", "sinopsis_origen": "TMDB es-MX"}
assert all(r[4] == r[5] == "" for r in keep), "título y sinopsis nunca se precargan"
assert keep[1][7] == "A duck cuts down a tree."
assert failed == {"HTTP 404": 1} and keep[2][8].endswith("TMDB:HTTP 404") and "SECRETA" not in str(keep)
assert keep[3][8].endswith("es-ES en otro idioma")


cut, full = row("3"), row("3")
cut[7], full[7] = "A duck cuts down...", "Original completo."
keep, _, _, _ = th.verify_movies([cut, full], lookup, pause=0)
assert [r[7] for r in keep] == ["A duck cuts down a tree.", "Original completo."]


def reject(_):
    raise th._KeyRejected()


keep, _, _, failed = th.verify_movies([row("1"), row("2")], reject, pause=0)
assert len(keep) == 2 and failed == {"clave rechazada": 2}


# ── Validar y publicar ──
def run(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


OK = "Un pato tala un árbol y se lo lleva a casa."
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    tr.ROOT = root
    (root / "incoming").mkdir()
    (root / "incoming" / "tmdb_peliculas.json").write_text(json.dumps({"10": {"sinopsis": "El pato corta el árbol."}}), encoding="utf-8")
    # El mismo número en el material de TheTVDB no cuenta para películas.
    (root / "incoming" / "tmdb.json").write_text(json.dumps({"10": {"sinopsis": OK}}), encoding="utf-8")
    index = {"series": [{"slug": "s"}], "archived": [{"slug": "a"}], "pendiente": [{"slug": "p"}]}
    (root / "index.json").write_text(json.dumps(index), encoding="utf-8")
    p = root / "p.csv"

    def write(overview, title="", orig="A duck cuts down a tree.", tmdb="10"):
        th.write_csv(p, [["Uno", "1949", tmdb, "u", title, overview, "One", orig, "g"]], tr.MOVIE_HEAD)

    write(OK)
    assert run(tr.check, p, True) == (0, "1 filas, 0 errores, 0 avisos\n"), run(tr.check, p, True)
    assert run(tr.check, p, False)[0] == 0
    write(OK, title="Uno")
    code, text = run(tr.check, p, True)
    assert code == 0 and "título oficial" in text
    for bad, why in ((OK + " https://x.com", "enlace"), ("", "vacía"), ("a" * 1001, "1001"), ("El pato corta el árbol.", "copia"),
                     ("The duck cuts down a tree and takes it to his house.", "inglés"), ("A duck cuts down a tree.", "idéntica")):
        write(bad)
        code, text = run(tr.check, p, True)
        assert code == 1 and why in text, (why, text)
    write(OK, tmdb="x")
    assert run(tr.check, p, True)[0] == 1

    write(OK)
    assert run(tr.publish, p, "lote", "Películas", "5")[0] == 1, "--tvdb-id no vale para películas"
    assert run(tr.publish, p, "lote", "Películas", None)[0] == 0
    idx = json.loads((root / "index.json").read_text(encoding="utf-8"))
    assert {k: idx[k] for k in index} == index, "las colas de TheTVDB no cambian"
    assert idx["tmdb"] == [{"slug": "lote", "title": "Películas", "episodes": 1, "file": "tmdb/lote.csv"}]
    with open(root / "tmdb" / "lote.csv", encoding="utf-8", newline="") as f:
        assert list(csv.reader(f)) == [tr.MOVIE_FINAL, ["Uno", "1949", "10", "u", "", OK]]
    (root / "tmdb" / "archived").mkdir()
    (root / "tmdb" / "archived" / "v.csv").write_text("pelicula,anio,tmdb_id\nV,1950,77\n", encoding="utf-8")
    assert th.known_movie_ids(root) == {"10", "77"} and th.known_ids(root) == set()

print("OK")
