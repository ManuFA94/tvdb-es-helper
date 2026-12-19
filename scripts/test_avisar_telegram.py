#!/usr/bin/env python3
"""python3 -I scripts/test_avisar_telegram.py  (sin red)"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("at", Path(__file__).resolve().parent / "avisar_telegram.py")
at = importlib.util.module_from_spec(spec)
spec.loader.exec_module(at)

assert at.build_payload("-100123", "hola") == {"chat_id": "-100123", "text": "hola"}
assert at.build_payload("-100123", "hola", "") == {"chat_id": "-100123", "text": "hola"}
assert at.build_payload("-100123", "hola", " 42 ")["message_thread_id"] == 42
assert len(at.build_payload("c", "x" * 5000)["text"]) == 4096
for bad in ("abc", "0", "-3", "4.5", "1;2"):
    try:
        at.build_payload("c", "t", bad)
    except ValueError:
        continue
    raise AssertionError(f"debió rechazar {bad!r}")
print("OK avisar_telegram")
