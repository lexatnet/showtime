#!/usr/bin/env python3
r"""Перенос метаданных showtime на отфильтрованную dedup-библиотеку.

Логика:
- метаданные: [{id: "<корень>\<rel>", tags: [...], rate: N}, ...] — id с путями
  другой ОС; первый компонент id — имя корневой папки библиотеки, при поиске в
  базе dedup он отбрасывается;
- путь нормализуется (\ -> /); относительный путь обязан быть в базе dedup
  (.dedup/index.db от нетронутой библиотеки);
- если файл есть в отфильтрованной библиотеке — метаданные переносятся на него
  как есть;
- если файл удалён (дубль): берётся его группа из базы dedup (exact или fuzzy),
  ищутся выжившие в отфильтрованной библиотеке члены группы;
  - выжил ровно один: rate исходной записи суммируется с его rate (несколько
    удалённых из одной группы складываются в него же), tags объединяются;
  - выжило 0 или >1: запись не переносится, путь печатается как UNRESOLVED.

Формат id в выходном файле сохраняется исходный: тот же корневой компонент и
разделители Windows.

Запуск:
  python3 scripts/migrate-metadata-to-filtered.py --db <index.db> --lib-root <библиотека>
  python3 scripts/migrate-metadata-to-filtered.py --in-place   # перезаписывает входной файл

Пути к базе dedup и библиотеке задаются аргументами --db/--lib-root
или переменными окружения SHOWTIME_DEDUP_DB/SHOWTIME_LIB_ROOT.
"""
import argparse
import json
import os
import pathlib
import sqlite3
import sys

DEFAULT_METADATA = (
    pathlib.Path(__file__).resolve().parent.parent / "showtime-metadata.json"
)
DEFAULT_DB = os.environ.get("SHOWTIME_DEDUP_DB")
DEFAULT_LIB = os.environ.get("SHOWTIME_LIB_ROOT")


def split_id(meta_id: str) -> tuple[str, str]:
    """Идентификатор -> (корневой компонент, относительный путь в библиотеке)."""
    rel = meta_id.replace("\\", "/")
    head, sep, tail = rel.partition("/")
    return (head, tail) if sep and tail else ("", rel)


def join_id(prefix: str, rel: str) -> str:
    """Относительный путь -> id в исходном формате (разделители Windows)."""
    win = rel.replace("/", "\\")
    return f"{prefix}\\{win}" if prefix else win


def load_lib(root: str) -> set:
    p = pathlib.Path(root)
    return {
        str(f.relative_to(p))
        for f in p.rglob("*")
        if f.is_file() and ".dedup" not in f.parts
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--metadata", default=str(DEFAULT_METADATA))
    ap.add_argument("--db", default=DEFAULT_DB,
                    help="база dedup (index.db); иначе SHOWTIME_DEDUP_DB")
    ap.add_argument("--lib-root", default=DEFAULT_LIB,
                    help="корень отфильтрованной библиотеки; иначе SHOWTIME_LIB_ROOT")
    ap.add_argument("--in-place", action="store_true",
                    help="перезаписать входной файл вместо записи *.new.json")
    args = ap.parse_args()

    if not args.db or not args.lib_root:
        ap.error("нужны --db и --lib-root (или переменные "
                 "SHOWTIME_DEDUP_DB и SHOWTIME_LIB_ROOT)")

    meta_path = pathlib.Path(args.metadata)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    con = sqlite3.connect(args.db)
    fid = {p: i for i, p in con.execute("SELECT id, path FROM files")}
    group_of = {f: g for f, g in con.execute(
        "SELECT file_id, group_id FROM group_files")}
    lib = load_lib(args.lib_root)

    # группа -> список путей членов, выживших в отфильтрованной библиотеке
    group_survivors: dict[int, list[str]] = {}

    def survivors(gid: int) -> list[str]:
        if gid not in group_survivors:
            paths = [p for (p,) in con.execute(
                "SELECT f.path FROM group_files gf JOIN files f ON f.id = gf.file_id "
                "WHERE gf.group_id = ?", (gid,))]
            group_survivors[gid] = [p for p in paths if p in lib]
        return group_survivors[gid]

    unresolved: list[str] = []
    merged: dict[str, dict] = {}  # survivor id -> {tags, rate}
    order: list[str] = []

    for entry in meta:
        prefix, rel = split_id(entry["id"])
        if rel not in fid:
            unresolved.append(f"{entry['id']} (нет в базе dedup)")
            continue
        if rel in lib:
            sid = entry["id"]  # файл выжил, id не меняется
        else:
            gid = group_of.get(fid[rel])
            if gid is None:
                unresolved.append(f"{entry['id']} (удалён, вне групп dedup)")
                continue
            surv = survivors(gid)
            if len(surv) != 1:
                unresolved.append(
                    f"{entry['id']} (выживших в группе {gid}: {len(surv)}: {surv})")
                continue
            sid = join_id(prefix, surv[0])
        if sid not in merged:
            merged[sid] = {"id": sid, "tags": list(entry.get("tags") or []),
                           "rate": 0}
            order.append(sid)
        m = merged[sid]
        m["rate"] += entry["rate"]
        for t in entry.get("tags") or []:
            if t not in m["tags"]:
                m["tags"].append(t)

    out = [merged[sid] for sid in order]
    target = meta_path if args.in_place else meta_path.with_suffix(".new.json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2),
                      encoding="utf-8")

    print(f"исходных записей: {len(meta)}")
    print(f"перенесено в {target.name}: {len(out)}")
    # сводка: записи, чей rate получен суммированием (несколько источников)
    src_counts = {}
    for entry in meta:
        prefix, rel = split_id(entry["id"])
        if rel in lib:
            sid = entry["id"]
        else:
            gid = group_of.get(fid.get(rel, -1))
            surv = survivors(gid) if gid is not None else []
            sid = join_id(prefix, surv[0]) if len(surv) == 1 else None
        if sid is not None:
            src_counts[sid] = src_counts.get(sid, 0) + 1
    print("записей с суммированием rate (>1 источника):",
          sum(1 for c in src_counts.values() if c > 1))
    if unresolved:
        print("UNRESOLVED:")
        for u in unresolved:
            print("  ", u)
    return 1 if unresolved else 0


if __name__ == "__main__":
    sys.exit(main())
