#!/usr/bin/env python3
r"""Помощник релиза showtime: выполняет шаги из docs/dev/release-process.

Каждому шагу соответствует свой флаг; без флагов скрипт ничего не делает.
Каждый шаг идемпотентен: повторный запуск пропускает уже сделанное
(релиз по тегу переиспользуется, одноимённое вложение заменяется).

Шаги, которые общаются с gitflic (отправка тега, создание релиза, загрузка
артефактов, описание), идут через публичный REST-API ``api.gitflic.ru``;
клиент — ``scripts/gitflic_api.py``. Токен берётся из ``GITFLIC_TOKEN`` или
из файла ``~/.config/showtime/gitflic-token`` (права PROJECT_READ и
PROJECT_WRITE). Флаг ``--dry-run`` печатает план запросов, не обращаясь
к сервису.

Запуск:
    pipenv run python scripts/release.py --tag v0.0.2-alpha --list-releases
    pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
    pipenv run python scripts/release.py --tag v0.0.2-alpha --build
    pipenv run python scripts/release.py --tag v0.0.2-alpha \\
        --create-release --upload-artifacts --publish-release

Документация процесса: docs/dev/release-process/index-ru.md
"""

import argparse
import os
import platform
import subprocess
import sys
from pathlib import Path

if __package__:
    from scripts.gitflic_api import GitFlicError, ReleaseApi, file_sha256
else:  # запуск как scripts/release.py: каталог скрипта попадает в sys.path
    from gitflic_api import GitFlicError, ReleaseApi, file_sha256

PROJECT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_DIR / "dist"
REMOTE = "origin"
RELEASES_URL = "https://gitflic.ru/project/fract4lex/showtime/release"

# Проект на gitflic: owner/project; переопределяется переменной окружения.
PROJECT_SLUG_ENV = "GITFLIC_PROJECT"
DEFAULT_PROJECT_SLUG = "fract4lex/showtime"

# Токен: сначала окружение, затем файл вне репозитория (chmod 600).
TOKEN_ENV = "GITFLIC_TOKEN"
TOKEN_FILE = Path.home() / ".config" / "showtime" / "gitflic-token"

# Название релиза; ограничение GitFlic на длину — 40 символов.
# «v» остаётся только в имени тега (это git-идентификатор), в названии —
# версия продукта: Showtime 0.0.4-alpha.
RELEASE_TITLE_TEMPLATE = "Showtime {version}"

ARTIFACTS = {
    "linux": "showtime-{tag}.linux.x64.bin",
    "windows": "showtime-{tag}.windows.x64.exe",
}

PRERELEASE_MARKERS = ("-alpha", "-beta", "-rc")


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Запустить команду, показывая её пользователю."""
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=PROJECT_DIR, **kwargs)


def check_git_clean() -> None:
    """Шаг 1: рабочее дерево должно быть чистым."""
    status = run(["git", "status", "--porcelain"], capture_output=True, text=True)
    if status.stdout.strip():
        print("[release] ERROR: рабочее дерево не чистое — закоммитьте или уберите изменения:")
        for line in status.stdout.splitlines():
            print(f"    {line}")
        raise SystemExit(1)


def tag_exists(tag: str) -> bool:
    r = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
        cwd=PROJECT_DIR,
        capture_output=True,
    )
    return r.returncode == 0


def create_tag(tag: str) -> None:
    """Шаг 2: создать аннотированный тег (идемпотентно)."""
    if tag_exists(tag):
        print(f"[release] тег {tag} уже существует — пропуск")
        return
    check_git_clean()
    run(["git", "tag", "-a", tag, "-m", f"Release {tag}"], check=True)
    print(f"[release] тег {tag} создан")


def push_tag(tag: str) -> None:
    """Шаг 3: отправить тег в origin (идемпотентно)."""
    local = tag_exists(tag)
    remote = subprocess.run(
        ["git", "ls-remote", "--tags", REMOTE, tag],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
    )
    if remote.stdout.strip():
        print(f"[release] тег {tag} уже есть в {REMOTE} — пропуск")
        return
    if not local:
        print(f"[release] ERROR: локального тега {tag} нет — сначала --create-tag")
        raise SystemExit(1)
    run(["git", "push", REMOTE, tag], check=True)


def current_os() -> str:
    """ОС хоста: 'linux' | 'windows' (как в scripts/build.py)."""
    system = platform.system().lower()
    if system in ("linux", "windows"):
        return system
    raise SystemExit(f"[release] неподдерживаемая ОС хоста: {system}")


def artifact_path(tag: str, target: str) -> Path:
    """Путь артефакта по конвенции: build.py берёт версию из того же тега."""
    extension = ".exe" if target == "windows" else ".bin"
    return DIST_DIR / f"showtime-{tag.strip().lstrip('v')}.{target}.x64{extension}"


def check_build_on_tag(tag: str) -> None:
    """Собирать можно только коммит самого тега — иначе версия уедет.

    На коммите после тега ``git describe`` даёт ``<тег>-N-g<хеш>``: имя
    артефакта и ``--version`` разойдутся с релизом, поэтому проверяем, что
    HEAD стоит ровно на теге, ещё до запуска сборки.
    """
    if not tag_exists(tag):
        raise SystemExit(f"[release] ERROR: тега {tag} нет — сначала --create-tag")
    tag_commit = subprocess.run(
        ["git", "rev-list", "-n", "1", tag], cwd=PROJECT_DIR, capture_output=True, text=True
    )
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=PROJECT_DIR, capture_output=True, text=True
    )
    tag_sha = tag_commit.stdout.strip()
    head_sha = head.stdout.strip()
    if tag_commit.returncode != 0 or not tag_sha:
        raise SystemExit(f"[release] ERROR: не удалось прочитать коммит тега {tag}")
    if tag_sha != head_sha:
        raise SystemExit(
            f"[release] ERROR: HEAD ({head_sha[:7]}) не на теге {tag} "
            f"({tag_sha[:7]}); git describe: {version_on_tag(tag)}. "
            f"Собирать нужно коммит тега: git checkout {tag}"
        )
    print(f"[release] HEAD на теге {tag} ({tag_sha[:7]})")


def verify_artifact_version(tag: str, target: str) -> None:
    """Живая проба: собранный файл печатает версию тега.

    Запускается только артефакт хостовой платформы (кросс-артефакт другой
    ОС здесь не исполнить); для него версию гарантирует --expect-version
    на этапе сборки.
    """
    artifact = artifact_path(tag, target)
    if not artifact.exists():
        raise SystemExit(
            f"[release] ERROR: артефакт не найден: {artifact} — "
            f"сборка {target} не дала ожидаемое имя"
        )
    expected = f"Showtime {tag.strip().lstrip('v')}"
    if target != current_os():
        print(
            f"[release] {artifact.name}: кросс-артефакт — запуск пропущен, "
            f"версия зашита через --expect-version ({expected})"
        )
        return
    result = subprocess.run(
        [str(artifact), "--version"], cwd=PROJECT_DIR, capture_output=True, text=True, timeout=60
    )
    output = result.stdout.strip()
    if result.returncode != 0 or output != expected:
        raise SystemExit(
            f"[release] ERROR: {artifact.name} --version → {output!r} "
            f"(exit {result.returncode}), ожидалось {expected!r}"
        )
    print(f"[release] {artifact.name} --version → {output}")


def build(tag: str) -> None:
    """Шаги 4–5: собрать обе платформы и проверить версию артефактов.

    Сборка идёт с ``--expect-version <tag>``: scripts/build.py падает, если
    версия из git describe не равна тегу, — релиз не может уехать с чужим
    номером в имени файла или в ``--version``.
    """
    check_build_on_tag(tag)
    for target in ("linux", "windows"):
        run(
            [
                sys.executable,
                "scripts/build.py",
                "--target",
                target,
                "--expect-version",
                tag,
            ],
            check=True,
        )
        verify_artifact_version(tag, target)


def version_on_tag(tag: str) -> str:
    """Версия git describe на текущем коммите; проверить, что мы на теге."""
    r = subprocess.run(
        ["git", "describe", "--tags", "--match=v*", "--abbrev=7"],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
    )
    return r.stdout.strip()


def project_slug() -> tuple[str, str]:
    """Пара owner/project для API; GITFLIC_PROJECT переопределяет умолчание."""
    raw = os.environ.get(PROJECT_SLUG_ENV, DEFAULT_PROJECT_SLUG)
    owner, _, project = raw.partition("/")
    if not owner or not project:
        raise SystemExit(f"[release] ERROR: {PROJECT_SLUG_ENV} должен быть owner/project: {raw!r}")
    return owner, project


def load_token() -> str:
    """Токен API: переменная окружения, затем файл вне репозитория."""
    token = os.environ.get(TOKEN_ENV, "").strip()
    if token:
        return token
    if TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if token:
            return token
    raise SystemExit(
        f"[release] ERROR: нет токена GitFlic. Создайте его в профиле "
        f"(Настройки → API токены, права PROJECT_READ и PROJECT_WRITE), затем "
        f"положите в {TOKEN_FILE} (chmod 600) или в переменную {TOKEN_ENV}."
    )


def api_client() -> ReleaseApi:
    """Клиент API релизов для проекта из GITFLIC_PROJECT."""
    owner, project = project_slug()
    return ReleaseApi(owner, project, load_token())


def is_prerelease(tag: str) -> bool:
    """Признак предварительного релиза по суффиксу тега."""
    return any(marker in tag for marker in PRERELEASE_MARKERS)


def release_title(tag: str) -> str:
    """Название релиза: «Showtime <версия>», без ведущего «v» (он есть в теге)."""
    return RELEASE_TITLE_TEMPLATE.format(version=tag.strip().lstrip("v"))


def human_size(size: int) -> str:
    """Размер в человекочитаемом виде для таблицы вложений."""
    value = float(size)
    for unit in ("B", "KiB", "MiB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GiB"


def git_log_oneline(log_range: str) -> str:
    """Коммиты диапазона в формате ``--oneline``; пустая строка при ошибке."""
    result = subprocess.run(
        ["git", "log", log_range, "--oneline"], cwd=PROJECT_DIR, capture_output=True, text=True
    )
    return result.stdout.strip()


def changelog_for(tag: str) -> str:
    """Changelog релиза: коммиты от предыдущего тега до текущего."""
    prev = subprocess.run(
        ["git", "describe", "--tags", "--match=v*", "--abbrev=0", f"{tag}^"],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
    )
    prev_tag = prev.stdout.strip() if prev.returncode == 0 else ""
    log_range = f"{prev_tag}..{tag}" if prev_tag else tag
    return git_log_oneline(log_range) or "(нет коммитов в диапазоне)"


def release_description(tag: str, files: list[Path] | None = None) -> str:
    """Описание релиза: changelog и, если вложения уже есть, их хеши.

    Таблица файлов попадает в описание после загрузки: размер и sha256 —
    то, по чему потом сверяют скачанный артефакт.
    """
    parts = [f"# Release {tag}", "", "## Changelog", "", changelog_for(tag)]
    if files:
        rows = ["", "## Files", "", "| file | size | sha256 |", "| --- | --- | --- |"]
        for path in files:
            size = human_size(path.stat().st_size)
            rows.append(f"| {path.name} | {size} | {file_sha256(path)} |")
        parts.append("\n".join(rows))
    return "\n".join(parts) + "\n"


def collect_artifacts(tag: str) -> list[Path]:
    """Артефакты релиза по конвенции имён плюс LICENSE.

    Лицензия передаётся вместе с бинарником (GPL-3.0), поэтому входит в
    набор вложений. Имя артефакта берётся из dist/ строго по конвенции:
    файл с описанием коммита (``<тег>-N-g<хеш>``) не годится — такой
    релиз нельзя однозначно связать с тегом.
    """
    describe = version_on_tag(tag)
    if not tag_exists(tag):
        print(f"[release] WARNING: тега {tag} нет; git describe: {describe}")
    elif describe != tag:
        print(
            f"[release] WARNING: текущий коммит не на теге: describe = {describe}; "
            f"артефакты могут не совпасть с {tag}"
        )
    paths: list[Path] = []
    for target, pattern in ARTIFACTS.items():
        expected = DIST_DIR / pattern.format(tag=tag.strip().lstrip("v"))
        if expected.exists():
            print(f"[release] {target}: {expected.name} — имя по конвенции")
            paths.append(expected)
            continue
        candidates = sorted(DIST_DIR.glob(f"showtime-{tag.lstrip('v')}*.{target}.x64.*"))
        if candidates:
            found = candidates[-1]
            raise SystemExit(
                f"[release] ERROR: найден {found.name}, ожидалось {expected.name}; "
                f"переименуйте:\n    mv {found.relative_to(PROJECT_DIR)} "
                f"{expected.relative_to(PROJECT_DIR)}"
            )
        raise SystemExit(
            f"[release] ERROR: артефакт для {target} не найден в dist/ — сначала --build"
        )
    license_file = PROJECT_DIR / "LICENSE"
    if license_file.exists():
        paths.append(license_file)
    return paths


def find_release_or_exit(api: ReleaseApi, tag: str) -> dict:
    """Релиз по тегу; без него шагам вложений нечего делать."""
    release = api.find_by_tag(tag)
    if release is None:
        raise SystemExit(f"[release] ERROR: релиза по тегу {tag} нет — сначала --create-release")
    return release


def list_releases(tag: str | None = None) -> None:
    """Только чтение: список релизов проекта (проверка токена и доступа)."""
    api = api_client()
    releases = api.list_releases()
    if not releases:
        print("[release] релизов нет")
        return
    print("[release] tagName | title | preRelease | createdAt | uuid")
    for release in releases:
        names = [item.get("name") for item in (release.get("attachmentFiles") or [])]
        print(
            f"  {release.get('tagName')} | {release.get('title')} | "
            f"{release.get('preRelease')} | {release.get('createdAt')} | {release.get('id')}"
        )
        print(f"      вложения: {', '.join(names) if names else '—'}")
    if tag:
        found = api.find_by_tag(tag)
        state = f"есть ({found['id']})" if found else "релиза нет"
        print(f"[release] тег {tag}: {state}")


def create_release(tag: str, dry_run: bool = False) -> None:
    """Шаг 6a: создать релиз по тегу (идемпотентно; черновиков в API нет).

    Релиз создаётся сразу опубликованным, поэтому шаг запускают после
    сборки и проверки артефактов: видимого релиза без вложений не будет.
    Архив исходников прикрепляется тем же запросом.
    """
    title = release_title(tag)
    description = release_description(tag)
    if dry_run:
        print(
            f"[release] DRY-RUN: POST /release {{tagName: {tag!r}, title: {title!r}, "
            f"preRelease: {is_prerelease(tag)}, attachProjectArchive: True}}"
        )
        return
    api = api_client()
    existing = api.find_by_tag(tag)
    if existing:
        print(f"[release] релиз по тегу {tag} уже есть: {existing['id']} — пропуск")
        return
    release = api.create_release(
        tag=tag,
        title=title,
        description=description,
        pre_release=is_prerelease(tag),
        attach_archive=True,
    )
    print(f"[release] релиз создан: {release['id']} (тег {tag}, архив исходников приложен)")


def upload_artifacts(tag: str, dry_run: bool = False) -> None:
    """Шаг 6b: приложить артефакты и LICENSE, затем сверить хеши с сервером.

    Идемпотентность: одноимённое вложение сначала удаляется, поэтому
    повторный запуск заменяет файл, а не плодит копию. Совпадение sha256
    читается из ответа API — это проверка результата, а не кода ответа.
    """
    paths = collect_artifacts(tag)
    if dry_run:
        for path in paths:
            print(f"[release] DRY-RUN: POST /release/<uuid {tag}>/file ← {path.name}")
        return
    api = api_client()
    release = find_release_or_exit(api, tag)
    release_uuid = release["id"]
    attached = release.get("attachmentFiles") or []
    for path in paths:
        stale = [
            item["uuid"] for item in attached if item.get("name") == path.name and item.get("uuid")
        ]
        if stale:
            api.delete_files(release_uuid, stale)
            print(f"[release] {path.name}: прежнее вложение удалено (замена)")
        try:
            api.upload_file(release_uuid, path)
        except GitFlicError as error:
            if path.name == "LICENSE" and error.status == 415:
                print(
                    "[release] WARNING: LICENSE не принят по allowlist (HTTP 415) — "
                    "загрузите его через веб-интерфейс релиза"
                )
                continue
            raise
        print(f"[release] {path.name}: загружен ({human_size(path.stat().st_size)})")
    verify_uploads(api, release_uuid, paths)


def verify_uploads(api: ReleaseApi, release_uuid: str, paths: list[Path]) -> None:
    """Сверить вложения релиза с локальными файлами по имени, размеру и sha256."""
    fresh = api.get_release(release_uuid)
    attached = {item.get("name"): item for item in (fresh.get("attachmentFiles") or [])}
    problems: list[str] = []
    for path in paths:
        info = attached.get(path.name)
        if info is None:
            if path.name != "LICENSE":
                problems.append(f"{path.name}: нет во вложениях релиза")
            continue
        local_size = path.stat().st_size
        if int(info.get("size") or -1) != local_size:
            problems.append(f"{path.name}: размер на сервере {info.get('size')} != {local_size}")
            continue
        remote = str(info.get("hashSha256") or "").lower()
        local = file_sha256(path)
        if not remote:
            print(f"[release] {path.name}: API не отдал hashSha256 — сверен только размер")
        elif remote != local:
            problems.append(f"{path.name}: sha256 на сервере {remote} != локальный {local}")
        else:
            print(f"[release] {path.name}: на сервере {local_size} байт, sha256 совпал")
    if problems:
        raise SystemExit(
            "[release] ERROR: проверка вложений не прошла:\n    " + "\n    ".join(problems)
        )


def publish_release(tag: str, dry_run: bool = False) -> None:
    """Шаг 7: финальное описание с таблицей вложений.

    Отдельного состояния «черновик» у релиза нет: публикация — это запись
    описания с хешами после того, как файлы загружены и сверены.
    """
    paths = collect_artifacts(tag)
    description = release_description(tag, paths)
    draft_file = DIST_DIR / f"release-{tag}.md"
    DIST_DIR.mkdir(exist_ok=True)
    draft_file.write_text(description, encoding="utf-8")
    print(f"[release] описание релиза: {draft_file}")
    if dry_run:
        print(f"[release] DRY-RUN: PUT /release/<uuid {tag}> — описание с таблицей вложений")
        return
    api = api_client()
    release = find_release_or_exit(api, tag)
    updated = api.update_release(
        release["id"],
        title=release_title(tag),
        description=description,
        pre_release=is_prerelease(tag),
    )
    if (updated.get("description") or "").strip() != description.strip():
        raise SystemExit("[release] ERROR: описание на сервере не совпало с локальным")
    attached = updated.get("attachmentFiles") or []
    print(f"[release] релиз {tag} обновлён: {len(attached)} вложений")
    for item in attached:
        print(f"    {item.get('name')} — {human_size(int(item.get('size') or 0))}")
    print(f"[release] страница релизов: {RELEASES_URL}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--tag", required=True, help="тег релиза, например v0.0.2-alpha")
    ap.add_argument("--create-tag", action="store_true", help="шаг 2: создать тег")
    ap.add_argument("--push-tag", action="store_true", help="шаг 3: отправить тег в origin")
    ap.add_argument(
        "--build",
        action="store_true",
        help="шаги 4-5: собрать linux+windows (HEAD должен быть на теге)",
    )
    ap.add_argument(
        "--list-releases", action="store_true", help="только чтение: список релизов проекта"
    )
    ap.add_argument(
        "--create-release", action="store_true", help="шаг 6: создать релиз по тегу через API"
    )
    ap.add_argument(
        "--upload-artifacts",
        action="store_true",
        help="шаг 6: загрузить артефакты и LICENSE через API",
    )
    ap.add_argument(
        "--publish-release", action="store_true", help="шаг 7: записать описание с хешами вложений"
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="печатать план запросов, не обращаясь к API"
    )
    args = ap.parse_args()

    if not args.tag.startswith("v"):
        raise SystemExit(f"[release] тег должен начинаться с 'v': {args.tag}")

    try:
        dispatch(ap, args)
    except GitFlicError as error:
        hint = (
            " — проверьте токен и права PROJECT_READ/PROJECT_WRITE"
            if error.status in (401, 403)
            else ""
        )
        raise SystemExit(f"[release] ERROR: {error}{hint}") from error


def dispatch(ap: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Выполнить выбранные флаги по порядку шагов."""
    did = False
    if args.create_tag:
        did = True
        create_tag(args.tag)
    if args.push_tag:
        did = True
        push_tag(args.tag)
    if args.build:
        did = True
        build(args.tag)
    if args.list_releases:
        did = True
        list_releases(args.tag)
    if args.create_release:
        did = True
        create_release(args.tag, args.dry_run)
    if args.upload_artifacts:
        did = True
        upload_artifacts(args.tag, args.dry_run)
    if args.publish_release:
        did = True
        publish_release(args.tag, args.dry_run)
    if not did:
        ap.print_help()
        raise SystemExit("[release] не указан ни один шаг; смотрите --help")


if __name__ == "__main__":
    main()
