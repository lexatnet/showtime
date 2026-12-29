"""Тесты релизного помощника и клиента API GitFlic.

Сеть не используется: транспорт клиента подменяется записывающей функцией,
поэтому проверяется именно то, что уходит в сервис (метод, путь, тело),
и как разбирается ответ.
"""

import hashlib
from pathlib import Path

import pytest

from scripts import gitflic_api, release
from scripts.gitflic_api import GitFlicError, ReleaseApi, multipart_body


class Recorder:
    """Транспорт-заглушка: запоминает запросы и отдаёт заранее заданные ответы."""

    def __init__(self, responses=None):
        self.calls = []
        self.responses = list(responses or [])

    def __call__(self, method, url, headers, data):
        self.calls.append({"method": method, "url": url, "headers": headers, "data": data})
        if self.responses:
            return self.responses.pop(0)
        return 200, b"{}"


def make_api(recorder):
    return ReleaseApi("owner", "project", "secret-token", transport=recorder)


def artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin", content=b"binary-payload"):
    path = tmp_path / name
    path.write_bytes(content)
    return path


# ---------------------------------------------------------------------------
# Клиент API
# ---------------------------------------------------------------------------


def test_multipart_body_has_field_filename_and_boundary(tmp_path):
    path = artifact(tmp_path)
    body, content_type = multipart_body("files", path)
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.split("boundary=", 1)[1]
    assert f"--{boundary}" in body.decode(errors="replace")
    assert 'name="files"' in body.decode(errors="replace")
    assert path.name in body.decode(errors="replace")
    assert body.endswith(f"--{boundary}--\r\n".encode())


def test_create_release_posts_tag_and_archive_flag():
    recorder = Recorder([(200, b'{"id": "R1", "tagName": "v0.0.5"}')])
    api = make_api(recorder)
    release_payload = api.create_release(
        tag="v0.0.5",
        title="v0.0.5",
        description="notes",
        pre_release=True,
        attach_archive=True,
    )
    assert release_payload["id"] == "R1"
    call = recorder.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == "https://api.gitflic.ru/project/owner/project/release"
    assert call["headers"]["Authorization"] == "token secret-token"
    assert call["headers"]["Content-Type"] == "application/json"
    body = call["data"].decode()
    for fragment in ('"tagName": "v0.0.5"', '"preRelease": true', '"attachProjectArchive": true'):
        assert fragment in body


def test_find_by_tag_reads_embedded_page():
    payload = (
        '{"_embedded": {"restReleaseModelList": '
        '[{"id": "R1", "tagName": "v0.0.5"}]}, "page": {"size": 1}}'
    )
    api = make_api(Recorder([(200, payload.encode())]))
    found = api.find_by_tag("v0.0.5")
    assert found["id"] == "R1"


def test_find_by_tag_falls_back_to_latest():
    recorder = Recorder(
        [
            (200, b'{"_embedded": {"restReleaseModelList": []}}'),
            (200, b'{"id": "R2", "tagName": "v0.0.6"}'),
        ]
    )
    api = make_api(recorder)
    found = api.find_by_tag("v0.0.6")
    assert found["id"] == "R2"
    assert recorder.calls[1]["url"].endswith("/release/latest")


def test_find_by_tag_returns_none_when_missing():
    recorder = Recorder([(200, b'{"_embedded": {"restReleaseModelList": []}}'), (404, b"")])
    assert make_api(recorder).find_by_tag("v9.9.9") is None


def test_upload_file_uses_multipart_and_files_field(tmp_path):
    recorder = Recorder([(200, b"{}")])
    path = artifact(tmp_path)
    make_api(recorder).upload_file("R1", path)
    call = recorder.calls[0]
    assert call["method"] == "POST"
    assert call["url"].endswith("/release/R1/file")
    assert call["headers"]["Content-Type"].startswith("multipart/form-data")
    assert path.name in call["data"].decode(errors="replace")


def test_delete_files_sends_json_array():
    recorder = Recorder([(200, b"{}")])
    make_api(recorder).delete_files("R1", ["F1", "F2"])
    call = recorder.calls[0]
    assert call["method"] == "DELETE"
    assert call["data"].decode() == '["F1", "F2"]'


def test_http_error_carries_status_and_body(tmp_path):
    path = artifact(tmp_path)
    api = make_api(Recorder([(415, b'{"message": "unsupported media type"}')]))
    with pytest.raises(GitFlicError) as error:
        api.upload_file("R1", path)
    assert error.value.status == 415
    assert "unsupported media type" in error.value.body


# ---------------------------------------------------------------------------
# Шаги релиза
# ---------------------------------------------------------------------------


def test_release_description_has_changelog(monkeypatch):
    monkeypatch.setattr(release, "changelog_for", lambda tag: "- abc123 feat: something")
    text = release.release_description("v0.0.5")
    assert text.startswith("# Release v0.0.5")
    assert "- abc123 feat: something" in text
    assert "## Files" not in text


def test_release_description_lists_files_with_sha256(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "changelog_for", lambda tag: "- abc123 feat: something")
    path = artifact(tmp_path)
    text = release.release_description("v0.0.5", [path])
    assert "| file | size | sha256 |" in text
    assert hashlib.sha256(b"binary-payload").hexdigest() in text
    assert path.name in text


def test_release_title_keeps_product_name_without_git_prefix():
    assert release.release_title("v0.0.5-alpha") == "Showtime 0.0.5-alpha"
    assert release.release_title("v1.0.0") == "Showtime 1.0.0"


def test_prerelease_markers():
    assert release.is_prerelease("v0.0.5-alpha")
    assert release.is_prerelease("v1.0.0-beta.2")
    assert not release.is_prerelease("v1.0.0")


def test_project_slug_default_and_override(monkeypatch):
    monkeypatch.delenv(release.PROJECT_SLUG_ENV, raising=False)
    assert release.project_slug() == ("fract4lex", "showtime")
    monkeypatch.setenv(release.PROJECT_SLUG_ENV, "acme/demo")
    assert release.project_slug() == ("acme", "demo")
    monkeypatch.setenv(release.PROJECT_SLUG_ENV, "broken")
    with pytest.raises(SystemExit):
        release.project_slug()


def test_load_token_prefers_environment(monkeypatch, tmp_path):
    monkeypatch.setenv(release.TOKEN_ENV, "from-env")
    assert release.load_token() == "from-env"


def test_load_token_reads_file(monkeypatch, tmp_path):
    token_file = tmp_path / "gitflic-token"
    token_file.write_text("from-file\n", encoding="utf-8")
    monkeypatch.delenv(release.TOKEN_ENV, raising=False)
    monkeypatch.setattr(release, "TOKEN_FILE", token_file)
    assert release.load_token() == "from-file"


def test_load_token_without_source_explains_how_to_create(monkeypatch, tmp_path):
    monkeypatch.delenv(release.TOKEN_ENV, raising=False)
    monkeypatch.setattr(release, "TOKEN_FILE", tmp_path / "missing")
    with pytest.raises(SystemExit, match="API токены"):
        release.load_token()


def test_upload_artifacts_replaces_stale_file_and_verifies_hash(tmp_path, monkeypatch):
    path = artifact(tmp_path)
    digest = hashlib.sha256(b"binary-payload").hexdigest()
    remote_before = (
        '{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5", '
        '"attachmentFiles": [{"name": "%s", "uuid": "OLD"}]}]}}' % path.name
    )
    remote_after = (
        '{"id": "R1", "tagName": "v0.0.5", "attachmentFiles": '
        '[{"name": "%s", "uuid": "NEW", "size": 14, "hashSha256": "%s"}]}' % (path.name, digest)
    )
    recorder = Recorder(
        [
            (200, remote_before.encode()),
            (200, b"{}"),
            (200, b"{}"),
            (200, remote_after.encode()),
        ]
    )
    monkeypatch.setattr(release, "collect_artifacts", lambda tag: [path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    release.upload_artifacts("v0.0.5")

    assert [call["method"] for call in recorder.calls] == ["GET", "DELETE", "POST", "GET"]
    assert recorder.calls[1]["data"].decode() == '["OLD"]'
    assert recorder.calls[2]["url"].endswith("/release/R1/file")


def test_upload_artifacts_fails_when_server_hash_differs(tmp_path, monkeypatch):
    path = artifact(tmp_path)
    remote_before = (
        '{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5", '
        '"attachmentFiles": []}]}}'
    )
    remote_after = (
        '{"id": "R1", "tagName": "v0.0.5", "attachmentFiles": '
        '[{"name": "%s", "uuid": "NEW", "size": 14, "hashSha256": "%s"}]}' % (path.name, "0" * 64)
    )
    recorder = Recorder(
        [(200, remote_before.encode()), (200, b"{}"), (200, remote_after.encode())]
    )
    monkeypatch.setattr(release, "collect_artifacts", lambda tag: [path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    with pytest.raises(SystemExit, match="sha256"):
        release.upload_artifacts("v0.0.5")


def test_license_rejected_by_allowlist_is_warning(tmp_path, monkeypatch):
    license_path = artifact(tmp_path, name="LICENSE", content=b"GPL-3.0 text")
    remote_before = (
        '{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5", '
        '"attachmentFiles": []}]}}'
    )
    remote_after = '{"id": "R1", "tagName": "v0.0.5", "attachmentFiles": []}'
    recorder = Recorder(
        [(200, remote_before.encode()), (415, b"{}"), (200, remote_after.encode())]
    )
    monkeypatch.setattr(release, "collect_artifacts", lambda tag: [license_path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    release.upload_artifacts("v0.0.5")  # не должно бросить SystemExit


def test_create_release_is_idempotent_by_tag(monkeypatch):
    recorder = Recorder(
        [
            (
                200,
                b'{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5"}]}}',
            )
        ]
    )
    monkeypatch.setattr(release, "changelog_for", lambda tag: "- abc123 feat: x")
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    release.create_release("v0.0.5")

    assert [call["method"] for call in recorder.calls] == ["GET"]


def test_dry_run_touches_no_network(monkeypatch, capsys):
    def forbidden():
        raise AssertionError("dry-run не должен создавать клиент API")

    monkeypatch.setattr(release, "changelog_for", lambda tag: "- abc123 feat: x")
    monkeypatch.setattr(release, "api_client", forbidden)

    release.create_release("v0.0.5", dry_run=True)
    assert "DRY-RUN" in capsys.readouterr().out


def test_human_size():
    assert release.human_size(512) == "512 B"
    assert release.human_size(1536) == "1.5 KiB"
    assert release.human_size(5 * 1024 * 1024) == "5.0 MiB"


def test_client_module_exposes_documented_base_url():
    assert gitflic_api.API_URL == "https://api.gitflic.ru"


def test_transport_wraps_network_error(monkeypatch):
    def fail(*args, **kwargs):
        raise gitflic_api.urllib.error.URLError("boom")

    monkeypatch.setattr(gitflic_api.urllib.request, "urlopen", fail)
    with pytest.raises(GitFlicError, match="сеть недоступна"):
        gitflic_api.default_transport("GET", "https://x", {}, None)


def test_main_explains_token_problem(monkeypatch):
    def boom():
        raise GitFlicError(401, "https://api.gitflic.ru/x", "unauthorized")

    monkeypatch.setattr(release, "api_client", boom)
    monkeypatch.setattr("sys.argv", ["release.py", "--tag", "v0.0.5", "--list-releases"])
    with pytest.raises(SystemExit, match="PROJECT_READ"):
        release.main()
