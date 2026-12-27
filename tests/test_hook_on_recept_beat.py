"""Хук `hooks/on_recept_beat.script.py`: решение по origin/source, не по акценту.

У распознанного бита `pattern_accent` — энергия онсета, клампится в 1 и
проходит старую проверку `accent < 1`, поэтому хук двигал слайд от детекции.
Теперь хук отсекает всё, что не порождено таймлайном, и оставляет правило
«сильная доля = accent == 1».
"""

from pathlib import Path

import pytest

from app.lib.expressions import Script

HOOK_PATH = Path(__file__).resolve().parent.parent / "hooks" / "on_recept_beat.script.py"


@pytest.fixture(name="hook")
def hook_fixture() -> Script:
    return Script(str(HOOK_PATH))


def _run(hook: Script, origin: str, accent: float, source: str = "main-beats-stream"):
    calls: list[tuple[str, str | None]] = []
    values = {
        "beat.origin": origin,
        "beat.source": source,
        "beat.pattern_accent": accent,
    }
    hook.exec(
        context={
            "load_from_context": values.get,
            "log": lambda message: calls.append(("log", message)),
            "set_next_slide": lambda: calls.append(("next", None)),
            "emit_current_slide": lambda: calls.append(("emit", None)),
        }
    )
    return calls


def _actions(calls: list[tuple[str, str | None]]) -> list[str]:
    return [name for name, _ in calls if name != "log"]


def _messages(calls: list[tuple[str, str | None]]) -> str:
    return "\n".join(text or "" for name, text in calls if name == "log")


def test_strong_timeline_beat_advances_slide(hook: Script):
    calls = _run(hook, origin="timeline", accent=1.0)

    assert _actions(calls) == ["next", "emit"]
    assert "Strong beat: source=main-beats-stream" in _messages(calls)


def test_weak_timeline_beat_is_skipped(hook: Script):
    calls = _run(hook, origin="timeline", accent=0.5)

    assert _actions(calls) == []
    assert "weak part" in _messages(calls)


def test_detected_beat_with_full_accent_is_skipped(hook: Script):
    """Регресс: энергия онсета 1.0 больше не двигает слайд."""
    calls = _run(hook, origin="audio", accent=1.0, source="main-audio-stream")

    assert _actions(calls) == []
    assert "origin=audio, source=main-audio-stream" in _messages(calls)


def test_second_timeline_is_distinguished_by_source(hook: Script):
    """Имя источника доходит до скрипта: при двух таймлайнах это единственный признак."""
    calls = _run(hook, origin="timeline", accent=1.0, source="second-beats-stream")

    assert _actions(calls) == ["next", "emit"]
    assert "source=second-beats-stream" in _messages(calls)
