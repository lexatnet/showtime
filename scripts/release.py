#!/usr/bin/env python3
"""Помощник релиза showtime: автоматизирует шаги из docs/dev/release-process.

Каждому шагу соответствует свой флаг; без флагов скрипт ничего не делает.
Каждый шаг идемпотентен: повторный запуск пропускает уже сделанное.
Шаги, требующие веб-интерфейса хостинга (создание/публикация релиза,
вложение артефактов), скрипт выполняет как «подготовка + подсказка»:
печатает готовые данные и команды, но не делает сетевых запросов.

Запуск:
    pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
    pipenv run python scripts/release.py --tag v0.0.2-alpha --build
    pipenv run python scripts/release.py --tag v0.0.2-alpha \
        --create-release --upload-artifacts --publish-release

Документация процесса: docs/dev/release-process/index-ru.md
"""

import argparse
import platform
import subprocess
import sys
import webbrowser
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_DIR / "dist"
REMOTE = "origin"
RELEASES_URL = "https://gitflic.ru/project/fract4lex/showtime/release"

ARTIFACTS = {
    "linux": "showtime-{tag}.linux.x64.bin",
    "windows": "showtime-{tag}.windows.x64.exe",
}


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
    r = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                       cwd=PROJECT_DIR, capture_output=True)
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
    remote = subprocess.run(["git", "ls-remote", "--tags", REMOTE, tag],
                            cwd=PROJECT_DIR, capture_output=True, text=True)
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
    tag_commit = subprocess.run(["git", "rev-list", "-n", "1", tag],
                                cwd=PROJECT_DIR, capture_output=True, text=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"],
                          cwd=PROJECT_DIR, capture_output=True, text=True)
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
        print(f"[release] {artifact.name}: кросс-артефакт — запуск пропущен, "
              f"версия зашита через --expect-version ({expected})")
        return
    result = subprocess.run([str(artifact), "--version"], cwd=PROJECT_DIR,
                            capture_output=True, text=True, timeout=60)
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
        run([sys.executable, "scripts/build.py", "--target", target,
             "--expect-version", tag], check=True)
        verify_artifact_version(tag, target)


def version_on_tag(tag: str) -> str:
    """Версия git describe на текущем коммите; проверить, что мы на теге."""
    r = subprocess.run(["git", "describe", "--tags", "--match=v*", "--abbrev=7"],
                       cwd=PROJECT_DIR, capture_output=True, text=True)
    return r.stdout.strip()


def create_release(tag: str) -> None:
    """Шаг 6a: заготовка описания релиза + открыть страницу создания."""
    prev = subprocess.run(["git", "describe", "--tags", "--match=v*", "--abbrev=0",
                           f"{tag}^"], cwd=PROJECT_DIR, capture_output=True, text=True)
    prev_tag = prev.stdout.strip() if prev.returncode == 0 else None
    if prev_tag:
        log_range = f"{prev_tag}..{tag}"
    else:
        log_range = tag
    log = subprocess.run(["git", "log", log_range, "--oneline"],
                         cwd=PROJECT_DIR, capture_output=True, text=True)
    changelog = log.stdout.strip() or "(нет коммитов в диапазоне)"

    draft = f"# Release {tag}\n\n## Changelog\n\n{changelog}\n"
    draft_file = DIST_DIR / f"release-{tag}.md"
    DIST_DIR.mkdir(exist_ok=True)
    draft_file.write_text(draft)
    print(f"[release] заготовка описания: {draft_file}")
    print("----8<----")
    print(draft)
    print("----8<----")
    print(f"[release] создайте релиз по тегу {tag} и вставьте описание из файла")
    print(f"[release] страница релизов: {RELEASES_URL}")
    webbrowser.open(RELEASES_URL)


def upload_artifacts(tag: str) -> None:
    """Шаг 6b: найти артефакты, проверить имена по конвенции."""
    describe = version_on_tag(tag)
    if not tag_exists(tag):
        print(f"[release] WARNING: тега {tag} нет; git describe: {describe}")
    elif describe != tag:
        print(f"[release] WARNING: текущий коммит не на теге: describe = {describe}; "
              f"артефакты могут не совпасть с {tag}")
    ok = True
    for platform_, pattern in ARTIFACTS.items():
        exact = DIST_DIR / pattern.format(tag=tag.lstrip("v"))
        # build.py именует по describe: на теге это tag с 'v'; проверить оба варианта
        candidates = sorted(DIST_DIR.glob(f"showtime-{tag.lstrip('v')}*.{platform_}.x64.*")) \
            + sorted(DIST_DIR.glob(f"showtime-{tag}*.{platform_}.x64.*"))
        if exact.exists():
            print(f"[release] {platform_}: {exact} — имя по конвенции")
        elif candidates:
            print(f"[release] {platform_}: найден {candidates[-1].name}; "
                  f"переименуйте в {exact.name} для конвенции:")
            print(f"    mv {candidates[-1].relative_to(PROJECT_DIR)} "
                  f"{exact.relative_to(PROJECT_DIR)}")
            ok = False
        else:
            print(f"[release] ERROR: артефакт для {platform_} не найден в dist/ — сначала --build")
            ok = False
    if not ok:
        raise SystemExit(1)
    print(f"[release] вложите артефакты в релиз {tag} на {RELEASES_URL}")


def publish_release(tag: str) -> None:
    """Шаг 7: финальные проверки публикации (веб-интерфейс)."""
    print(f"[release] проверьте на {RELEASES_URL}:")
    print(f"  1. релиз {tag} существует и опубликован (не черновик);")
    print("  2. вложены оба артефакта:")
    for pattern in ARTIFACTS.values():
        print(f"       {pattern.format(tag=tag)}")
    print("  3. вложен LICENSE (GPL-3.0): лицензия передаётся вместе с бинарником;")
    print("  4. тег доступен в репозитории: git ls-remote --tags origin")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", required=True, help="тег релиза, например v0.0.2-alpha")
    ap.add_argument("--create-tag", action="store_true", help="шаг 2: создать тег")
    ap.add_argument("--push-tag", action="store_true", help="шаг 3: отправить тег в origin")
    ap.add_argument("--build", action="store_true",
                    help="шаги 4-5: собрать linux+windows (HEAD должен быть на теге)")
    ap.add_argument("--create-release", action="store_true",
                    help="шаг 6: заготовка описания релиза")
    ap.add_argument("--upload-artifacts", action="store_true",
                    help="шаг 6: проверить артефакты и напечатать вложение")
    ap.add_argument("--publish-release", action="store_true",
                    help="шаг 7: напомнить проверки публикации")
    args = ap.parse_args()

    if not args.tag.startswith("v"):
        raise SystemExit(f"[release] тег должен начинаться с 'v': {args.tag}")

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
    if args.create_release:
        did = True
        create_release(args.tag)
    if args.upload_artifacts:
        did = True
        upload_artifacts(args.tag)
    if args.publish_release:
        did = True
        publish_release(args.tag)
    if not did:
        ap.print_help()
        raise SystemExit("[release] не указан ни один шаг; смотрите --help")


if __name__ == "__main__":
    main()
