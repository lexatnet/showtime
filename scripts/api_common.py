r"""Общая часть HTTP-клиентов внешних API: транспорт, ошибки, повторы.

Сеть трогает только ``default_transport``; в тестах он подменяется
записывающим, поэтому клиенты GitFlic и GitHub проверяются без обращения
к сервисам.

Коды ошибок HTTP транспортом не бросаются — он возвращает статус, а решение
принимает клиент. Недоступная сеть и неверный URL бросаются как ``ApiError``.
"""

import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

TIMEOUT = 300.0

# Шлюз перед API отвечает 502/503/504 при деградации; идемпотентные запросы
# повторяются с нарастающей паузой.
RETRY_STATUSES = (502, 503, 504)
RETRY_ATTEMPTS = 3
RETRY_DELAY = 2.0

# (method, url, headers, data) -> (status, body)
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class ApiError(RuntimeError):
    """Ответ API с кодом ошибки (4xx/5xx) или сетевая ошибка (код 0)."""

    def __init__(self, status: int, url: str, body: str) -> None:
        self.status = status
        self.url = url
        self.body = body
        super().__init__(f"HTTP {status} {url}: {body.strip()[:500]}")


def default_transport(
    method: str, url: str, headers: dict[str, str], data: bytes | None
) -> tuple[int, bytes]:
    """Выполнить HTTP-запрос через urllib; коды ошибок возвращаются, не бросаются."""
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except urllib.error.URLError as error:
        raise ApiError(0, url, f"сеть недоступна: {error.reason}") from error


def send(
    transport: Transport, method: str, url: str, headers: dict[str, str], data: bytes | None
) -> tuple[int, bytes]:
    """Отправить запрос, повторив его при 5xx, если метод идемпотентен.

    502/503/504 приходят от шлюза перед приложением: запрос мог не дойти,
    поэтому GET/PUT/DELETE повторяются. POST (создание релиза, загрузка файла)
    не повторяется — исход неизвестен, повтор может создать дубль.
    """
    attempts = RETRY_ATTEMPTS if method in ("GET", "PUT", "DELETE") else 1
    status, body = 0, b""
    for attempt in range(attempts):
        status, body = transport(method, url, headers, data)
        if status not in RETRY_STATUSES or attempt == attempts - 1:
            break
        time.sleep(RETRY_DELAY * (attempt + 1))
    return status, body


def file_sha256(path: Path) -> str:
    """SHA-256 файла (сервисы отдают тот же хеш у вложения — им и сверяем)."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
