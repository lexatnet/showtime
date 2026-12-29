"""Пакет обмена и гейт согласия на код.

Проверяются: формат пакета и разрешение путей, отпечаток
``config.json`` + кодовых файлов, решение гейта согласия, read-only
метаданные пакета и подключение политики к компонентам.

Живые прогоны (показ слайдов пакета под xvfb, хеш метаданных) — в
``.tmp/live-check``; здесь только то, что проверяется без приложения.
"""

import hashlib
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.lib.code_policy import CodePolicy
from app.lib.component.metadata.json.component import JsonMetadataComponent
from app.lib.config.bundle import (
    CONFIG_NAME,
    METADATA_NAME,
    BundleError,
    config_fingerprint,
    is_bundle,
    load_bundle,
)
from app.lib.config.code_consent import (
    CodeConsentError,
    collect_code_files,
    resolve_code_policy,
)
from app.lib.config.config import Config
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.expressions import Script, script_from_config

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_BUNDLE = REPO_ROOT / "examples" / "bundle-basic"

HOOK_SOURCE = 'log("hook ran")\n'


# ---------------------------------------------------------------------
# вспомогательное


def make_args(config_file_path=EXAMPLE_BUNDLE, bundle=None, **kwargs):
    """Аргументы CLI для загрузки конфига/пакета."""
    defaults = dict(
        config_file_path=str(config_file_path),
        bundle=str(bundle) if bundle else None,
        gui=False,
        edit=False,
        calibrate=False,
        logging_level=None,
        allow_code=False,
        no_scripts=False,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def copy_example(tmp_path) -> Path:
    """Копия примера пакета в tmp: правки не задевают репозиторий."""
    target = tmp_path / "bundle"
    shutil.copytree(EXAMPLE_BUNDLE, target)
    return target


def read_config(bundle_dir: Path) -> dict:
    return json.loads((bundle_dir / CONFIG_NAME).read_text(encoding="utf-8"))


def write_config(bundle_dir: Path, data: dict) -> None:
    (bundle_dir / CONFIG_NAME).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def add_hook(
    bundle_dir: Path,
    name="hooks/on_after_metadata_loaded.py",
    hook_name="on_after_metadata_loaded",
) -> Path:
    """Положить в пакет файл хука и сослаться на него в конфиге.

    Имя хука по умолчанию — ``on_after_metadata_loaded``: ``queue``
    несовместима с selection-хуками, а наблюдательный разрешён.
    """
    hook_path = bundle_dir / name
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    hook_path.write_text(HOOK_SOURCE, encoding="utf-8")
    data = read_config(bundle_dir)
    for component in data["components"]:
        if component["type"] == "slides_stream":
            component["hooks"] = {hook_name: name}
    write_config(bundle_dir, data)
    return hook_path


# ---------------------------------------------------------------------
# формат пакета и пути


def test_example_bundle_is_a_bundle():
    assert is_bundle(EXAMPLE_BUNDLE)
    assert not is_bundle(EXAMPLE_BUNDLE / CONFIG_NAME)


def test_example_bundle_loads_and_resolves_paths():
    bundle = load_bundle(EXAMPLE_BUNDLE)
    assert bundle.format_version == 1
    assert bundle.root == EXAMPLE_BUNDLE.resolve()
    assert bundle.metadata_path == EXAMPLE_BUNDLE.resolve() / METADATA_NAME
    assert bundle.code_files == ()
    assert bundle.fingerprint
    by_type = {component["type"]: component for component in bundle.raw["components"]}
    slides_path = Path(by_type["slides_source_folder"]["path"])
    metadata_path = Path(by_type["metadata_json"]["path"])
    assert slides_path == bundle.root / "slides"
    assert metadata_path == bundle.root / METADATA_NAME
    assert slides_path.is_dir()
    assert "format_version" not in bundle.raw


def test_example_bundle_opens_as_config():
    config = Config(make_args(EXAMPLE_BUNDLE))
    assert config.bundle is not None
    assert config.code_files == []
    assert config.code_fingerprint is None
    assert config.code_manifest == []


def test_bundle_via_explicit_flag(tmp_path):
    """--bundle открывает пакет независимо от -c."""
    other = tmp_path / "unused.json"
    other.write_text("{}", encoding="utf-8")
    config = Config(make_args(config_file_path=other, bundle=EXAMPLE_BUNDLE))
    assert config.bundle is not None
    assert config.bundle.root == EXAMPLE_BUNDLE.resolve()


def test_missing_config_json(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(BundleError) as error:
        load_bundle(empty)
    assert CONFIG_NAME in str(error.value)


def test_missing_metadata_json(tmp_path):
    bundle = copy_example(tmp_path)
    (bundle / METADATA_NAME).unlink()
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert METADATA_NAME in str(error.value)


def test_missing_format_version(tmp_path):
    bundle = copy_example(tmp_path)
    data = read_config(bundle)
    data.pop("format_version")
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "format_version" in str(error.value)


def test_unknown_format_version(tmp_path):
    bundle = copy_example(tmp_path)
    data = read_config(bundle)
    data["format_version"] = 99
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "unsupported" in str(error.value)


def test_absolute_path_rejected(tmp_path):
    bundle = copy_example(tmp_path)
    data = read_config(bundle)
    for component in data["components"]:
        if component["type"] == "slides_source_folder":
            component["path"] = "/home/someone/photos"
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "absolute" in str(error.value)


def test_parent_escape_rejected(tmp_path):
    bundle = copy_example(tmp_path)
    data = read_config(bundle)
    for component in data["components"]:
        if component["type"] == "slides_source_folder":
            component["path"] = "../outside"
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "escapes" in str(error.value)


def test_symlink_escape_rejected(tmp_path):
    bundle = copy_example(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "slide.png").write_bytes(b"\x89PNG\r\n")
    (bundle / "linked").symlink_to(outside)
    data = read_config(bundle)
    for component in data["components"]:
        if component["type"] == "slides_source_folder":
            component["path"] = "linked"
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "escapes" in str(error.value)


def test_missing_slides_directory_rejected(tmp_path):
    bundle = copy_example(tmp_path)
    shutil.rmtree(bundle / "slides")
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "does not exist" in str(error.value)


# ---------------------------------------------------------------------
# кодовые файлы и отпечаток


def test_code_file_inside_bundle_is_collected(tmp_path):
    bundle = copy_example(tmp_path)
    add_hook(bundle)
    loaded = load_bundle(bundle)
    assert len(loaded.code_files) == 1
    hook = loaded.code_files[0]
    assert hook == (bundle / "hooks" / "on_after_metadata_loaded.py").resolve()
    assert loaded.has_code
    manifest = loaded.manifest()
    assert len(manifest) == 1
    assert "hooks/on_after_metadata_loaded.py" in manifest[0]


def test_code_file_outside_bundle_rejected(tmp_path):
    bundle = copy_example(tmp_path)
    (tmp_path / "evil.py").write_text(HOOK_SOURCE, encoding="utf-8")
    data = read_config(bundle)
    for component in data["components"]:
        if component["type"] == "slides_stream":
            component["hooks"] = {"on_recept_beat": "../evil.py"}
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "escapes" in str(error.value)


def test_missing_code_file_rejected(tmp_path):
    bundle = copy_example(tmp_path)
    data = read_config(bundle)
    for component in data["components"]:
        if component["type"] == "slides_stream":
            component["hooks"] = {"on_recept_beat": "hooks/missing.py"}
    write_config(bundle, data)
    with pytest.raises(BundleError) as error:
        load_bundle(bundle)
    assert "does not exist" in str(error.value)


def test_shortcut_script_is_code(tmp_path):
    bundle = copy_example(tmp_path)
    script_path = bundle / "scripts" / "go.py"
    script_path.parent.mkdir()
    script_path.write_text("display_next_slide()\n", encoding="utf-8")
    data = read_config(bundle)
    for component in data["components"]:
        if component["type"] == "ui_main":
            component["main_window"]["shortcuts"].append(
                {"trigger": "N", "action": None, "script": "scripts/go.py"}
            )
    write_config(bundle, data)
    loaded = load_bundle(bundle)
    assert loaded.code_files == (script_path.resolve(),)


def test_fingerprint_is_stable_and_content_bound(tmp_path):
    bundle = copy_example(tmp_path)
    hook = add_hook(bundle)
    first = load_bundle(bundle)
    second = load_bundle(bundle)
    assert first.fingerprint == second.fingerprint

    hook.write_text('log("changed")\n', encoding="utf-8")
    after_code = load_bundle(bundle)
    assert after_code.fingerprint != first.fingerprint

    data = read_config(bundle)
    data["components"][0]["slides_extensions"] = ["png", "jpg"]
    write_config(bundle, data)
    after_config = load_bundle(bundle)
    assert after_config.fingerprint != after_code.fingerprint


def test_config_fingerprint_ignores_code_file_order(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text("{}", encoding="utf-8")
    one = tmp_path / "a.py"
    two = tmp_path / "b.py"
    one.write_text("x = 1\n", encoding="utf-8")
    two.write_text("y = 2\n", encoding="utf-8")
    assert config_fingerprint(config_path, [one, two]) == config_fingerprint(
        config_path, [two, one]
    )


def test_plain_config_code_files_collected(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    raw = {
        "components": [
            {"type": "slides_stream", "hooks": {"on_recept_beat": str(hook)}},
            {
                "type": "ui_main",
                "main_window": {"shortcuts": [{"script": str(hook)}]},
            },
        ]
    }
    assert collect_code_files(raw) == [hook.resolve()]


# ---------------------------------------------------------------------
# политика исполнения кода и гейт согласия


def test_policy_allows_inline_and_files_by_default():
    policy = CodePolicy()
    assert policy.allows_script("log('inline')")
    assert policy.allows_script("/tmp/hook.py")
    assert not policy.restricted


def test_policy_restricted_blocks_files_only():
    policy = CodePolicy(allow_files=False, reason="declined")
    assert not policy.allows_script("/tmp/hook.py")
    assert policy.allows_script("log('inline')")
    assert policy.restricted


def test_policy_no_scripts_blocks_everything():
    policy = CodePolicy(allow_files=False, allow_scripts=False, reason="--no-scripts")
    assert not policy.allows_script("/tmp/hook.py")
    assert not policy.allows_script("log('inline')")
    assert not policy.restricted


def test_script_from_config_respects_policy(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    assert script_from_config(str(hook)) is not None
    assert script_from_config(str(hook), CodePolicy(allow_files=False)) is None
    assert script_from_config("log(1)", CodePolicy(allow_files=False, allow_scripts=False)) is None
    inline = script_from_config("log(1)", CodePolicy(allow_files=False))
    assert isinstance(inline, Script)
    assert script_from_config("") is None


def test_consent_not_needed_without_code():
    policy = resolve_code_policy(
        code_files=[],
        fingerprint=None,
        no_scripts=False,
        allow_code=False,
        trusted=False,
        ask=None,
    )
    assert policy.allow_files and policy.allow_scripts
    assert policy.reason == "no code"


def test_no_scripts_wins_over_allow_code(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    policy = resolve_code_policy(
        code_files=[hook],
        fingerprint="abc",
        no_scripts=True,
        allow_code=True,
        trusted=True,
        ask=lambda text: True,
    )
    assert not policy.allow_scripts
    assert not policy.allow_files
    assert policy.reason == "--no-scripts"


def test_allow_code_skips_prompt(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")

    def ask(_text):  # pragma: no cover — не должен вызываться
        raise AssertionError("prompt must not be shown with --allow-code")

    policy = resolve_code_policy(
        code_files=[hook],
        fingerprint="abc",
        no_scripts=False,
        allow_code=True,
        trusted=False,
        ask=ask,
    )
    assert policy.allow_files and policy.allow_scripts
    assert policy.fingerprint == "abc"
    assert policy.reason == "--allow-code"


def test_trusted_location_skips_prompt(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    policy = resolve_code_policy(
        code_files=[hook],
        fingerprint="abc",
        no_scripts=False,
        allow_code=False,
        trusted=True,
        ask=None,
    )
    assert policy.allow_files
    assert policy.reason == "trusted location"


def test_consent_declined_is_restricted(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    policy = resolve_code_policy(
        code_files=[hook],
        fingerprint="abc",
        no_scripts=False,
        allow_code=False,
        trusted=False,
        manifest=["  hook.py  (11 B)"],
        ask=lambda text: False,
    )
    assert policy.restricted
    assert policy.fingerprint == "abc"


def test_consent_granted_allows_files(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    seen: list[str] = []

    def ask(text):
        seen.append(text)
        return True

    policy = resolve_code_policy(
        code_files=[hook],
        fingerprint="abc",
        no_scripts=False,
        allow_code=False,
        trusted=False,
        manifest=["  hook.py  (11 B)"],
        ask=ask,
    )
    assert policy.allow_files and policy.allow_scripts
    assert policy.reason == "consent granted"
    assert "hook.py" in seen[0]


def test_no_prompt_available_is_explicit_error(tmp_path):
    hook = tmp_path / "hook.py"
    hook.write_text(HOOK_SOURCE, encoding="utf-8")
    with pytest.raises(CodeConsentError) as error:
        resolve_code_policy(
            code_files=[hook],
            fingerprint="abc",
            no_scripts=False,
            allow_code=False,
            trusted=False,
            manifest=["  hook.py  (11 B)"],
            ask=None,
        )
    report = str(error.value)
    assert "hook.py" in report
    assert "--allow-code" in report
    assert "--no-scripts" in report


# ---------------------------------------------------------------------
# политика доходит до компонентов


def test_config_apply_code_policy_reaches_components():
    config = Config(make_args(EXAMPLE_BUNDLE))
    policy = CodePolicy(allow_files=False, reason="consent declined")
    config.apply_code_policy(policy)
    stream = next(c for c in config.components if hasattr(c, "code") and c.code)
    assert stream.code is policy
    ui = next(c for c in config.components if getattr(c, "main_window", None) is not None)
    assert ui.main_window.code is policy


def test_bundle_metadata_is_read_only(tmp_path):
    bundle = copy_example(tmp_path)
    config = Config(make_args(bundle))
    metadata = next(c for c in config.components if isinstance(c, JsonMetadataComponentConfig))
    assert metadata.read_only is True
    assert metadata.base_path == str(bundle.resolve())


def test_read_only_metadata_does_not_write(tmp_path):
    metadata_file = tmp_path / "metadata.json"
    metadata_file.write_text("[]", encoding="utf-8")
    before = metadata_file.read_bytes()
    component = JsonMetadataComponent(
        parent=None,
        component_config=JsonMetadataComponentConfig(
            name="meta", type="metadata_json", path=str(metadata_file), read_only=True
        ),
    )
    from app.lib.dto.component.metadata import Metadata

    component.set_metadata(metas=[Metadata(id="slide.png", tags=["t"], rate=5)])
    assert metadata_file.read_bytes() == before


def test_writable_metadata_saves(tmp_path):
    metadata_file = tmp_path / "metadata.json"
    metadata_file.write_text("[]", encoding="utf-8")
    component = JsonMetadataComponent(
        parent=None,
        component_config=JsonMetadataComponentConfig(
            name="meta", type="metadata_json", path=str(metadata_file)
        ),
    )
    from app.lib.dto.component.metadata import Metadata

    component.set_metadata(metas=[Metadata(id="slide.png", tags=["t"], rate=5)])
    saved = json.loads(metadata_file.read_text(encoding="utf-8"))
    assert saved and saved[0]["id"] == "slide.png"


def test_bundle_metadata_ids_resolve_relative_to_root(tmp_path):
    bundle = copy_example(tmp_path)
    config = Config(make_args(bundle))
    metadata = next(c for c in config.components if isinstance(c, JsonMetadataComponentConfig))
    component = JsonMetadataComponent(parent=None, component_config=metadata)
    slide = str(bundle.resolve() / "slides" / "s01.png")
    found = component.get_metadata(ids=[slide])
    assert found and found[0].tags == ["promo"]
    assert component.metadata_read_only is True


def test_bundle_docks_layout_is_not_saved(tmp_path):
    bundle = copy_example(tmp_path)
    config = Config(make_args(bundle))
    before = (bundle / CONFIG_NAME).read_bytes()
    config.save_docks_layout("main-ui", dock_state="AAAA", overlay_visible=True)
    assert (bundle / CONFIG_NAME).read_bytes() == before


def test_bundle_fingerprint_contains_code_hash(tmp_path):
    bundle = copy_example(tmp_path)
    hook = add_hook(bundle)
    config = Config(make_args(bundle))
    assert config.code_files == [hook.resolve()]
    expected = hashlib.sha256(b"showtime-config-fingerprint-v1\n").hexdigest()
    assert config.code_fingerprint is not None
    assert config.code_fingerprint != expected
    assert any("on_after_metadata_loaded.py" in line for line in config.code_manifest)
