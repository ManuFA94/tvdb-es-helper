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
MAX_OVERVIEW = 1000  # mismo límite que MAX_OVERVIEW_LEN del userscript
EN_WORDS = {"the", "and", "with", "his", "her", "their", "after", "while", "when", "into", "from", "that", "this", "of", "to", "is", "are"}


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        return rd.fieldnames or [], list(rd)


def looks_english(text):
    words = re.findall(r"[a-zA-Z']+", text.lower())
    return len(words) >= 6 and sum(w in EN_WORDS for w in words) / len(words) > 0.18


def check(path, final):
    fields, rows = read(path)
    errors, warns = [], []
    # El helper usa la primera columna titulo_*/sinopsis_*: las _es deben ir antes que cualquier otra.
    if fields[: len(FINAL)] != FINAL:
        errors.append(f"cabecera inesperada: {fields}")
    elif not final and fields != HEAD:
        errors.append(f"cabecera esperada: {HEAD}")
    for i, r in enumerate(rows, start=2):
        who = f"fila {i} ({r.get('serie')} {r.get('season_episode')})"
        if not re.fullmatch(r"\d+", (r.get("tvdb_id") or "").strip()):
            errors.append(f"{who}: tvdb_id no numérico")
        title = (r.get("titulo_es") or "").strip()
        overview = (r.get("sinopsis_es") or "").strip()
        if final and not title:
            warns.append(f"{who}: titulo_es vacío")
        if final and not overview:
            warns.append(f"{who}: sinopsis_es vacía")
        if len(overview) > MAX_OVERVIEW:
            errors.append(f"{who}: sinopsis de {len(overview)} caracteres (máx. {MAX_OVERVIEW})")
        if overview and looks_english(overview):
            warns.append(f"{who}: la sinopsis parece estar en inglés")
        if not final and not (r.get("sinopsis_orig") or "").strip():
            warns.append(f"{who}: sin sinopsis original, hay que buscarla en español")
    print(f"{len(rows)} filas, {len(errors)} errores, {len(warns)} avisos")
    for m in errors:
        print("ERROR", m)
    for m in warns:
        print("AVISO", m)
    return 1 if errors else 0


def publish(path, slug, title, tvdb_id):
    if not re.fullmatch(r"[a-z0-9_]+", slug):
        print("ERROR slug: solo minúsculas, dígitos y _")
        return 1
    if check(path, True):
        return 1
    _, rows = read(path)
    out = ROOT / "series" / f"{slug}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(FINAL)
        for r in rows:
            w.writerow([r[c] for c in FINAL])
    idx_path = ROOT / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8"))
    idx["series"] = [s for s in idx.get("series", []) if s.get("slug") != slug]
    entry = {"slug": slug, "title": title}
    if tvdb_id:
        entry["tvdbId"] = int(tvdb_id)
    entry.update({"episodes": len(rows), "file": f"series/{slug}.csv"})
    idx["series"].append(entry)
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
    a = ap.parse_args()
    sys.exit(check(a.csv, a.final) if a.cmd == "check" else publish(a.csv, a.slug, a.title, a.tvdb_id))


main()
