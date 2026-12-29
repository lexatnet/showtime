r"""Клиент публичного REST-API GitFlic: релизы и их вложения.

Сеть трогает только ``default_transport``; в тестах транспорт подменяется
записывающим, поэтому сборка запросов проверяется без обращения к сервису.
Авторизация — заголовок ``Authorization: token *** token>``; токен
создаётся в профиле GitFlic с правами PROJECT_READ/PROJECT_WRITE.

Лимит сервиса — 500 запросов в час; полный релиз укладывается в десяток.

Документация: https://docs.gitflic.ru/latest/api/release/
"""

import hashlib
import json
import mimetypes
import urllib.error
import urllib.request
import uuid as uuid_module
from pathlib import Path
from typing import Any, Callable

API_URL = "https://api.gitflic.ru"
TIMEOUT = 300.0

# (method, url, headers, data) -> (status, body)
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class GitFlicError(RuntimeError):
    """Ответ API с кодом ошибки (4xx/5xx)."""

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
        raise GitFlicError(0, url, f"сеть недоступна: {error.reason}") from error


def multipart_body(field: str, path: Path) -> tuple[bytes, str]:
    """Собрать тело multipart/form-data с одним файлом (поле ``files``)."""
    boundary = f"----showtime{uuid_module.uuid4().hex}"
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    body = head + path.read_bytes() + tail
    return body, f"multipart/form-data; boundary={boundary}"


def file_sha256(path: Path) -> str:
    """SHA-256 файла (API отдаёт тот же хеш у вложения — им и сверяем)."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_items(payload: Any) -> list[dict[str, Any]]:
    """Достать список объектов из ответа: учитывает плоский и постраничный вид."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("content", "items", "releases", "_embedded"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                for nested in value.values():
                    if isinstance(nested, list):
                        return [item for item in nested if isinstance(item, dict)]
    return []


def _extract_release(payload: Any) -> dict[str, Any]:
    """Достать объект релиза из ответа создания/чтения."""
    if isinstance(payload, dict) and payload.get("id"):
        return payload
    items = _extract_items(payload)
    if items:
        return items[0]
    raise GitFlicError(0, "", f"неожиданный ответ API: {str(payload)[:500]}")


class ReleaseApi:
    """Методы раздела «Релизы» проекта GitFlic."""

    def __init__(
        self,
        owner: str,
        project: str,
        token: str,
        base_url: str = API_URL,
        transport: Transport = default_transport,
    ) -> None:
        self.owner = owner
        self.project = project
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    def _url(self, path: str) -> str:
        return f"{self.base_url}/project/{self.owner}/{self.project}{path}"

    def _call(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | list[Any] | None = None,
        data: bytes | None = None,
        content_type: str | None = None,
    ) -> Any:
        url = self._url(path)
        headers = {"Authorization": f"token {self.token}", "Accept": "application/json"}
        if json_body is not None:
            data = json.dumps(json_body).encode()
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        status, body = self.transport(method, url, headers, data)
        if status >= 400:
            raise GitFlicError(status, url, body.decode(errors="replace"))
        if not body:
            return None
        try:
            return json.loads(body)
        except ValueError:
            return None

    def list_releases(self) -> list[dict[str, Any]]:
        """Релизы проекта (первая страница выдачи)."""
        return _extract_items(self._call("GET", "/release"))

    def latest_release(self) -> dict[str, Any] | None:
        """Последний релиз проекта или None, если релизов нет."""
        try:
            return _extract_release(self._call("GET", "/release/latest"))
        except GitFlicError as error:
            if error.status == 404:
                return None
            raise

    def get_release(self, release_uuid: str) -> dict[str, Any]:
        """Релиз по uuid — им проверяется результат загрузки файлов."""
        return _extract_release(self._call("GET", f"/release/{release_uuid}"))

    def find_by_tag(self, tag: str) -> dict[str, Any] | None:
        """Релиз по имени тега; список ищется целиком, ``latest`` — запасной путь."""
        for release in self.list_releases():
            if release.get("tagName") == tag:
                return release
        latest = self.latest_release()
        if latest and latest.get("tagName") == tag:
            return latest
        return None

    def create_release(
        self,
        tag: str,
        title: str,
        description: str,
        pre_release: bool = False,
        attach_archive: bool = False,
        archive_format: str = "zip",
    ) -> dict[str, Any]:
        """Создать релиз (в GitFlic он публикуется сразу, черновиков нет)."""
        body: dict[str, Any] = {
            "title": title,
            "description": description,
            "tagName": tag,
            "preRelease": pre_release,
            "attachProjectArchive": attach_archive,
        }
        if attach_archive:
            body["projectArchiveFormat"] = archive_format
        return _extract_release(self._call("POST", "/release", json_body=body))

    def update_release(
        self,
        release_uuid: str,
        title: str,
        description: str,
        pre_release: bool = False,
    ) -> dict[str, Any]:
        """Обновить название/описание/признак пререлиза."""
        body = {"title": title, "description": description, "preRelease": pre_release}
        return _extract_release(self._call("PUT", f"/release/{release_uuid}", json_body=body))

    def upload_file(self, release_uuid: str, path: Path, field: str = "files") -> Any:
        """Приложить файл к релизу (multipart/form-data)."""
        data, content_type = multipart_body(field, path)
        return self._call(
            "POST", f"/release/{release_uuid}/file", data=data, content_type=content_type
        )

    def delete_files(self, release_uuid: str, file_uuids: list[str]) -> Any:
        """Удалить вложения релиза по uuid файлов."""
        return self._call("DELETE", f"/release/{release_uuid}/file", json_body=file_uuids)

    def delete_release(self, release_uuid: str) -> Any:
        """Удалить релиз целиком."""
        return self._call("DELETE", f"/release/{release_uuid}")
