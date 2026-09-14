#!/usr/bin/env python3
"""Аудит en-страниц: объём, маркер заглушки, объём ru-оригинала для сравнения."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "docs"
for en in sorted(root.rglob("index-en.md")):
    if "_tpl" in en.parts:
        continue
    ru = en.parent / "index-ru.md"
    en_lines = len(en.read_text().splitlines())
    ru_lines = len(ru.read_text().splitlines()) if ru.exists() else -1
    stub = "stub" if "not yet translated" in en.read_text().lower() else "FULL"
    print(f"{en_lines:5d} /{ru_lines:5d} {stub:5s} {en.relative_to(root.parent)}")
