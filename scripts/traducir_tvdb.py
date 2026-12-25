#!/usr/bin/env python3
"""Validación y publicación de CSV de traducciones para tvdb_es_helper.user.js (solo stdlib)."""
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FINAL = ["serie", "season_episode", "tvdb_id", "tvdb_url", "titulo_es", "sinopsis_es"]
HEAD = FINAL + ["titulo_orig", "sinopsis_orig", "huecos"]
# Películas (TMDB): se reconocen por la cabecera.
MOVIE_FINAL = ["pelicula", "anio", "tmdb_id", "tmdb_url", "titulo_es", "sinopsis_es"]
MOVIE_HEAD = MOVIE_FINAL + HEAD[len(FINAL):]
MAX_OVERVIEW = 1000  # mismo límite que MAX_OVERVIEW_LEN del userscript
EN_WORDS = {"the", "and", "with", "his", "her", "their", "after", "while", "when", "into", "from", "that", "this", "of", "to", "is", "are",
            "an", "in", "on", "for", "by", "as", "at", "who", "whose", "has", "have", "be", "it", "its", "they", "he", "she", "but", "helps"}
ES_WORDS = {"el", "la", "los", "las", "un", "una", "y", "con", "de", "del", "que", "en", "se", "su", "sus", "por", "para", "al", "lo", "es"}


def u16len(s):
    return len(s.encode("utf-16-le")) // 2  # el helper mide con .length de JS (UTF-16)


def norm(s):
    return re.sub(r"\W+", " ", s.lower()).strip()


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        return rd.fieldnames or [], list(rd)


def looks_english(text):
    words = re.findall(r"[a-zA-Z']+", text.lower())
    if len(words) < 6:
        return False
    en = sum(w in EN_WORDS for w in words)
    es = sum(w in ES_WORDS for w in words)
    if not es:  # «a» también es española: solo cuenta como inglés si no hay ninguna palabra española
        en += words.count("a")
    return en > es and en / len(words) > 0.12


def tmdb_overviews(name="tmdb.json"):
    """{id: sinopsis en español que entregó TMDB}, escrito por traer_huecos.py."""
    path = ROOT / "incoming" / name
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {k: v.get("sinopsis") or "" for k, v in data.items()}
    except (ValueError, AttributeError):
        print(f"AVISO {path} ilegible: no se puede comprobar si hay sinopsis copiadas de TMDB")
        return {}


def check(path, final):
    fields, rows = read(path)
    errors, warns = [], []
    movies = "tmdb_id" in fields
    base, head, id_col = (MOVIE_FINAL, MOVIE_HEAD, "tmdb_id") if movies else (FINAL, HEAD, "tvdb_id")
    tmdb = tmdb_overviews("tmdb_peliculas.json" if movies else "tmdb.json") if final else {}
    # El helper usa la primera columna titulo_*/sinopsis_*: las _es deben ir antes que cualquier otra.
    if fields[: len(base)] != base:
        errors.append(f"cabecera inesperada: {fields}")
    elif not final and fields != head:
        errors.append(f"cabecera esperada: {head}")
    for i, r in enumerate(rows, start=2):
        who = f"fila {i} ({r.get(base[0])} {r.get(base[1])})"
        if not re.fullmatch(r"\d+", (r.get(id_col) or "").strip()):
            errors.append(f"{who}: {id_col} no numérico")
        title = (r.get("titulo_es") or "").strip()
        overview = (r.get("sinopsis_es") or "").strip()
        if movies and final and title:
            warns.append(f"{who}: lleva titulo_es (TMDB solo admite el título oficial en España: confirma la fuente)")
        if not movies and final and not title:
            warns.append(f"{who}: titulo_es vacío")
        if final and not overview:
            (errors if movies else warns).append(f"{who}: sinopsis_es vacía")
        if movies and re.search(r"https?://|www\.", overview, re.I):
            errors.append(f"{who}: la sinopsis lleva un enlace (TMDB no los admite)")
        if u16len(overview) > MAX_OVERVIEW:
            errors.append(f"{who}: sinopsis de {u16len(overview)} caracteres (máx. {MAX_OVERVIEW})")
        for col in ("titulo_es", "sinopsis_es"):
            if (r.get(col) or "").startswith("'") and (r.get(col) or "")[1:2] in ("=", "+", "-", "@"):
                errors.append(f"{who}: {col} empieza por comilla de defensa CSV (quítala)")
        orig_s, orig_t = (r.get("sinopsis_orig") or "").strip(), (r.get("titulo_orig") or "").strip()
        if overview and orig_s and norm(overview) == norm(orig_s):
            if movies or looks_english(overview):
                errors.append(f"{who}: sinopsis_es es idéntica a sinopsis_orig (sin traducir)")
            else:
                warns.append(f"{who}: sinopsis_es coincide con sinopsis_orig (ya estaba en español; confirma)")
        if final and title and orig_t and norm(title) == norm(orig_t):
            warns.append(f"{who}: titulo_es igual a titulo_orig (confirma que es nombre propio o ya español)")
        source = tmdb.get((r.get(id_col) or "").strip())
        if overview and source and norm(overview) == norm(source):
            errors.append(f"{who}: sinopsis_es es copia de la de TMDB (reescríbela)")
        if overview and looks_english(overview):
            (errors if movies and final else warns).append(f"{who}: la sinopsis parece estar en inglés")
        if not final and not (r.get("sinopsis_orig") or "").strip():
            warns.append(f"{who}: sin sinopsis original, hay que buscarla en español")
    print(f"{len(rows)} filas, {len(errors)} errores, {len(warns)} avisos")
    for m in errors:
        print("ERROR", m)
    for m in warns:
        print("AVISO", m)
    return 1 if errors else 0


def publish(path, slug, title, tvdb_id, overwrite=False):
    if not re.fullmatch(r"[a-z0-9_]+", slug):
        print("ERROR slug: solo minúsculas, dígitos y _")
        return 1
    if check(path, True):
        return 1
    fields, rows = read(path)
    movies = "tmdb_id" in fields
    if movies and tvdb_id:
        print("ERROR --tvdb-id no se usa con películas")
        return 1
    base, id_col, folder = (MOVIE_FINAL, "tmdb_id", "tmdb") if movies else (FINAL, "tvdb_id", "series")
    ids = [r[id_col].strip() for r in rows]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        print(f"ERROR {id_col} duplicados:", ", ".join(dup))
        return 1
    if not any((r["titulo_es"].strip() or r["sinopsis_es"].strip()) for r in rows):
        print("ERROR: ninguna fila tiene traducción; no se publica una cola vacía")
        return 1
    idx_path = ROOT / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8"))  # antes de escribir nada
    out = ROOT / folder / f"{slug}.csv"
    if out.exists() and not overwrite:
        print(f"ERROR {out.relative_to(ROOT)} ya existe; usa --overwrite para sustituirlo")
        return 1
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(base)
        for r in rows:
            w.writerow([re.sub(r"^'(?=[=+\-@])", "", r[c]) if c == base[0] else r[c] for c in base])
    idx[folder] = [s for s in idx.get(folder, []) if s.get("slug") != slug]
    entry = {"slug": slug, "title": title}
    if tvdb_id:
        entry["tvdbId"] = int(tvdb_id)
    entry.update({"episodes": len(rows), "file": f"{folder}/{slug}.csv"})
    idx[folder].append(entry)
    idx["updated"] = date.today().isoformat()
    idx_path.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {out.relative_to(ROOT)} ({len(rows)} filas) y actualizado index.json")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("csv")
    c.add_argument("--final", action="store_true")
    p = sub.add_parser("publish")
    p.add_argument("csv")
    p.add_argument("--slug", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--tvdb-id")
    p.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    sys.exit(check(a.csv, a.final) if a.cmd == "check" else publish(a.csv, a.slug, a.title, a.tvdb_id, a.overwrite))


if __name__ == "__main__":
    main()
