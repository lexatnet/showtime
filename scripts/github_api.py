r"""Клиент GitHub Releases REST API.

GitFlic — основной канал релиза, GitHub — зеркало с теми же файлами
и описанием. Ограничения GitFlic на типы вложений здесь нет: `.exe` и `.bin`
заливаются как есть, поэтому шаг полностью автоматический.

Авторизация — токен с правом Contents: read and write в заголовке
``Authorization: Bearer <token>``. Сеть трогает только транспорт
(``scripts/api_common.py``), в тестах он подменяется.

Документация: https://docs.github.com/rest/releases
"""

import json
from pathlib import Path
from typing import Any

if __package__:
    from scripts.api_common import (
        ApiError,
        Transport,
        default_transport,
        file_sha256,
        send,
    )
else:  # запуск как scripts/... — каталог скриптов попадает в sys.path
    from api_common import ApiError, Transport, default_transport, file_sha256, send

API_URL = "https://api.github.com"
# Файлы загружаются на отдельный хост: у него другой префикс пути.
UPLOAD_URL = "https://uploads.github.com"
API_VERSION = "2022-11-28"


class GitHubApi:
    """Релизы проекта на GitHub."""

    def __init__(
        self,
        owner: str,
        repo: str,
        token: str,
        base_url: str = API_URL,
        upload_url: str = UPLOAD_URL,
        transport: Transport = default_transport,
    ) -> None:
        self.owner = owner
        self.repo = repo
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.upload_url = upload_url.rstrip("/")
        self.transport = transport

    @property
    def repo_path(self) -> str:
        """Путь проекта в API: /repos/{owner}/{repo}."""
        return f"/repos/{self.owner}/{self.repo}"

    def _call(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        data: bytes | None = None,
        content_type: str | None = None,
        upload: bool = False,
    ) -> Any:
        base = self.upload_url if upload else self.base_url
        url = f"{base}{path}"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }
        if json_body is not None:
            data = json.dumps(json_body).encode()
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        status, body = send(self.transport, method, url, headers, data)
        if status >= 400:
            raise ApiError(status, url, body.decode(errors="replace"))
        if not body:
            return None
        try:
            return json.loads(body)
        except ValueError:
            return None

    def tag_exists(self, tag: str) -> bool:
        """Есть ли тег в репозитории GitHub (создание релиза требует тега)."""
        url = f"{self.base_url}{self.repo_path}/git/ref/tags/{tag}"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }
        status, _ = send(self.transport, "GET", url, headers, None)
        return status == 200

    def find_release(self, tag: str) -> dict[str, Any] | None:
        """Релиз по тегу или None, если его ещё нет."""
        try:
            return self._call("GET", f"{self.repo_path}/releases/tags/{tag}")
        except ApiError as error:
            if error.status == 404:
                return None
            raise

    def get_release(self, release_id: int) -> dict[str, Any]:
        """Релиз по id — им проверяется результат загрузки файлов."""
        return self._call("GET", f"{self.repo_path}/releases/{release_id}")

    def create_release(
        self, tag: str, name: str, body: str, prerelease: bool = False
    ) -> dict[str, Any]:
        """Создать релиз по существующему тегу."""
        payload = {"tag_name": tag, "name": name, "body": body, "prerelease": prerelease}
        return self._call("POST", f"{self.repo_path}/releases", json_body=payload)

    def update_release(
        self, release_id: int, name: str, body: str, prerelease: bool = False
    ) -> dict[str, Any]:
        """Обновить название, описание и признак пререлиза."""
        payload = {"name": name, "body": body, "prerelease": prerelease}
        return self._call("PUT", f"{self.repo_path}/releases/{release_id}", json_body=payload)

    def upload_asset(self, release_id: int, path: Path) -> Any:
        """Залить файл вложения: тело — сам файл, имя — в query-параметре."""
        return self._call(
            "POST",
            f"{self.repo_path}/releases/{release_id}/assets?name={path.name}",
            data=path.read_bytes(),
            content_type="application/octet-stream",
            upload=True,
        )

    def delete_asset(self, asset_id: int) -> Any:
        """Удалить вложение по его id."""
        return self._call("DELETE", f"{self.repo_path}/releases/assets/{asset_id}")


def asset_matches(asset: dict[str, Any], path: Path) -> bool:
    """Совпадает ли ассет на GitHub с локальным файлом по размеру и digest.

    GitHub отдаёт ``digest`` в виде ``sha256:<hex>`` (может отсутствовать
    у старых ассетов) — тогда сверяется только размер.
    """
    if int(asset.get("size") or -1) != path.stat().st_size:
        return False
    digest = str(asset.get("digest") or "")
    if not digest.startswith("sha256:"):
        return True
    return digest[len("sha256:") :].lower() == file_sha256(path)
