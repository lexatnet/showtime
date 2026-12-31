#!/usr/bin/env python3
r"""Помощник релиза showtime: выполняет шаги из docs/dev/release-process.

Каждому шагу соответствует свой флаг; без флагов скрипт ничего не делает.
Каждый шаг идемпотентен: повторный запуск пропускает уже сделанное
(релиз по тегу переиспользуется, одноимённое вложение заменяется).

Шаги, которые общаются с gitflic (отправка тега, создание релиза, загрузка
артефактов, описание), идут через публичный REST-API ``api.gitflic.ru``;
клиент — ``scripts/gitflic_api.py``. Токен берётся из ``GITFLIC_TOKEN`` или
из файла ``~/.config/showtime/gitflic-token``; права — PROJECT_READ,
PROJECT_WRITE (создание релиза) и PROJECT_EDIT (правка и вложения);
без PROJECT_WRITE создание отдаёт 403.
Флаг ``--dry-run`` печатает план запросов, не обращаясь к сервису.

Запуск:
    pipenv run python scripts/release.py --tag v0.0.2-alpha --list-releases
    pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
    pipenv run python scripts/release.py --tag v0.0.2-alpha --build
    pipenv run python scripts/release.py --tag v0.0.2-alpha --sign-artifacts
    pipenv run python scripts/release.py --tag v0.0.2-alpha \\
        --create-release --upload-artifacts --publish-release

Документация процесса: docs/dev/release-process/index-ru.md
"""

import argparse
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from html import escape
from pathlib import Path

if __package__:
    from scripts.gitflic_api import GitFlicError, ReleaseApi, file_sha256
    from scripts.github_api import GitHubApi, asset_matches
else:  # запуск как scripts/release.py: каталог скрипта попадает в sys.path
    from gitflic_api import GitFlicError, ReleaseApi, file_sha256
    from github_api import GitHubApi, asset_matches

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

# Зеркало на GitHub: GitFlic — основной канал, GitHub получает те же файлы.
GITHUB_REPO_ENV = "GITHUB_REPO"
DEFAULT_GITHUB_REPO = "lexatnet/showtime"
GITHUB_TOKEN_ENV = "GITHUB_TOKEN"
GITHUB_TOKEN_FILE = Path.home() / ".config" / "showtime" / "github-token"

# Название релиза; ограничение GitFlic на длину — 40 символов.
# «v» остаётся только в имени тега (это git-идентификатор), в названии —
# версия продукта: Showtime 0.0.4-alpha.
RELEASE_TITLE_TEMPLATE = "Showtime {version}"

ARTIFACTS = {
    "linux": "showtime-{tag}.linux.x64.bin",
    "windows": "showtime-{tag}.windows.x64.exe",
}

PRERELEASE_MARKERS = ("-alpha", "-beta", "-rc")

# Живая проба артефакта: имя компонента в минимальном конфиге и сколько
# секунд ждать старта (onefile распаковывается несколько секунд).
SMOKE_COMPONENT = "release-smoke"
ARTIFACT_START_TIMEOUT = 90

# Подпись релиза: detached-подпись GPG манифеста sha256. Ключ — личный ключ
# владельца (SHOWTIME_GPG_KEY, иначе ключ gpg по умолчанию). Сама подпись
# публикуется текстом в описании релиза: REST-API GitFlic отвергает текстовые
# вложения по allowlist типов (HTTP 415), а GitHub принимает их как ассеты.
GPG_KEY_ENV = "SHOWTIME_GPG_KEY"
SHA256SUMS_NAME = "SHA256SUMS"
SHA256SUMS_SIGNATURE_NAME = "SHA256SUMS.asc"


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


def smoke_config(path: Path) -> Path:
    """Минимальный конфиг для живой пробы артефакта.

    Один компонент-логгер: этого достаточно, чтобы приложение прошло через
    реестр компонентов (`import_module` по строковой ссылке) — именно там
    ломалась упаковка v0.0.5/v0.0.6 (ModuleNotFoundError на старте), хотя
    `--version` и `--help` работали.
    """
    payload = {
        "components": [{"type": "monitor_logger", "name": SMOKE_COMPONENT}],
        "connections": [],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def verify_artifact_starts(tag: str, target: str) -> None:
    """Живая проба: собранный файл стартует с конфигом и создаёт компонент.

    Проверяется результат, а не код ответа: без пакетов компонентов старт
    падает трассировкой, поэтому ловим строку `component <имя> created`
    и запрещаем `ModuleNotFoundError`. Полный старт приложения бесконечен —
    процесс гасится по таймауту, поэтому убивается вся группа: onefile-
    бутлоадер держит дочерний процесс.
    """
    artifact = artifact_path(tag, target)
    if target != current_os():
        print(f"[release] {artifact.name}: кросс-артефакт — старт проверяется на своей ОС")
        return
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    with tempfile.TemporaryDirectory() as tmp:
        config = smoke_config(Path(tmp) / "smoke-config.json")
        process = subprocess.Popen(
            [
                str(artifact),
                "--config",
                str(config),
                "--log",
                "info",
                "--allow-code",
            ],
            cwd=PROJECT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            start_new_session=True,
        )
        try:
            output, _ = process.communicate(timeout=ARTIFACT_START_TIMEOUT)
        except subprocess.TimeoutExpired:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            output, _ = process.communicate()
    expected = f"component {SMOKE_COMPONENT} created"
    if "ModuleNotFoundError" in output or expected not in output:
        tail = "\n".join(output.strip().splitlines()[-25:])
        raise SystemExit(
            f"[release] ERROR: {artifact.name} не стартует с конфигом "
            f"(ожидалось {expected!r}):\n{tail}"
        )
    print(f"[release] {artifact.name}: старт с конфигом — компонент {SMOKE_COMPONENT} создан")


def build(tag: str) -> None:
    """Шаги 4–5: собрать обе платформы и проверить артефакты.

    Сборка идёт с ``--expect-version <tag>``: scripts/build.py падает, если
    версия из git describe не равна тегу, — релиз не может уехать с чужим
    номером в имени файла или в ``--version``. Хостовый артефакт
    дополнительно запускается с конфигом (см. ``verify_artifact_starts``).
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
        verify_artifact_starts(tag, target)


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


# Порядок групп в описании: значимое для пользователя раньше служебного.
CHANGE_GROUPS = ("feat", "fix", "perf", "refactor", "docs", "build", "ci", "test", "chore")


def changelog_entries(tag: str) -> list[tuple[str, str]]:
    """Пары (сокращённый хеш, тема коммита) от предыдущего тега до текущего."""
    entries: list[tuple[str, str]] = []
    for line in changelog_for(tag).splitlines():
        head, _, rest = line.partition(" ")
        if rest and len(head) >= 7 and all(char in "0123456789abcdef" for char in head):
            entries.append((head[:7], rest.strip()))
        elif line.strip():
            entries.append(("", line.strip()))
    return entries


def split_change_type(subject: str) -> tuple[str, str]:
    """Разделить тему Conventional Commits на тип и собственно описание.

    ``feat(ui): форма`` -> ``("feat", "форма")``; тема без типа уходит
    в группу «other» целиком.
    """
    head, sep, rest = subject.partition(":")
    if not sep or not head or len(head) > 24:
        return "other", subject
    base = head.split("(", 1)[0].strip()
    if not base or not base.replace("-", "").isalnum():
        return "other", subject
    scope = head[len(base) :].strip() if head.startswith(base) else ""
    text = f"{scope} {rest.strip()}".strip() if scope else rest.strip()
    return base, text


def grouped_changes(tag: str) -> dict[str, list[tuple[str, str]]]:
    """Коммиты релиза, разложенные по типам в порядке CHANGE_GROUPS."""
    groups: dict[str, list[tuple[str, str]]] = {}
    for short_hash, subject in changelog_entries(tag):
        change_type, text = split_change_type(subject)
        groups.setdefault(change_type, []).append((short_hash, text))
    order = {name: index for index, name in enumerate(CHANGE_GROUPS)}
    return dict(sorted(groups.items(), key=lambda item: order.get(item[0], len(order))))


def release_description(tag: str, files: list[Path] | None = None) -> str:
    """Описание релиза в HTML: changelog по типам изменений и таблица файлов.

    HTML, а не markdown: поле описания — rich-text редактор GitFlic, он
    хранит разметку сам и в обычном тексте схлопывает переводы строк
    (проверено: markdown-описание предыдущего релиза лежит в виде кода
    в ```plaintext, а более раннее — с экранированными решётками).
    Таблица файлов появляется после загрузки: размер и sha256 — то, по чему
    потом сверяют скачанный артефакт.
    """
    parts = [f"<h2>Release {escape(tag)}</h2>"]
    groups = grouped_changes(tag)
    if not groups:
        parts.append("<p>Нет коммитов в диапазоне.</p>")
    for change_type, entries in groups.items():
        title = change_type if change_type != "other" else "other"
        parts.append(f"<h3>{escape(title)}</h3>")
        parts.append("<ul>")
        for short_hash, text in entries:
            hash_part = f"<code>{escape(short_hash)}</code> " if short_hash else ""
            parts.append(f"<li>{hash_part}{escape(text)}</li>")
        parts.append("</ul>")
    if files:
        parts.append("<h3>Files</h3>")
        parts.append("<table><thead><tr><th>file</th><th>size</th><th>sha256</th></tr>")
        parts.append("<tbody>")
        for path in files:
            size = human_size(path.stat().st_size)
            parts.append(
                f"<tr><td>{escape(path.name)}</td><td>{size}</td>"
                f"<td><code>{file_sha256(path)}</code></td></tr>"
            )
        parts.append("</tbody></table>")
    signed = signature_section()
    if signed:
        parts.append(signed)
    return "\n".join(parts) + "\n"


def apply_archiving(paths: list[Path]) -> list[Path]:
    """Заменить PE-исполняемые их zip-поставками (REST-API их не принимает)."""
    return [archive_executable(path) if is_pe_executable(path) else path for path in paths]


def collect_artifacts(tag: str, archive_rejected: bool = False) -> list[Path]:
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
    if archive_rejected:
        paths = apply_archiving(paths)
    return paths


def is_pe_executable(path: Path) -> bool:
    """PE-исполняемый ли файл (первые два байта ``MZ``)."""
    with path.open("rb") as stream:
        return stream.read(2) == b"MZ"


def gpg_binary() -> str:
    """Путь к gpg; без него подпись релиза невозможна."""
    gpg = shutil.which("gpg")
    if gpg is None:
        raise SystemExit(
            "[release] ERROR: gpg не найден — подпись релиза без него не сделать "
            "(Debian/Ubuntu: sudo apt install gnupg)."
        )
    return gpg


def display_path(path: Path) -> str:
    """Путь для печати: относительно корня проекта, если он внутри него."""
    try:
        return str(path.relative_to(PROJECT_DIR))
    except ValueError:
        return str(path)


def sha256sums_path() -> Path:
    """Манифест sha256 артефактов (формат ``sha256sum -c``)."""
    return DIST_DIR / SHA256SUMS_NAME


def sha256sums_signature_path() -> Path:
    """Detached-подпись манифеста (ASCII armor)."""
    return DIST_DIR / SHA256SUMS_SIGNATURE_NAME


def write_sha256sums(paths: list[Path]) -> Path:
    """Записать манифест sha256: по строке ``<хеш>  <имя>``, порядок по имени.

    Формат совпадает с выводом ``sha256sum``, поэтому проверка — штатная:
    ``sha256sum -c SHA256SUMS`` в каталоге со скачанными файлами.
    """
    target = sha256sums_path()
    lines = [f"{file_sha256(path)}  {path.name}" for path in sorted(paths, key=lambda p: p.name)]
    target.parent.mkdir(exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def verify_signature(manifest: Path, signature: Path) -> str:
    """Проверить detached-подпись и вернуть fingerprint подписавшего.

    Проверяется результат, а не код ответа: gpg возвращает ненулевой код,
    если подпись не сходится или ключ неизвестен, — оба случая ошибка.
    """
    result = subprocess.run(
        [gpg_binary(), "--status-fd", "1", "--verify", str(signature), str(manifest)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"[release] ERROR: подпись {signature.name} не сходится:\n{result.stderr.strip()}"
        )
    fingerprint = ""
    for line in result.stdout.splitlines():
        fields = line.split()
        if fields[:2] == ["[GNUPG:]", "VALIDSIG"] and len(fields) > 2:
            fingerprint = fields[2]
    return fingerprint


def sign_artifacts(tag: str, dry_run: bool = False, archive_rejected: bool = False) -> None:
    """Шаг 6a: подписать манифест sha256 detached-подписью GPG.

    Подписывается манифест, а не каждый файл: одна короткая подпись
    покрывает все вложения, и её можно опубликовать текстом в описании
    релиза (REST-API GitFlic текстовые вложения не принимает).
    """
    paths = collect_artifacts(tag, archive_rejected)
    manifest = write_sha256sums(paths)
    print(f"[release] манифест: {display_path(manifest)} ({len(paths)} файлов)")
    signature = sha256sums_signature_path()
    command = [gpg_binary(), "--yes", "--armor", "--detach-sign", "--output", str(signature)]
    key = os.environ.get(GPG_KEY_ENV, "").strip()
    if key:
        command += ["--local-user", key]
    command.append(str(manifest))
    if dry_run:
        print(f"[release] DRY-RUN: {' '.join(command)}")
        return
    result = run(command, check=False)
    if result.returncode != 0:
        raise SystemExit(
            f"[release] ERROR: gpg не подписал манифест (код {result.returncode}). "
            f"Проверьте ключ {GPG_KEY_ENV or '(по умолчанию)'}: он должен быть "
            f"секретным, а разблокировка — доступна в терминале (pinentry)."
        )
    fingerprint = verify_signature(manifest, signature)
    key_note = f"ключ {fingerprint}" if fingerprint else "ключ не определён"
    print(f"[release] подпись: {signature.name} ({key_note})")


def signature_assets() -> list[Path]:
    """Манифест и подпись, если они подготовлены (для GitHub-зеркала)."""
    assets = [path for path in (sha256sums_path(), sha256sums_signature_path()) if path.exists()]
    return assets


def signature_section() -> str:
    """HTML-блок описания релиза: манифест, подпись и инструкция проверки.

    Текст, а не вложение: сервер GitFlic отвергает текстовые файлы по
    allowlist типов, поэтому подпись едет в описании, а на GitHub — ещё и
    отдельными ассетами.
    """
    manifest = sha256sums_path()
    signature = sha256sums_signature_path()
    if not manifest.exists() or not signature.exists():
        return ""
    fingerprint = verify_signature(manifest, signature)
    key_line = (
        f"<p>Key fingerprint: <code>{escape(fingerprint)}</code></p>"
        if fingerprint
        else ""
    )
    return "\n".join(
        [
            "<h3>Signature</h3>",
            "<p>SHA256SUMS is signed with GPG (detached, ASCII armor). "
            "Save it and the signature next to the downloaded files, then run:</p>",
            "<pre>gpg --verify SHA256SUMS.asc SHA256SUMS\nsha256sum -c SHA256SUMS</pre>",
            key_line,
            f"<pre>{escape(manifest.read_text(encoding='utf-8'))}</pre>",
            f"<pre>{escape(signature.read_text(encoding='utf-8'))}</pre>",
        ]
    ).strip() + "\n"


def archived_name(path: Path) -> Path:
    """Имя zip-поставки для артефакта: расширение заменяется на .zip."""
    suffix = ".exe" if path.suffix == ".exe" else path.suffix
    return path.with_name(path.name[: -len(suffix)] + ".zip")


def archive_executable(path: Path) -> Path:
    """Упаковать исполняемый файл в zip (RFC 1951 deflate) и вернуть путь.

    Архив — единственный способ довезти PE через REST-API: сервер определяет
    тип по содержимому и отвергает сами исполняемые (HTTP 415), а zip-контейнер
    принимает. Файл внутри сохраняет своё имя, поэтому после распаковки
    пользователь получает ровно ту же поставку.
    """
    target = archived_name(path)
    if target.exists() and target.stat().st_mtime >= path.stat().st_mtime:
        print(f"[release] {target.name}: архив не новее артефакта — переиспользуется")
        return target
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(path, arcname=path.name)
    print(f"[release] {path.name}: упакован в {target.name} ({human_size(target.stat().st_size)})")
    return target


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


def upload_artifacts(tag: str, dry_run: bool = False, archive_rejected: bool = False) -> None:
    """Шаг 6b: приложить артефакты и LICENSE, затем сверить хеши с сервером.

    Идемпотентность: если на сервере уже лежит вложение с тем же именем,
    размером и sha256, файл не перезаливается (артефакт весит под сотню
    мегабайт); иначе одноимённое вложение удаляется и грузится заново.
    Совпадение sha256 читается из ответа API — это проверка результата,
    а не кода ответа.
    """
    paths = collect_artifacts(tag, archive_rejected)
    if dry_run:
        for path in paths:
            print(f"[release] DRY-RUN: POST /release/<uuid {tag}>/file ← {path.name}")
        return
    api = api_client()
    release = find_release_or_exit(api, tag)
    release_uuid = release["id"]
    attached = release.get("attachmentFiles") or []
    manual: list[Path] = []
    for path in paths:
        current = [item for item in attached if item.get("name") == path.name]
        if current and is_same_content(current[0], path):
            print(f"[release] {path.name}: на сервере уже тот же файл — пропуск")
            continue
        stale = [item["uuid"] for item in current if item.get("uuid")]
        if stale:
            api.delete_files(release_uuid, stale)
            print(f"[release] {path.name}: прежнее вложение удалено (замена)")
        try:
            api.upload_file(release_uuid, path)
        except GitFlicError as error:
            if error.status != 415:
                raise
            # сервер определяет тип по содержимому: PE-исполняемые в allowlist
            # REST-пути не входят, хотя форма веб-интерфейса их принимает
            if path.name == "LICENSE":
                print(
                    "[release] WARNING: LICENSE не принят по allowlist (HTTP 415) — "
                    "загрузите его через веб-интерфейс релиза"
                )
                continue
            manual.append(path)
            print(f"[release] {path.name}: сервер отверг тип файла (HTTP 415)")
            continue
        print(f"[release] {path.name}: загружен ({human_size(path.stat().st_size)})")
    verify_uploads(api, release_uuid, paths, manual)
    if manual:
        print("[release] эти файлы нужно приложить вручную (веб-интерфейс релиза):")
        for path in manual:
            print(f"    {path}")
        print(f"[release] страница релиза: {RELEASES_URL}")
        raise SystemExit(1)


def is_same_content(info: dict, path: Path) -> bool:
    """Совпадают ли вложение на сервере и локальный файл (размер и sha256).

    Сверяется именно sha256, а не только имя: файл с тем же именем мог быть
    перезалит другой сборкой, и тогда его нужно заменить.
    """
    if int(info.get("size") or -1) != path.stat().st_size:
        return False
    remote = str(info.get("hashSha256") or "").lower()
    return bool(remote) and remote == file_sha256(path)


def verify_uploads(
    api: ReleaseApi, release_uuid: str, paths: list[Path], manual: list[Path]
) -> None:
    """Сверить вложения релиза с локальными файлами (кроме ручных, ``manual``)."""
    fresh = api.get_release(release_uuid)
    attached = {item.get("name"): item for item in (fresh.get("attachmentFiles") or [])}
    problems: list[str] = []
    for path in paths:
        if path in manual:
            continue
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


def remove_attachment(tag: str, name: str) -> None:
    """Удалить вложение релиза по имени (например, ошибочно залитый файл)."""
    api = api_client()
    release = find_release_or_exit(api, tag)
    target = [item for item in (release.get("attachmentFiles") or []) if item.get("name") == name]
    if not target:
        raise SystemExit(f"[release] ERROR: вложения {name!r} в релизе {tag} нет")
    api.delete_files(release["id"], [item["uuid"] for item in target if item.get("uuid")])
    fresh = api.get_release(release["id"])
    left = [item.get("name") for item in (fresh.get("attachmentFiles") or [])]
    if name in left:
        raise SystemExit(f"[release] ERROR: вложение {name!r} осталось в релизе {tag}")
    print(f"[release] {name}: вложение удалено, в релизе {len(left)} файлов")


def github_slug() -> tuple[str, str]:
    """Пара owner/repo для GitHub; GITHUB_REPO переопределяет умолчание."""
    raw = os.environ.get(GITHUB_REPO_ENV, DEFAULT_GITHUB_REPO)
    owner, _, repo = raw.partition("/")
    if not owner or not repo:
        raise SystemExit(f"[release] ERROR: {GITHUB_REPO_ENV} должен быть owner/repo: {raw!r}")
    return owner, repo


def load_github_token() -> str:
    """Токен GitHub: переменная окружения, затем файл вне репозитория."""
    token = os.environ.get(GITHUB_TOKEN_ENV, "").strip()
    if token:
        return token
    if GITHUB_TOKEN_FILE.exists():
        token = GITHUB_TOKEN_FILE.read_text(encoding="utf-8").strip()
        if token:
            return token
    raise SystemExit(
        "[release] ERROR: нет токена GitHub. Нужен fine-grained token с правом "
        "Contents: read and write на "
        f"{DEFAULT_GITHUB_REPO} (Settings → Developer settings → Personal access "
        "tokens → Fine-grained tokens). Поля предзаполняются ссылкой "
        "https://github.com/settings/personal-access-tokens/new"
        "?name=showtime-release&contents=write. Затем положите токен в "
        f"{GITHUB_TOKEN_FILE} (chmod 600) или в переменную {GITHUB_TOKEN_ENV}."
    )


def github_client() -> GitHubApi:
    """Клиент GitHub Releases для репозитория из GITHUB_REPO."""
    owner, repo = github_slug()
    return GitHubApi(owner, repo, load_github_token())


def verify_github_assets(api: GitHubApi, release_id: int, paths: list[Path]) -> None:
    """Сверить ассеты GitHub с локальными файлами по имени, размеру и digest."""
    fresh = api.get_release(release_id)
    assets = {asset.get("name"): asset for asset in (fresh.get("assets") or [])}
    problems: list[str] = []
    for path in paths:
        info = assets.get(path.name)
        if info is None:
            problems.append(f"{path.name}: нет среди ассетов релиза")
            continue
        if not asset_matches(info, path):
            problems.append(f"{path.name}: размер или sha256 не совпали")
            continue
        print(f"[release] GitHub: {path.name}: {info.get('size')} байт, совпало")
    if problems:
        raise SystemExit(
            "[release] ERROR: проверка ассетов GitHub не прошла:\n    " + "\n    ".join(problems)
        )


def publish_github(tag: str, dry_run: bool = False) -> None:
    """Опубликовать зеркало релиза на GitHub; GitFlic остаётся основным каналом.

    Ограничения GitFlic на типы вложений здесь нет, поэтому `.exe` уходит
    автоматически, без ручного шага. Тег в remote ``github`` должен быть уже
    отправлен: скрипт этого не делает (remote и историю меняет владелец).
    """
    paths = collect_artifacts(tag) + signature_assets()
    name = release_title(tag)
    description = release_description(tag, paths)
    if dry_run:
        print(
            f"[release] DRY-RUN: POST /repos/<owner>/<repo>/releases "
            f"{{tag_name: {tag!r}, name: {name!r}, prerelease: {is_prerelease(tag)}}}"
        )
        for path in paths:
            print(f"[release] DRY-RUN: POST .../releases/<id>/assets?name={path.name}")
        return
    api = github_client()
    if not api.tag_exists(tag):
        raise SystemExit(
            f"[release] ERROR: тега {tag} нет в репозитории GitHub — "
            f"отправьте его: git push github {tag}"
        )
    release = api.find_release(tag)
    if release is None:
        release = api.create_release(
            tag, name=name, body=description, prerelease=is_prerelease(tag)
        )
        print(f"[release] GitHub: релиз создан — {release.get('html_url')}")
    else:
        release = api.update_release(
            release["id"], name=name, body=description, prerelease=is_prerelease(tag)
        )
        print(f"[release] GitHub: релиз по тегу {tag} уже есть — описание обновлено")
    release_id = release["id"]
    assets = {asset.get("name"): asset for asset in (release.get("assets") or [])}
    for path in paths:
        current = assets.get(path.name)
        if current and asset_matches(current, path):
            print(f"[release] GitHub: {path.name}: тот же файл — пропуск")
            continue
        if current:
            api.delete_asset(current["id"])
            print(f"[release] GitHub: {path.name}: прежний ассет удалён (замена)")
        api.upload_asset(release_id, path)
        print(f"[release] GitHub: {path.name}: загружен ({human_size(path.stat().st_size)})")
    verify_github_assets(api, release_id, paths)
    print(f"[release] GitHub: {release.get('html_url')}")


def publish_release(tag: str, dry_run: bool = False, archive_rejected: bool = False) -> None:
    """Шаг 7: финальное описание с таблицей вложений.

    Отдельного состояния «черновик» у релиза нет: публикация — это запись
    описания с хешами после того, как файлы загружены и сверены.
    """
    paths = collect_artifacts(tag, archive_rejected)
    description = release_description(tag, paths)
    draft_file = DIST_DIR / f"release-{tag}.html"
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
        tag=tag,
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
        "--create-release", action="store_true", help="шаг 7: создать релиз по тегу через API"
    )
    ap.add_argument(
        "--upload-artifacts",
        action="store_true",
        help="шаг 7: загрузить артефакты и LICENSE через API",
    )
    ap.add_argument(
        "--sign-artifacts",
        action="store_true",
        help="шаг 6: подписать манифест sha256 detached-подписью GPG",
    )
    ap.add_argument(
        "--publish-release",
        action="store_true",
        help="шаг 8: записать описание с хешами вложений и подписью",
    )
    ap.add_argument(
        "--archive-rejected",
        action="store_true",
        help="упаковать исполняемые (windows .exe) в zip: REST-API их не принимает",
    )
    ap.add_argument("--remove-attachment", metavar="NAME", help="удалить вложение релиза по имени")
    ap.add_argument(
        "--publish-github",
        action="store_true",
        help="зеркало релиза на GitHub: те же файлы и описание (тег уже запушен владельцем)",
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
        hint = ""
        if error.status in (401, 403):
            hint = (
                " — проверьте токен: создание релиза требует PROJECT_WRITE, "
                "правка описания и вложения — PROJECT_EDIT; полный релиз "
                "нуждается в обоих (вместе с PROJECT_READ)"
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
    if args.sign_artifacts:
        did = True
        sign_artifacts(args.tag, args.dry_run, args.archive_rejected)
    if args.upload_artifacts:
        did = True
        upload_artifacts(args.tag, args.dry_run, args.archive_rejected)
    if args.remove_attachment:
        did = True
        remove_attachment(args.tag, args.remove_attachment)
    if args.publish_release:
        did = True
        publish_release(args.tag, args.dry_run, args.archive_rejected)
    if args.publish_github:
        did = True
        publish_github(args.tag, args.dry_run)
    if not did:
        ap.print_help()
        raise SystemExit("[release] не указан ни один шаг; смотрите --help")


if __name__ == "__main__":
    main()
