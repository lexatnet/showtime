"""Регрессия: единый источник метаданных слайда.

MainUIComponent больше не хранит свою копию _slide_metadata — он читает
и пишет состояние окна напрямую. Проверяем полный путь: запись через
компонент меняет состояние ОКНА, а не только дубликат компонента
(регрессия рассинхрона двух хранилищ при круговом сигнале).
"""

import pytest

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


@pytest.fixture
def ui(qapp):
    """UI-компонент с окном; фиксстура держит ссылку весь тест."""
    ui = MainUIComponent(
        parent=None,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    return ui


def test_set_metadata_updates_window_state(ui):
    """Запись через компонент кладёт метаданные в состояние окна."""
    meta = Metadata(id="/tmp/slide.png")
    ui.slide_metadata = meta
    assert ui.ui_main_window.slide_metadata is meta


def test_unset_metadata_clears_window_state(ui):
    """Сброс через компонент очищает состояние окна."""
    ui.slide_metadata = Metadata(id="/tmp/slide.png")
    ui.slide_metadata = None
    assert ui.ui_main_window.slide_metadata is None


def test_component_reads_window_state(ui):
    """Чтение через компонент возвращает то, что лежит в окне."""
    meta = Metadata(id="/tmp/slide.png")
    ui.ui_main_window.set_slide_metadata(meta)
    assert ui.slide_metadata is meta


def test_no_duplicate_signal_roundtrip(ui):
    """Setter окна не эмитит signal_slide_metadata обратно (нет цикла)."""
    received: list[Metadata | None] = []
    ui.ui_main_window.signal_slide_metadata.connect(
        lambda m: received.append(m)
    )
    ui.slide_metadata = Metadata(id="/tmp/slide.png")
    assert received == []
