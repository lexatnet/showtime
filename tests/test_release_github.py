"""Тесты зеркала релиза на GitHub.

Сеть не используется: транспорт клиента подменяется записывающей функцией.
Проверяется то, что уходит в API (метод, путь, заголовки, тело) и как
разбирается ответ, а также шаг `--publish-github` релизного помощника.
"""

import hashlib
import json

import pytest

from scripts import release
from scripts.gitflic_api import GitFlicError
from scripts.github_api import GitHubApi, asset_matches


class Recorder:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = list(responses or [])

    def __call__(self, method, url, headers, data):
        self.calls.append({"method": method, "url": url, "headers": headers, "data": data})
        if self.responses:
            return self.responses.pop(0)
        return 200, b"{}"


def make_api(recorder):
    return GitHubApi("owner", "repo", "gh-token", transport=recorder)


def artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin", content=b"binary-payload"):
    path = tmp_path / name
    path.write_bytes(content)
    return path


# ---------------------------------------------------------------------------
# Клиент
# ---------------------------------------------------------------------------


def test_create_release_posts_tag_name_and_prerelease():
    recorder = Recorder([(201, b'{"id": 7, "html_url": "https://github.com/o/r/releases/7"}')])
    release_payload = make_api(recorder).create_release(
        "v0.0.5-alpha", name="Showtime 0.0.5-alpha", body="<h2>x</h2>", prerelease=True
    )
    assert release_payload["id"] == 7
    call = recorder.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == "https://api.github.com/repos/owner/repo/releases"
    assert call["headers"]["Authorization"] == "Bearer gh-token"
    assert call["headers"]["X-GitHub-Api-Version"] == "2022-11-28"
    body = call["data"].decode()
    for fragment in (
        '"tag_name": "v0.0.5-alpha"',
        '"prerelease": true',
        '"name": "Showtime 0.0.5-alpha"',
    ):
        assert fragment in body


def test_tag_exists_returns_false_on_404():
    assert make_api(Recorder([(200, b"{}")])).tag_exists("v0.0.5-alpha") is True
    assert make_api(Recorder([(404, b"{}")])).tag_exists("v0.0.5-alpha") is False


def test_find_release_returns_none_on_404():
    assert make_api(Recorder([(404, b'{"message": "Not Found"}')])).find_release("v0.0.5") is None


def test_upload_asset_uses_uploads_host_and_name_query(tmp_path):
    recorder = Recorder([(201, b'{"id": 1, "name": "a.bin"}')])
    path = artifact(tmp_path)
    make_api(recorder).upload_asset(7, path)
    call = recorder.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == (
        "https://uploads.github.com/repos/owner/repo/releases/7/assets?name=" + path.name
    )
    assert call["headers"]["Content-Type"] == "application/octet-stream"
    assert call["data"] == b"binary-payload"


def test_http_error_is_raised_with_status():
    api = make_api(Recorder([(422, b'{"message": "Validation Failed"}')]))
    with pytest.raises(GitFlicError) as error:
        api.create_release("v0.0.5", name="x", body="y")
    assert error.value.status == 422


def test_asset_matches_compares_size_and_digest(tmp_path):
    path = artifact(tmp_path)
    digest = hashlib.sha256(b"binary-payload").hexdigest()
    assert asset_matches({"size": 14, "digest": f"sha256:{digest}"}, path)
    assert not asset_matches({"size": 14, "digest": "sha256:" + "0" * 64}, path)
    assert not asset_matches({"size": 15, "digest": f"sha256:{digest}"}, path)
    # старый ассет без digest — сверяется только размер
    assert asset_matches({"size": 14}, path)


# ---------------------------------------------------------------------------
# Шаг --publish-github
# ---------------------------------------------------------------------------


def test_publish_github_requires_pushed_tag(tmp_path, monkeypatch):
    path = artifact(tmp_path)
    recorder = Recorder([(404, b"{}")])  # тег на GitHub не отправлен
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "signature_assets", lambda: [])
    monkeypatch.setattr(release, "github_client", lambda: make_api(recorder))
    monkeypatch.setattr(release, "changelog_for", lambda tag: "abc1234 feat: x")

    with pytest.raises(SystemExit, match="git push github"):
        release.publish_github("v0.0.5-alpha")


def test_publish_github_creates_release_and_uploads_assets(tmp_path, monkeypatch):
    linux = artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin")
    exe = artifact(tmp_path, name="showtime-0.0.5.windows.x64.exe", content=b"MZ\x90\x00payload")
    digest = hashlib.sha256(b"binary-payload").hexdigest()
    exe_digest = hashlib.sha256(b"MZ\x90\x00payload").hexdigest()
    after = json.dumps(
        {
            "id": 7,
            "assets": [
                {"name": linux.name, "size": 14, "digest": f"sha256:{digest}"},
                {"name": exe.name, "size": 11, "digest": f"sha256:{exe_digest}"},
            ],
        }
    ).encode()
    recorder = Recorder(
        [
            (200, b"{}"),  # тег есть
            (404, b"{}"),  # релиза нет
            (201, b'{"id": 7, "html_url": "https://github.com/o/r/releases/7"}'),  # создан
            (201, b'{"id": 1}'),  # linux
            (201, b'{"id": 2}'),  # exe
            (200, after),  # проверка ассетов
        ]
    )
    monkeypatch.setattr(
        release, "collect_artifacts", lambda tag, archive_rejected=False: [linux, exe]
    )
    monkeypatch.setattr(release, "signature_assets", lambda: [])
    monkeypatch.setattr(release, "github_client", lambda: make_api(recorder))
    monkeypatch.setattr(release, "changelog_for", lambda tag: "abc1234 feat: x")

    release.publish_github("v0.0.5-alpha")

    methods = [(call["method"], call["url"].split("/repos/")[1][:40]) for call in recorder.calls]
    assert methods[0][0] == "GET" and methods[3][0] == "POST"  # создание релиза
    uploads = [call for call in recorder.calls if "/assets?name=" in call["url"]]
    assert [call["url"].rsplit("name=", 1)[1] for call in uploads] == [linux.name, exe.name]


def test_publish_github_reuses_release_and_skips_identical_asset(tmp_path, monkeypatch):
    path = artifact(tmp_path)
    digest = hashlib.sha256(b"binary-payload").hexdigest()
    release_payload = (
        '{"id": 7, "assets": [{"name": "%s", "size": 14, "digest": "sha256:%s"}]}'
        % (path.name, digest)
    )
    recorder = Recorder(
        [
            (200, b"{}"),  # тег есть
            (200, release_payload.encode()),  # релиз уже создан
            (200, release_payload.encode()),  # PUT описания
            (200, release_payload.encode()),  # проверка ассетов
        ]
    )
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "signature_assets", lambda: [])
    monkeypatch.setattr(release, "github_client", lambda: make_api(recorder))
    monkeypatch.setattr(release, "changelog_for", lambda tag: "abc1234 feat: x")

    release.publish_github("v0.0.5-alpha")

    assert [call["method"] for call in recorder.calls] == ["GET", "GET", "PUT", "GET"]
    assert not [call for call in recorder.calls if "/assets?name=" in call["url"]]

def test_publish_github_mirrors_signature_assets(tmp_path, monkeypatch):
    """Манифест и подпись уходят на GitHub отдельными ассетами."""
    linux = artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin")
    manifest = tmp_path / "SHA256SUMS"
    manifest.write_text("hash  file\n", encoding="utf-8")
    signature = tmp_path / "SHA256SUMS.asc"
    signature.write_text("-----BEGIN PGP SIGNATURE-----\n", encoding="utf-8")
    recorder = Recorder(
        [
            (200, b"{}"),  # тег есть
            (404, b"{}"),  # релиза нет
            (201, b'{"id": 7, "html_url": "https://github.com/o/r/releases/7"}'),  # создан
            (201, b'{"id": 1}'),  # linux
            (201, b'{"id": 2}'),  # SHA256SUMS
            (201, b'{"id": 3}'),  # SHA256SUMS.asc
            (
                200,
                json.dumps(
                    {
                        "id": 7,
                        "assets": [
                            {"name": linux.name, "size": 14, "digest": "sha256:" + hashlib.sha256(b"binary-payload").hexdigest()},
                            {"name": manifest.name, "size": manifest.stat().st_size,
                             "digest": "sha256:" + hashlib.sha256(manifest.read_bytes()).hexdigest()},
                            {"name": signature.name, "size": signature.stat().st_size,
                             "digest": "sha256:" + hashlib.sha256(signature.read_bytes()).hexdigest()},
                        ],
                    }
                ).encode(),
            ),
        ]
    )
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [linux])
    monkeypatch.setattr(release, "signature_assets", lambda: [manifest, signature])
    monkeypatch.setattr(release, "github_client", lambda: make_api(recorder))
    monkeypatch.setattr(release, "changelog_for", lambda tag: "abc1234 feat: x")

    release.publish_github("v0.0.5-alpha")

    uploads = [call["url"].rsplit("name=", 1)[1] for call in recorder.calls if "/assets?name=" in call["url"]]
    assert uploads == [linux.name, manifest.name, signature.name]
