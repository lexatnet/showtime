#!/usr/bin/env python3
"""Компиляция переводов: locale/<lang>/LC_MESSAGES/showtime.po -> .mo.

Чистый Python (без polib/msgfmt): парсер po-формата (msgid/msgstr,
многострочные и экранированные строки, комментарии) + запись MO-файла.
Хранить в git нужно только .po; .mo собирается этим скриптом.

Использование: python scripts/build-translations.py [--root locale]
Код возврата: 0 — ок (нет .po — тоже ок, нечего собирать), 1 — ошибка.
"""

import argparse
import os
import struct
import sys
from pathlib import Path

DOMAIN = "showtime"


def parse_po(text: str) -> dict[str, str]:
    """po-текст -> {msgid: msgstr} (без комментариев и заголовка-исключений)."""
    entries: dict[str, str] = {}
    buf_id: list[str] = []
    buf_str: list[str] = []
    active = None  # "id" | "str"

    def unquote(line: str) -> str:
        line = line.strip()
        if not (line.startswith('"') and line.endswith('"')):
            return ""
        body = line[1:-1]
        return (
            body.replace('\\"', '"')
            .replace("\\n", "\n")
            .replace("\\t", "\t")
            .replace("\\\\", "\\")
        )

    def flush() -> None:
        if buf_id and buf_str:
            entries["".join(buf_id)] = "".join(buf_str)
        buf_id.clear()
        buf_str.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("msgid "):
            flush()
            active = "id"
            buf_id.append(unquote(line[len("msgid "):]))
            continue
        if line.startswith("msgstr "):
            active = "str"
            buf_str.append(unquote(line[len("msgstr "):]))
            continue
        if line.startswith('"'):
            (buf_id if active == "id" else buf_str).append(unquote(line))
            continue
    flush()
    return entries


def build_mo(entries: dict[str, str]) -> bytes:
    """MO-файл (little-endian) из {msgid: msgstr} — формат gettext."""
    keys = sorted(entries)
    offsets: list[tuple[int, int, int, int]] = []
    ids_blob = b""
    strs_blob = b""
    for key in keys:
        value = entries[key]
        id_bytes = key.encode("utf-8")
        str_bytes = value.encode("utf-8")
        offsets.append(
            (len(ids_blob), len(id_bytes), len(strs_blob), len(str_bytes))
        )
        ids_blob += id_bytes + b"\x00"
        strs_blob += str_bytes + b"\x00"
    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids_blob)
    koffsets: list[int] = []
    voffsets: list[int] = []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    output = struct.pack("Iiiiiii", 0x950412DE, 0, len(keys), 7 * 4, 7 * 4 + len(keys) * 8, 0, 0)
    output += struct.pack(f"{len(koffsets)}i", *koffsets)
    output += struct.pack(f"{len(voffsets)}i", *voffsets)
    output += ids_blob
    output += strs_blob
    return output


def compile_locale(root: Path) -> list[Path]:
    """Скомпилировать все locale/<lang>/LC_MESSAGES/showtime.po; вернуть пути."""
    built: list[Path] = []
    for po_path in sorted(root.glob(f"*/LC_MESSAGES/{DOMAIN}.po")):
        entries = parse_po(po_path.read_text(encoding="utf-8"))
        if not entries:
            raise SystemExit(f"no entries in {po_path}")
        mo_path = po_path.with_suffix(".mo")
        mo_path.write_bytes(build_mo(entries))
        built.append(mo_path)
        print(f"built: {mo_path} ({len(entries)} entries)")
    return built


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        default=None,
        help="каталог locale (по умолчанию рядом со скриптом)",
    )
    args = parser.parse_args()
    root = Path(args.root) if args.root else Path(__file__).resolve().parent.parent / "locale"
    if not root.exists():
        print(f"{root}: нет каталога locale — нечего собирать")
        return 0
    compile_locale(root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
