"""Главное окно приложения Showtime: отображение слайдов и статусных виджетов."""

import base64
import binascii
from contextlib import contextmanager
from logging import Logger, LoggerAdapter, getLogger
from typing import Iterator, List, cast

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QByteArray, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QCloseEvent,
    QResizeEvent,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QStackedLayout,
    QWidget,
)

from app.lib.channel.beats_stream_control import BeatsStreamControlStateData
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlActionData,
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.slides_stream_control import SlidesStreamControlStateData
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDockWidgetConfig,
    MainUIMainWindowConfig,
    MainUIWidgetType,
)

from .beat_info import BeatInfo
from .bpm_info import BpmInfo
from .display import Display
from .dock_factory import DOCK_TITLES_BY_TYPE, DockFactory
from .form_panels import SlideMetadataForm
from .fullscreen_controller import FullscreenController
from .overlay import Overlay
from .overlay_factory import OverlayFactory
from .shortcut_engine import ShortcutEngine
from .slides_stream_info import SlidesStreamInfo
from .status import Status
from .tags_controller import TagsController
from .waveform_info import WaveformInfo


# pylint: disable-next=too-many-instance-attributes,too-many-public-methods
class MainWindow(QMainWindow):
    """Главное окно приложения: показ слайдов, оверлей и горячие клавиши.

    Окно эмитит сигналы пользовательских действий (пауза, тап-темпо,
    навигация по слайдам и битам, метаданные), которые подключаются
    компонентом :class:`MainUIComponent` к соответствующим каналам.
    """

    signal_toggle_pause = Signal()
    signal_slide_metadata = Signal(Metadata)
    signal_unset_slide_metadata = Signal()
    signal_set_slide_metadata = Signal(Metadata)
    signal_display_next_slide = Signal()
    signal_display_previous_slide = Signal()
    signal_tap = Signal()
    signal_reset_tap = Signal()
    signal_timeline_action = Signal(BeatsStreamTimelineControlActionData)

    signal_exit = Signal()

    def __init__(
        self,
        logger: Logger | LoggerAdapter = getLogger(__name__),
        config: MainUIMainWindowConfig | None = None,
    ) -> None:
        """Инициализировать окно и построить интерфейс.

        Args:
            logger: Логгер компонента (может быть адаптером).
            config: Конфигурация главного окна (оверлей, шорткаты).
        """
        super().__init__()
        self.logger = logger
        self.config = config
        self._main_layout = QStackedLayout()
        self._overlay: Overlay | None = None
        self._display: Display | None = None
        self._central_widget: QWidget | None = None
        self._slide_metadata: Metadata | None = None
        self.beat_info_widget: BeatInfo | None = None
        self.bpm_info_widget: BpmInfo | None = None
        self.slides_stream_info_widget: SlidesStreamInfo | None = None
        self.waveform_info_widget: WaveformInfo | None = None
        self.slide_metadata_form_widget: SlideMetadataForm | None = None
        self.docks: dict[str, QDockWidget] = {}
        self.overlay_visible: bool = True
        self._overlay_factory = OverlayFactory(self)
        self._dock_factory = DockFactory(self, self._overlay_factory)
        self._fullscreen_controller = FullscreenController(self)
        self._shortcut_engine = ShortcutEngine(self, self, config)
        self._tags_controller = TagsController(self, logger)
        self.slide: Slide | None = None
        self._status = Status.IDLE

        self.signal_slide_metadata.connect(self.set_slide_metadata)
        self.signal_unset_slide_metadata.connect(lambda: self.set_slide_metadata(None))

        self.initUI()

    def initUI(self) -> None:  # pylint: disable=invalid-name
        """Настроить заголовок, основное представление, шорткаты и размер."""
        self.setWindowTitle(self.main_window_title)
        self.init_main_view()
        self.build_docks_menu()

        self._shortcut_engine.create_shortcuts()
        self.showMaximized()

    def init_main_view(self) -> None:
        """Добавить отображение слайдов и оверлей в основной стек layout."""
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        self._central_widget = QWidget(self)
        self.setCentralWidget(self._central_widget)
        self._central_widget.setLayout(self._main_layout)

        self._display = Display(self.config.display if self.config else None)
        self._main_layout.addWidget(self._display.view)

        if self.config and self.config.overlay is not None:
            self._overlay = self._overlay_factory.create(self.config.overlay)
            self._main_layout.addWidget(self._overlay)
            self._main_layout.setCurrentIndex(1)

        # dock-панели строятся ПОСЛЕ оверлея (и независимо от него):
        # Display остаётся центральным, оверлей остаётся в стеке над ним
        if self.config and self.config.docks is not None:
            self.docks = self._dock_factory.create_docks(self.config.docks)
            self.overlay_visible = self.config.docks.overlay_visible
            # сохранённая раскладка (base64 saveState) восстанавливается
            # СТРОГО после создания всех доков — иначе панели теряются
            self._restore_dock_state()

        # единый реестр виджетов (оверлей + доки) -> cast-поля для проброса
        registry = self._overlay_factory.widget_registry
        self.beat_info_widget = cast(BeatInfo | None, registry.get("beat_info"))
        self.bpm_info_widget = cast(BpmInfo | None, registry.get("bpm_info"))
        self.slides_stream_info_widget = cast(
            SlidesStreamInfo | None, registry.get("slides_stream_info")
        )
        self.waveform_info_widget = cast(
            WaveformInfo | None, registry.get("waveform_info")
        )
        self.slide_metadata_form_widget = cast(
            SlideMetadataForm | None, registry.get("slide_metadata_form")
        )
        if self.slide_metadata_form_widget is not None:
            self.slide_metadata_form_widget.set_save_callback(self.push_slide_metadata)
            self.slide_metadata_form_widget.on_slide_metadata(self._slide_metadata)

        # стартовое состояние видимости оверлея (после заполнения реестра)
        if self._overlay is not None and not self.overlay_visible:
            self._overlay.setVisible(False)

    def _restore_dock_state(self) -> None:
        """Восстановить раскладку доков из конфига (base64 saveState).

        Мусорный dock_state (restoreState вернул False) молча оставляет
        дефолтную раскладку из widget-списка — конфиг не ломается.
        """
        assert self.config is not None and self.config.docks is not None
        dock_state = self.config.docks.dock_state
        if not dock_state:
            return
        try:
            raw = base64.b64decode(dock_state, validate=True)
        except (ValueError, binascii.Error):
            self.logger.warning("dock_state is not valid base64 — default layout kept")
            return
        if not self.restoreState(raw):
            self.logger.warning("dock_state restore failed — default layout kept")

    def collect_dock_state(self) -> str | None:
        """Текущая раскладка доков: base64 saveState (None — без docks)."""
        if not self.docks:
            return None
        raw = self.saveState()  # QByteArray
        payload = bytes(QByteArray(raw).data())
        return base64.b64encode(payload).decode("ascii")

    def rebuild_overlay(self, overlay_config) -> Overlay:
        """Пересобрать оверлей из DTO-конфига (редактор оверлея, этап A4.5).

        Старый оверлей снимается со стека (без удаления — виджеты живут
        в реестре фабрики), новый строится фабрикой; cast-поля проброса
        обновляются.
        """
        if self._overlay is not None:
            self._main_layout.removeWidget(self._overlay)
            self._overlay.setParent(None)
        new_overlay = self._overlay_factory.create(overlay_config)
        self._main_layout.addWidget(new_overlay)
        self._main_layout.setCurrentWidget(new_overlay)
        self._overlay = new_overlay
        if not self.overlay_visible:
            new_overlay.setVisible(False)
        self._sync_registry_fields()
        return new_overlay

    def apply_overlay_config(self, overlay_config) -> None:
        """Применить правки редактора оверлея к окну (DTO + пересборка)."""
        if self.config is not None:
            self.config.overlay = overlay_config
        self.rebuild_overlay(overlay_config)

    @property
    def main_layout(self) -> QStackedLayout:
        """Основной стековый layout окна (создаётся в init_main_view)."""
        return self._main_layout

    @property
    def central_widget(self) -> QWidget:
        """Центральный виджет окна."""
        assert self._central_widget is not None
        return self._central_widget

    @property
    def overlay(self) -> Overlay | None:
        """Оверлей с инфо-виджетами (None, если не задан в конфиге)."""
        return self._overlay

    @property
    def display(self) -> Display:
        """Виджет отображения слайдов (создаётся в init_main_view)."""
        assert self._display is not None
        return self._display

    def show_tags_dialog(self) -> None:
        """Редактировать теги слайда: панель, если размещена, иначе модально."""
        if self.slide_metadata is None:
            self.logger.warning("cant tag  missing metadata")
            return
        if self._form_shows_tags():
            return  # панель/оверлей уже показывает форму — модальный не нужен
        self._tags_controller.show_tags_dialog(self.slide_metadata)

    def _form_shows_tags(self) -> bool:
        """True, если форма метаданных размещена (панель или оверлей).

        Форма, не помещённая ни в dock-панель, ни в оверлей, показывается
        модально (этап A6); при размещении модальный вызов не срабатывает.
        """
        form = self.slide_metadata_form_widget
        if form is None:
            return False
        if "slide_metadata_form" in self.docks:
            return True
        # форма в оверлее: parent — AreasLayout-секция (или сам оверлей);
        # поднимаемся до совпадения с оверлеем
        parent = form.parentWidget()
        while parent is not None:
            if parent is self._overlay:
                return True
            parent = parent.parentWidget()
        return False

    @property
    def tags_suggestions(self) -> List[str]:
        """Подсказки тегов (владелец — TagsController)."""
        return self._tags_controller.suggestions

    def on_all_tags(self, tags: List[str]) -> None:
        """Загрузить базовые подсказки тегов из хранилища метаданных."""
        self._tags_controller.set_base_tags(tags)

    def vote_slide(self) -> None:
        """Модально запросить оценку слайда и сохранить её в метаданных."""
        if self.slide_metadata is None:
            self.logger.warning("cant vote missing metadata")
            return
        self._tags_controller.vote_slide(self.slide_metadata)

    def tap_tempo(self) -> None:
        """Эмитить сигнал тапа для определения темпа."""
        self.signal_tap.emit()

    def reset_tap_tempo(self) -> None:
        """Эмитить сигнал сброса тап-темпо."""
        self.signal_reset_tap.emit()

    def enter_fullscreen(self) -> None:
        """Развернуть окно на весь экран с вариантом по умолчанию (делегат)."""
        self._fullscreen_controller.enter_fullscreen()

    def enter_fullscreen_clean(self) -> None:
        """Полный экран «чистый показ»: дисплей + оверлей, доки скрыты."""
        self._fullscreen_controller.enter_fullscreen_clean()

    def enter_fullscreen_panels(self) -> None:
        """Полный экран «с панелями»: dock-панели видимы."""
        self._fullscreen_controller.enter_fullscreen_panels()

    def exit_fullscreen(self) -> None:
        """Вернуть окно в развёрнутый (maximized) режим (делегат)."""
        self._fullscreen_controller.exit_fullscreen()

    def toggle_fullscreen(self) -> None:
        """Переключить полноэкранный режим (делегат)."""
        self._fullscreen_controller.toggle_fullscreen()

    def toggle_overlay(self) -> None:
        """Показать/скрыть оверлей над дисплеем (Display не затрагивается)."""
        if self._overlay is None:
            self.logger.debug("toggle_overlay: overlay не задан в конфиге")
            return
        self._overlay.setVisible(not self._overlay.isVisible())
        self.overlay_visible = self._overlay.isVisible()

    # --------------------------- меню панелей ---------------------------

    def build_docks_menu(self) -> None:
        """Меню «Панели»: чекбокс на каждую dock-панель (добавить/убрать)."""
        if self.config is None or self.config.docks is None:
            return
        menu = self.menuBar().addMenu("&Панели")
        menu.setObjectName("docks_menu")
        for widget_type in DOCK_TITLES_BY_TYPE:
            title = DOCK_TITLES_BY_TYPE[widget_type]
            action = menu.addAction(title)
            assert action is not None
            action.setCheckable(True)
            action.setObjectName(f"docks_menu/{widget_type.value}")
            action.setChecked(widget_type.value in self.docks)
            action.toggled.connect(
                lambda checked, wt=widget_type: self.toggle_dock(checked, wt)
            )

    def toggle_dock(self, add: bool, widget_type: MainUIWidgetType) -> None:
        """Добавить или убрать dock-панель по выбору в меню.

        При добавлении отсутствующей в конфиге записи она создаётся
        (зона right по умолчанию) — далее dock_state перезапишет
        размещение при закрытии окна.

        Args:
            add: True — добавить панель, False — убрать.
            widget_type: тип инфо-виджета панели.
        """
        assert self.config is not None and self.config.docks is not None
        if add:
            if widget_type.value in self.docks:
                return
            dock_config = next(
                (w for w in self.config.docks.widgets if w.type == widget_type),
                None,
            )
            if dock_config is None:
                dock_config = MainUIDockWidgetConfig(
                    type=widget_type, area=MainUIDockArea.RIGHT
                )
                self.config.docks.widgets.append(dock_config)
            dock = self._dock_factory.add_dock(dock_config)
            if dock is not None:
                dock.setVisible(True)
                self._sync_registry_fields()
        else:
            self._dock_factory.remove_dock(widget_type)
            self.config.docks.widgets = [
                w for w in self.config.docks.widgets if w.type != widget_type
            ]
            self._sync_registry_fields()

    def _sync_registry_fields(self) -> None:
        """Обновить cast-поля проброса после изменения набора доков.

        Виджет числится пробрасываемым, если он размещён в dock-панели
        ИЛИ в оверлее (общий реестр фабрики переживает удаление панели).
        """
        registry = self._overlay_factory.widget_registry
        self.beat_info_widget = self._registry_or_none(registry, "beat_info")
        self.bpm_info_widget = self._registry_or_none(registry, "bpm_info")
        self.slides_stream_info_widget = self._registry_or_none(
            registry, "slides_stream_info"
        )
        self.waveform_info_widget = self._registry_or_none(registry, "waveform_info")
        form = self._registry_or_none(registry, "slide_metadata_form")
        self.slide_metadata_form_widget = cast(SlideMetadataForm | None, form)
        if form is not None and self.slide_metadata_form_widget is not None:
            self.slide_metadata_form_widget.set_save_callback(self.push_slide_metadata)

    def _registry_or_none(self, registry: dict, key: str):
        """Виджет реестра, если он реально размещён (панель или оверлей)."""
        widget = registry.get(key)
        if widget is None:
            return None
        # в dock-панели (панель существует) или в оверлее (виден в стеке)
        if key in self.docks:
            return widget
        # форма/виджет в секции оверлея: поднимаемся до совпадения с оверлеем
        overlay = self._overlay
        parent = widget.parentWidget()
        while parent is not None:
            if parent is overlay:
                return widget
            parent = parent.parentWidget()
        return None

    def resizeEvent(self, event: QResizeEvent) -> None:  # pylint: disable=invalid-name
        """Пробросить изменение размера окна в отображение слайдов.

        Args:
            event: Qt-событие изменения размера.
        """
        self.display.resizeEvent(event)

    def cancel_action(self) -> None:
        """Выйти из полноэкранного режима (действие Cancel)."""
        if self._fullscreen_controller.is_fullscreen:
            self.exit_fullscreen()

    def display_slide(self, slide: Slide) -> None:
        """Запомнить слайд и показать его в отображении.

        Args:
            slide: Слайд для показа.
        """
        self.slide = slide
        self.display.display_slide(slide)

    def closeEvent(self, event: QCloseEvent) -> None:  # pylint: disable=invalid-name
        """Сохранить раскладку доков в конфиг-объект и эмитить сигнал выхода.

        dock_state/overlay_visible пишутся в self.config (DTO окна);
        запись конфиг-файла выполняет компонент по signal_exit (этап A5).

        Args:
            event: Qt-событие закрытия.
        """
        if self.config is not None and self.config.docks is not None:
            self.config.docks.dock_state = self.collect_dock_state()
            self.config.docks.overlay_visible = self.overlay_visible
        self.signal_exit.emit()
        return super().closeEvent(event)

    def toggle_pause(self) -> None:
        """Эмитить сигнал паузы/возобновления битов."""
        self.signal_toggle_pause.emit()

    def display_next_slide(self) -> None:
        """Эмитить сигнал показа следующего слайда."""
        self.signal_display_next_slide.emit()

    def display_previous_slide(self) -> None:
        """Эмитить сигнал показа предыдущего слайда."""
        self.signal_display_previous_slide.emit()

    def _emit_timeline_action(self, action: BeatsStreamTimelineControlAction) -> None:
        """Эмитить команду таймлайну битов (общий хелпер методов ниже).

        Args:
            action: Команда таймлайна.
        """
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(action=action)
        )

    def reset_beat_progress(self) -> None:
        """Эмитить команду сброса прогресса бита."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.RESET_BEAT)

    def next_beat(self) -> None:
        """Эмитить команду перехода к следующему биту."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.NEXT_BEAT)

    def prev_beat(self) -> None:
        """Эмитить команду перехода к предыдущему биту."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.PREV_BEAT)

    def reset_pattern_progress(self) -> None:
        """Эмитить команду сброса прогресса паттерна."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.RESET_PATTERN)

    def next_pattern(self) -> None:
        """Эмитить команду перехода к следующему паттерну."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.NEXT_PATTERN)

    def prev_pattern(self) -> None:
        """Эмитить команду перехода к предыдущему паттерну."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.PREV_PATTERN)

    @property
    def status(self) -> Status:
        """Текущий статус главного окна."""
        return self._status

    @status.setter
    def status(self, value: Status) -> None:
        """Установить статус и обновить заголовок окна при изменении."""
        if self._status != value:
            self._status = value
            self.setWindowTitle(self.main_window_title)

    @Slot(Status)
    def update_status(self, value: Status) -> None:
        """Слот обновления статуса окна.

        Args:
            value: Новый статус.
        """
        self.status = value

    @property
    def main_window_title(self) -> str:
        """Заголовок окна с текущим статусом."""
        return f"Showtime({self.status})"

    @property
    def is_paused(self) -> bool:
        """True, если окно на паузе или в idle."""
        return self.status in [Status.PAUSED, Status.IDLE]

    @contextmanager
    def pause_on(self) -> Iterator[bool]:
        """Контекстный менеджер: поставить паузу и вернуть её по выходу.

        Yields:
            True, если пауза была поставлена этим менеджером.
        """
        was_paused = False

        if not self.is_paused:
            was_paused = True
            self.toggle_pause()
        try:
            yield was_paused
        finally:
            if was_paused:
                self.toggle_pause()

    @property
    def slide_metadata(self) -> Metadata | None:
        """Метаданные текущего слайда (создаются лениво из пути слайда)."""
        if self._slide_metadata is None:
            if self.slide is not None:
                self.slide_metadata = Metadata(id=self.slide.path)
            else:
                self.logger.info("slide is not available")

        return self._slide_metadata

    @slide_metadata.setter
    def slide_metadata(self, value: None | Metadata) -> None:
        """Установить метаданные слайда (с игнорированием одинаковых значений)."""
        if self._slide_metadata != value:
            self._slide_metadata = value
            if self.slide_metadata_form_widget is not None:
                self.slide_metadata_form_widget.on_slide_metadata(value)

    def set_slide_metadata(self, val: None | Metadata) -> None:
        """Установить метаданные слайда.

        Args:
            val: Новые метаданные или None для сброса.
        """
        self.slide_metadata = val

    def push_slide_metadata(self, data: Metadata) -> None:
        """Эмитить сигнал сохранения метаданных слайда.

        Args:
            data: Метаданные для сохранения.
        """
        self.signal_set_slide_metadata.emit(data)

    def on_beat(self, beat: Beat) -> None:
        """Пробросить бит в виджет информации о бите.

        Args:
            beat: Данные бита.
        """
        if self.beat_info_widget:
            self.beat_info_widget.on_beat(beat=beat)

    def on_bpm_updated(self, bpm: float) -> None:
        """Пробросить обновление BPM в виджет BPM.

        Args:
            bpm: Новое значение BPM.
        """
        if self.bpm_info_widget:
            self.bpm_info_widget.on_bpm_updated(bpm=bpm)

    def _show_bpm(self, bpm: float | None) -> None:
        """Показать BPM в виджете BPM (общий хелпер обработчиков состояния).

        Args:
            bpm: Новое значение BPM.
        """
        if self.bpm_info_widget and bpm is not None:
            self.bpm_info_widget.show_bpm(bpm)

    def on_signal_slides_stream_control_state(
        self, state: SlidesStreamControlStateData
    ) -> None:
        """Пробросить состояние управления потоком слайдов в виджет.

        Args:
            state: Состояние потока слайдов.
        """
        if self.slides_stream_info_widget:
            self.slides_stream_info_widget.on_state(state=state)

    def on_signal_beats_stream_control_state(
        self, state: BeatsStreamControlStateData
    ) -> None:
        """Отобразить BPM из состояния управления потоком битов.

        Args:
            state: Состояние управления потоком битов.
        """
        self._show_bpm(state.bpm)

    def on_signal_beats_stream_timeline_control_state(
        self, state: BeatsStreamTimelineControlStateData
    ) -> None:
        """Отобразить BPM из состояния таймлайна битов.

        Args:
            state: Состояние управления таймлайном.
        """
        self._show_bpm(state.bpm)
