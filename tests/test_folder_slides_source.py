"""FolderSlidesSourceComponent: асинхронная загрузка, дроп устаревшего прогона."""

import time
from pathlib import Path

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.slides_source import SlidesSourceState
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.envelope import unwrap


def _spin_events(timeout_s: float = 2.0) -> None:
    """Крутить event loop до завершения worker'а (он асинхронный)."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def _make_component(tmp_path: Path, qapp, count: int = 3):
    from app.lib.channel.connection_role import ConnectionRole
    from app.lib.component.slides_source.folder.component import (
        FolderSlidesSourceComponent,
    )
    from app.lib.dto.component.slides_source.folder.config import (
        FolderSlidesSourceComponentConfig,
    )

    slides_dir = tmp_path / "photos"
    slides_dir.mkdir()
    for i in range(count):
        (slides_dir / f"a{i}.jpg").write_text("", encoding="utf-8")
    config = FolderSlidesSourceComponentConfig(
        type=ComponentType.SLIDES_SOURCE_FOLDER,
        name="src",
        path=str(slides_dir),
        slides_extensions=["jpg"],
        hooks={},
    )
    component = FolderSlidesSourceComponent(parent=None, component_config=config)
    # канал готов к отправке после линковки — эмулируем связку с линком
    from app.lib.channel.slides_source import SlidesSourceChannel

    link = SlidesSourceChannel(parent=None, objectName="link")
    link.connect_source_channel(component.slides_source_channel)
    link.mark_linking_complete()
    return component, slides_dir


def test_get_slides_answers_loading_then_ready_with_slides(tmp_path, qapp):
    component, slides_dir = _make_component(tmp_path, qapp)
    channel = component.slides_source_channel
    states: list[SlidesSourceState] = []
    packages: list[int] = []
    channel.signal_state.connect(lambda env: states.append(unwrap(env).state))
    channel.signal_slides.connect(lambda env: packages.append(len(unwrap(env).slides)))

    channel.signal_get_slides.emit()
    # LOADING приходит синхронно; READY — из worker'а. Быстрый worker может
    # успеть доставить результат до первого processEvents — тогда обе
    # записи уже в списке, что тоже корректно.
    QCoreApplication.processEvents()
    assert states in ([SlidesSourceState.LOADING],
                      [SlidesSourceState.LOADING, SlidesSourceState.READY])
    _spin_events()
    assert states == [SlidesSourceState.LOADING, SlidesSourceState.READY]
    assert packages == [3]


def test_get_slides_drops_stale_result(tmp_path, qapp):
    component, slides_dir = _make_component(tmp_path, qapp)
    channel = component.slides_source_channel
    packages: list[int] = []
    channel.signal_slides.connect(lambda env: packages.append(len(unwrap(env).slides)))

    # два запроса подряд; устаревший результат первого должен быть отброшен
    channel.signal_get_slides.emit()
    channel.signal_get_slides.emit()
    _spin_events()

    assert packages == [3]


def test_load_synchronous_helper(tmp_path, qapp):
    component, slides_dir = _make_component(tmp_path, qapp, count=2)
    slides = component.load()
    assert [slide.path for slide in slides] == [
        str(slides_dir / "a0.jpg"),
        str(slides_dir / "a1.jpg"),
    ]
