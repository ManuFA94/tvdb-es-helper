#!/usr/bin/env python3
"""Envía un mensaje por la Bot API de Telegram. Entorno o .env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID y, en supergrupos con temas, TELEGRAM_THREAD_ID (opcional). Solo stdlib.

Nunca falla el flujo (sale 0) ni imprime el token; sin variables avisa por stderr.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path=ROOT / ".env"):
    """Carga KEY=VALUE de .env sin pisar variables ya presentes en el entorno."""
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


def build_payload(chat, text, thread=None):
    """Cuerpo de sendMessage. thread (message_thread_id) debe ser un entero positivo; si no, ValueError."""
    body = {"chat_id": chat, "text": text[:4096]}
    if thread and thread.strip():
        if not thread.strip().isdigit() or int(thread) <= 0:
            raise ValueError("TELEGRAM_THREAD_ID debe ser un entero positivo")
        body["message_thread_id"] = int(thread)
    return body


def main():
    load_env()
    text = " ".join(sys.argv[1:]).strip() or ("" if sys.stdin.isatty() else sys.stdin.read().strip())
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram no configurado (TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID); aviso omitido.", file=sys.stderr)
        return 0
    if not text:
        print("Mensaje vacío; aviso omitido.", file=sys.stderr)
        return 0
    try:
        body = json.dumps(build_payload(chat, text, os.environ.get("TELEGRAM_THREAD_ID"))).encode()
    except ValueError as e:
        print(f"{e}; aviso omitido.", file=sys.stderr)
        return 0
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
        print("Aviso enviado por Telegram.")
    except Exception as e:  # sin e.url ni str(e): podrían incluir el token
        print(f"No se pudo enviar el aviso ({type(e).__name__}).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
