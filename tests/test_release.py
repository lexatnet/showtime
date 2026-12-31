"""Тесты релизного помощника и клиента API GitFlic.

Сеть не используется: транспорт клиента подменяется записывающей функцией,
поэтому проверяется именно то, что уходит в сервис (метод, путь, тело),
и как разбирается ответ.
"""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from scripts import api_common, gitflic_api, release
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


def test_multipart_body_uses_octet_stream_for_exe(tmp_path):
    # локальный mime.types даёт для .exe application/x-dosexec, сервер его
    # отвергает 415 — тип части должен быть octet-stream
    path = artifact(tmp_path, name="showtime-0.0.5.windows.x64.exe")
    body, _ = multipart_body("files", path)
    assert b"Content-Type: application/octet-stream" in body
    assert b"x-dosexec" not in body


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


def test_idempotent_put_is_retried_on_gateway_error(monkeypatch):
    monkeypatch.setattr(api_common.time, "sleep", lambda seconds: None)
    recorder = Recorder(
        [(502, b"<html>502</html>"), (503, b""), (200, b'{"id": "R1", "tagName": "v0.0.5"}')]
    )
    api = make_api(recorder)
    updated = api.update_release("R1", tag="v0.0.5", title="v0.0.5", description="notes")
    assert updated["id"] == "R1"
    assert len(recorder.calls) == 3


def test_update_release_sends_tag_name():
    recorder = Recorder([(200, b'{"id": "R1", "tagName": "v0.0.5"}')])
    make_api(recorder).update_release(
        "R1", tag="v0.0.5", title="Showtime 0.0.5", description="notes"
    )
    body = recorder.calls[0]["data"].decode()
    assert recorder.calls[0]["method"] == "PUT"
    assert '"tagName": "v0.0.5"' in body
    assert '"description": "notes"' in body


def test_post_is_not_retried_on_gateway_error(monkeypatch):
    monkeypatch.setattr(api_common.time, "sleep", lambda seconds: None)
    recorder = Recorder([(502, b"<html>502</html>")])
    api = make_api(recorder)
    with pytest.raises(GitFlicError) as error:
        api.create_release(tag="v0.0.5", title="v0.0.5", description="notes")
    assert error.value.status == 502
    assert len(recorder.calls) == 1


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


def test_release_description_is_html_with_groups(monkeypatch):
    monkeypatch.setattr(
        release,
        "changelog_for",
        lambda tag: "abc1234 feat: форма метаданных\ndef5678 fix: Esc в диалогах",
    )
    text = release.release_description("v0.0.5")
    assert text.startswith("<h2>Release v0.0.5</h2>")
    assert "<h3>feat</h3>" in text
    assert "<li><code>abc1234</code> форма метаданных</li>" in text
    assert "<h3>fix</h3>" in text
    assert "## Files" not in text and "| ---" not in text


def test_release_description_groups_in_order(monkeypatch):
    monkeypatch.setattr(
        release,
        "changelog_for",
        lambda tag: "aaa1111 docs: доки\nbbb2222 feat: фича\nccc3333 chore: уборка",
    )
    text = release.release_description("v0.0.5")
    assert text.index("<h3>feat</h3>") < text.index("<h3>docs</h3>") < text.index("<h3>chore</h3>")


def test_release_description_escapes_markup(monkeypatch):
    monkeypatch.setattr(
        release, "changelog_for", lambda tag: "abc1234 fix: тег <script> и амперсанд &"
    )
    text = release.release_description("v0.0.5")
    assert "<script>" not in text
    assert "&lt;script&gt;" in text
    assert "&amp;" in text


def test_release_description_lists_files_with_sha256(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "changelog_for", lambda tag: "abc1234 feat: something")
    path = artifact(tmp_path)
    text = release.release_description("v0.0.5", [path])
    assert "<table>" in text and "<th>sha256</th>" in text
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
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    release.upload_artifacts("v0.0.5")

    assert [call["method"] for call in recorder.calls] == ["GET", "DELETE", "POST", "GET"]
    assert recorder.calls[1]["data"].decode() == '["OLD"]'
    assert recorder.calls[2]["url"].endswith("/release/R1/file")


def test_same_content_is_not_reuploaded(tmp_path, monkeypatch):
    path = artifact(tmp_path)
    digest = hashlib.sha256(b"binary-payload").hexdigest()
    remote = (
        '{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5", '
        '"attachmentFiles": [{"name": "%s", "uuid": "OLD", "size": 14, '
        '"hashSha256": "%s"}]}]}}' % (path.name, digest)
    )
    recorder = Recorder([(200, remote.encode()), (200, remote.encode())])
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    release.upload_artifacts("v0.0.5")

    assert [call["method"] for call in recorder.calls] == ["GET", "GET"]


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
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    with pytest.raises(SystemExit, match="sha256"):
        release.upload_artifacts("v0.0.5")


def test_artifact_rejected_by_allowlist_requires_manual_upload(tmp_path, monkeypatch):
    path = artifact(tmp_path, name="showtime-0.0.5.windows.x64.exe")
    remote_before = (
        '{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5", '
        '"attachmentFiles": []}]}}'
    )
    remote_after = remote_before  # отвергнутый файл во вложениях не появляется
    recorder = Recorder(
        [(200, remote_before.encode()), (415, b"{}"), (200, remote_after.encode())]
    )
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    with pytest.raises(SystemExit) as exit_info:
        release.upload_artifacts("v0.0.5")
    assert exit_info.value.code == 1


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
    monkeypatch.setattr(
        release, "collect_artifacts", lambda tag, archive_rejected=False: [license_path]
    )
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


def test_archive_executable_wraps_pe_with_same_inner_name(tmp_path):
    exe = artifact(tmp_path, name="showtime-0.0.5.windows.x64.exe")
    packed = release.archive_executable(exe)
    assert packed.name == "showtime-0.0.5.windows.x64.zip"
    with zipfile.ZipFile(packed) as archive:
        assert archive.namelist() == [exe.name]
        assert archive.read(exe.name) == exe.read_bytes()


def test_archiving_replaces_only_pe_artifacts(tmp_path):
    lin = artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin", content=b"\x7fELF-payload")
    exe = artifact(tmp_path, name="showtime-0.0.5.windows.x64.exe", content=b"MZ\x90\x00payload")
    license_file = tmp_path / "LICENSE"
    license_file.write_text("GPL-3.0 text", encoding="utf-8")

    paths = release.apply_archiving([lin, exe, license_file])

    assert lin in paths and license_file in paths
    assert exe not in paths
    assert [path.name for path in paths if path.name.endswith(".zip")] == [
        "showtime-0.0.5.windows.x64.zip"
    ]


def test_remove_attachment_deletes_by_name(tmp_path, monkeypatch):
    remote = (
        '{"_embedded": {"restReleaseModelList": [{"id": "R1", "tagName": "v0.0.5", '
        '"attachmentFiles": [{"name": "probe.zip", "uuid": "F1"}]}]}}'
    )
    after = '{"id": "R1", "tagName": "v0.0.5", "attachmentFiles": []}'
    recorder = Recorder([(200, remote.encode()), (200, b"{}"), (200, after.encode())])
    monkeypatch.setattr(release, "api_client", lambda: make_api(recorder))

    release.remove_attachment("v0.0.5", "probe.zip")

    assert [call["method"] for call in recorder.calls] == ["GET", "DELETE", "GET"]
    assert recorder.calls[1]["data"].decode() == '["F1"]'


def test_human_size():
    assert release.human_size(512) == "512 B"
    assert release.human_size(1536) == "1.5 KiB"
    assert release.human_size(5 * 1024 * 1024) == "5.0 MiB"


def test_client_module_exposes_documented_base_url():
    assert gitflic_api.API_URL == "https://api.gitflic.ru"


def test_transport_wraps_network_error(monkeypatch):
    def fail(*args, **kwargs):
        raise api_common.urllib.error.URLError("boom")

    monkeypatch.setattr(api_common.urllib.request, "urlopen", fail)
    with pytest.raises(GitFlicError, match="сеть недоступна"):
        api_common.default_transport("GET", "https://x", {}, None)


def test_main_explains_token_problem(monkeypatch):
    def boom():
        raise GitFlicError(401, "https://api.gitflic.ru/x", "unauthorized")

    monkeypatch.setattr(release, "api_client", boom)
    monkeypatch.setattr("sys.argv", ["release.py", "--tag", "v0.0.5", "--list-releases"])
    with pytest.raises(SystemExit, match="PROJECT_READ"):
        release.main()


# ---------------------------------------------------------------------------
# Подпись релиза: манифест sha256 + detached-подпись GPG
# ---------------------------------------------------------------------------


def fake_ok(args, **kwargs):
    return subprocess.CompletedProcess(args, 0)


def test_write_sha256sums_is_sorted_and_checked_by_sha256sum(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "DIST_DIR", tmp_path)
    first = artifact(tmp_path, name="b-second.bin", content=b"two")
    second = artifact(tmp_path, name="a-first.bin", content=b"one")

    manifest = release.write_sha256sums([first, second])

    lines = manifest.read_text(encoding="utf-8").splitlines()
    assert [line.split("  ", 1)[1] for line in lines] == ["a-first.bin", "b-second.bin"]
    assert lines[0].startswith(hashlib.sha256(b"one").hexdigest())
    # формат обязан приниматься штатной проверкой
    check = subprocess.run(
        ["sha256sum", "-c", str(manifest)], cwd=tmp_path, capture_output=True, text=True
    )
    assert check.returncode == 0, check.stdout + check.stderr


def test_signature_section_empty_without_signature(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "DIST_DIR", tmp_path)
    artifact(tmp_path)  # манифеста и подписи нет

    assert release.signature_section() == ""


def test_signature_section_embeds_armor_and_fingerprint(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "DIST_DIR", tmp_path)
    manifest = release.write_sha256sums([artifact(tmp_path)])
    signature = release.sha256sums_signature_path()
    signature.write_text("-----BEGIN PGP SIGNATURE-----\nabc\n", encoding="utf-8")
    monkeypatch.setattr(release, "verify_signature", lambda m, s: "FPR123")

    section = release.signature_section()

    assert "<h3>Signature</h3>" in section
    assert "gpg --verify SHA256SUMS.asc SHA256SUMS" in section
    assert "sha256sum -c SHA256SUMS" in section
    assert "FPR123" in section
    assert manifest.name in section
    assert "BEGIN PGP SIGNATURE" in section


def test_sign_artifacts_dry_run_only_prints_plan(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(release, "DIST_DIR", tmp_path)
    path = artifact(tmp_path)
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "gpg_binary", lambda: "/usr/bin/gpg")

    release.sign_artifacts("v0.0.5-alpha", dry_run=True)

    out = capsys.readouterr().out
    assert "--detach-sign" in out
    assert not release.sha256sums_signature_path().exists()


def test_sign_artifacts_passes_key_and_verifies(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(release, "DIST_DIR", tmp_path)
    path = artifact(tmp_path)
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "gpg_binary", lambda: "/usr/bin/gpg")
    monkeypatch.setenv(release.GPG_KEY_ENV, "release@example.com")
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        release.sha256sums_signature_path().write_text("armor", encoding="utf-8")
        return fake_ok(cmd, **kwargs)

    monkeypatch.setattr(release, "run", fake_run)
    monkeypatch.setattr(release, "verify_signature", lambda m, s: "FPR123")

    release.sign_artifacts("v0.0.5-alpha")

    command = calls[0]
    assert command[0] == "/usr/bin/gpg"
    assert "--detach-sign" in command and "--armor" in command
    assert command[command.index("--local-user") + 1] == "release@example.com"
    assert command[-1] == str(release.sha256sums_path())
    assert "FPR123" in capsys.readouterr().out


def test_sign_artifacts_reports_gpg_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "DIST_DIR", tmp_path)
    path = artifact(tmp_path)
    monkeypatch.setattr(release, "collect_artifacts", lambda tag, archive_rejected=False: [path])
    monkeypatch.setattr(release, "gpg_binary", lambda: "/usr/bin/gpg")
    monkeypatch.delenv(release.GPG_KEY_ENV, raising=False)
    monkeypatch.setattr(release, "run", lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 2))

    with pytest.raises(SystemExit, match="gpg не подписал"):
        release.sign_artifacts("v0.0.5-alpha")


def test_sign_artifacts_without_gpg_explains_install(monkeypatch):
    monkeypatch.setattr(release.shutil, "which", lambda name: None)

    with pytest.raises(SystemExit, match="gnupg"):
        release.gpg_binary()


def test_release_description_includes_signature_section(monkeypatch):
    monkeypatch.setattr(release, "changelog_for", lambda tag: "abc1234 feat: x")
    monkeypatch.setattr(release, "signature_section", lambda: "<h3>Signature</h3>\nsig\n")

    description = release.release_description("v0.0.5-alpha")

    assert description.rstrip().endswith("sig")


# ---------------------------------------------------------------------------
# Живая проба собранного артефакта (шаг --build)
# ---------------------------------------------------------------------------


class FakeProcess:
    """Заглушка Popen: отдаёт заданный вывод и «завершается» сразу."""

    def __init__(self, output: str):
        self._output = output
        self.pid = 4242

    def communicate(self, timeout=None):
        return self._output, ""


def fake_popen(output: str, calls: list | None = None):
    def factory(command, **kwargs):
        if calls is not None:
            calls.append((command, kwargs))
        return FakeProcess(output)

    return factory


def test_smoke_config_is_minimal_logger(tmp_path):
    config = release.smoke_config(tmp_path / "smoke.json")
    payload = json.loads(config.read_text(encoding="utf-8"))

    assert payload["connections"] == []
    assert payload["components"] == [
        {"type": "monitor_logger", "name": release.SMOKE_COMPONENT}
    ]


def test_artifact_start_probe_skips_cross_target(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(release, "artifact_path", lambda tag, target: tmp_path / "x.exe")
    monkeypatch.setattr(release, "current_os", lambda: "linux")
    monkeypatch.setattr(release, "collect_artifacts", lambda *a, **k: [])
    monkeypatch.setattr(
        release.subprocess, "Popen", fake_popen("не должно запуститься")
    )

    release.verify_artifact_starts("v0.0.5-alpha", "windows")

    assert "кросс-артефакт" in capsys.readouterr().out


def test_artifact_start_probe_accepts_component_created(tmp_path, monkeypatch, capsys):
    path = artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin")
    monkeypatch.setattr(release, "artifact_path", lambda tag, target: path)
    monkeypatch.setattr(release, "current_os", lambda: "linux")
    calls: list = []
    output = (
        "2026-12-31 10:00:00,000:INFO:app.lib.host.components:"
        f"component {release.SMOKE_COMPONENT} created.\n"
    )
    monkeypatch.setattr(release.subprocess, "Popen", fake_popen(output, calls))

    release.verify_artifact_starts("v0.0.5-alpha", "linux")

    command, kwargs = calls[0]
    assert command[0] == str(path)
    assert "--allow-code" in command
    assert kwargs["start_new_session"] is True
    assert "старт с конфигом" in capsys.readouterr().out


def test_artifact_start_probe_fails_on_missing_module(tmp_path, monkeypatch):
    path = artifact(tmp_path, name="showtime-0.0.5.linux.x64.bin")
    monkeypatch.setattr(release, "artifact_path", lambda tag, target: path)
    monkeypatch.setattr(release, "current_os", lambda: "linux")
    output = (
        "Traceback (most recent call last):\n"
        "ModuleNotFoundError: No module named 'app.lib.component.monitor'\n"
    )
    monkeypatch.setattr(release.subprocess, "Popen", fake_popen(output))

    with pytest.raises(SystemExit, match="не стартует"):
        release.verify_artifact_starts("v0.0.5-alpha", "linux")


def test_build_runs_start_probe_for_each_target(monkeypatch):
    """--build проверяет и версию, и старт: проба вызывается на обе цели."""
    seen: list[tuple[str, str]] = []
    monkeypatch.setattr(release, "check_build_on_tag", lambda tag: None)
    monkeypatch.setattr(release, "run", lambda cmd, **kwargs: None)
    monkeypatch.setattr(
        release, "verify_artifact_version", lambda tag, target: seen.append(("version", target))
    )
    monkeypatch.setattr(
        release, "verify_artifact_starts", lambda tag, target: seen.append(("start", target))
    )

    release.build("v0.0.5-alpha")

    assert seen == [
        ("version", "linux"),
        ("start", "linux"),
        ("version", "windows"),
        ("start", "windows"),
    ]
