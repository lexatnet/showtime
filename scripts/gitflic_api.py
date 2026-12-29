r"""Клиент публичного REST-API GitFlic: релизы и их вложения.

Сеть трогает только ``default_transport``; в тестах транспорт подменяется
записывающим, поэтому сборка запросов проверяется без обращения к сервису.
Авторизация — заголовок ``Authorization: token *** token>``; токен
создаётся в профиле GitFlic с правами PROJECT_READ/PROJECT_WRITE.

Лимит сервиса — 500 запросов в час; полный релиз укладывается в десяток.

Документация: https://docs.gitflic.ru/latest/api/release/
"""

import json
import uuid as uuid_module
from pathlib import Path
from typing import Any

if __package__:
    from scripts.api_common import ApiError, Transport, default_transport, file_sha256, send
else:  # запуск как scripts/... — каталог скриптов попадает в sys.path
    from api_common import ApiError, Transport, default_transport, file_sha256, send

API_URL = "https://api.gitflic.ru"

# Ошибка сервиса GitFlic — общий тип ApiError: транспорт и повторы общие
# с клиентом GitHub (scripts/api_common.py).
GitFlicError = ApiError


def multipart_body(field: str, path: Path) -> tuple[bytes, str]:
    """Собрать тело multipart/form-data с одним файлом (поле ``files``).

    Тип части всегда ``application/octet-stream``: локальный ``mime.types``
    отдаёт для .exe ``application/x-dosexec``, и сервер отвергает такой файл
    с HTTP 415 «неподдерживаемый медиа тип». Браузерная форма заливает те же
    файлы как octet-stream — этот тип allowlist принимает.
    """
    boundary = f"----showtime{uuid_module.uuid4().hex}"
    content_type = "application/octet-stream"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    body = head + path.read_bytes() + tail
    return body, f"multipart/form-data; boundary={boundary}"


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
        status, body = send(self.transport, method, url, headers, data)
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
        tag: str,
        title: str,
        description: str,
        pre_release: bool = False,
    ) -> dict[str, Any]:
        """Обновить название/описание/признак пререлиза.

        ``tagName`` обязателен: без него обработчик падает и шлюз отдаёт
        502 Bad Gateway (проверено живыми запросами). Пустое имя тега
        привязало бы релиз к несуществующей ссылке, поэтому не подставляем.
        """
        body = {
            "title": title,
            "description": description,
            "tagName": tag,
            "preRelease": pre_release,
        }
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
