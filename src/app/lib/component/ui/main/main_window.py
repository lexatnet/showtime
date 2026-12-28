"""Главное окно приложения Showtime: отображение слайдов и статусных виджетов."""

import base64
import binascii
import tempfile
from contextlib import contextmanager
from logging import Logger, LoggerAdapter, getLogger
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterator, List, cast

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QByteArray, Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QCloseEvent,
    QResizeEvent,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QMessageBox,
    QStackedLayout,
    QWidget,
)

from app.lib.channel.beats_stream_control import BeatsStreamControlStateData
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlActionData,
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.metrics import export_csv, timestamped_csv_path
from app.lib.channel.slides_stream_control import SlidesStreamControlStateData
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.phase_feedback import PhaseFeedbackData
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDockPanelConfig,
    MainUIDocksConfig,
    MainUIDockTabConfig,
    MainUIMainWindowConfig,
    MainUIWidgetType,
)
from app.lib.i18n import _

from ..common.geometry_memo import GeometryMemo, run_dialog_with_geometry
from .beat_info import BeatInfo
from .bpm_info import BpmInfo
from .display import Display
from .dock_factory import DOCK_AREA_TO_QT, DockFactory
from .docks_menu import fill_panels_menu, fill_windows_menu
from .form_panels import SlideMetadataForm
from .fullscreen_controller import FullscreenController
from .overlay import Overlay
from .overlay_editor import OverlayEditorController
from .overlay_factory import OverlayFactory
from .shortcut_engine import ShortcutEngine
from .slides_stream_info import SlidesStreamInfo
from .status import Status
from .tags_controller import TagsController
from .waveform_info import WaveformInfo

if TYPE_CHECKING:
    from .calibration_dialog import CalibrationTarget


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
    #: смена объекта метаданных (слайд переключён/метаданные перезагружены);
    #: аргумент — Metadata, которой окно стало соответствовать (object)
    signal_slide_metadata_changed = Signal(object)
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
        # дисплей встроен в зону оверлея (L4); выставляется в init_main_view
        self._display_embedded: bool = False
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
        self._overlay_editor = OverlayEditorController(self, self._overlay_factory)
        self._config_editor_window = None  # ConfigEditorWindow, ленивый
        self._shortcut_engine = ShortcutEngine(self, self, config)
        self._tags_controller = TagsController(self, logger)
        self.slide: Slide | None = None
        #: метаданные только для чтения (пакет обмена): оценка/теги не
        #: сохраняются, UI сообщает об этом пользователю
        self.metadata_read_only: bool = False
        self._status = Status.IDLE
        # активный пресет раскладки (G5, UC-W11): метка в меню «Окна»
        self._active_layout_preset: str | None = None
        # путь конфиг-файла (пробрасывается компонентом при создании окна):
        # окно конфигурации читает файл и пишет через Save
        self.config_path: str | None = None
        # калибровка захвата: цель и живое применение даёт UI-компонент
        # (окно не знает ни про host, ни про audio_stream), геометрия диалога
        # запоминается между показами
        self.calibration_provider: Callable[[], "CalibrationTarget | None"] | None = (
            None
        )
        self.calibration_applier: Callable[[float | None], None] | None = None
        self._calibration_memo = GeometryMemo()
        # контекстное меню: правая кнопка на дисплее/окне
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

        self.signal_slide_metadata.connect(self.set_slide_metadata)
        self.signal_unset_slide_metadata.connect(lambda: self.set_slide_metadata(None))

        self.initUI()

    def initUI(self) -> None:  # pylint: disable=invalid-name
        """Настроить заголовок, основное представление, шорткаты и размер."""
        self.setWindowTitle(self.main_window_title)
        self.init_main_view()
        self.build_docks_menu()
        self.build_windows_menu()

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
        self._display_embedded = (
            self.config is not None
            and self.config.overlay is not None
            and self.config.overlay.display_area is not None
        )
        if not self._display_embedded:
            self._main_layout.addWidget(self._display.view)

        if self.config and self.config.overlay is not None:
            self._overlay = self._overlay_factory.create(
                self.config.overlay,
                display=self._display if self._display_embedded else None,
            )
            self._main_layout.addWidget(self._overlay)
            self._main_layout.setCurrentIndex(1)

        # dock-панели строятся ПОСЛЕ оверлея (и независимо от него):
        # Display остаётся центральным, оверлей остаётся в стеке над ним
        if self.config and self.config.docks is not None:
            self.docks = self._dock_factory.create_docks(self.config.docks)
            self.overlay_visible = self.config.docks.overlay_visible
            # однооконный режим (G4, UC-W9): False — панели стартуют плавающими
            if not self.config.docks.single_window:
                self.float_all_panels()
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
            self._bind_metadata_form(self.slide_metadata_form_widget)
            self.slide_metadata_form_widget.on_slide_metadata(self._slide_metadata)

        # стартовое состояние видимости оверлея (после заполнения реестра)
        if self._overlay is not None and not self.overlay_visible:
            self._overlay.setVisible(False)

    def _restore_dock_state(
        self, docks_config: MainUIDocksConfig | None = None
    ) -> None:
        """Восстановить раскладку доков из конфига (base64 saveState).

        Секция передаётся аргументом: при «Применить» окно ещё держит
        СТАРЫЙ DTO конфига, и раскладка должна браться из нового, иначе
        применяется устаревшее расположение панелей.

        Мусорный dock_state (restoreState вернул False) молча оставляет
        дефолтную раскладку из widget-списка — конфиг не ломается.

        Args:
            docks_config: секция docks с сохраняемой раскладкой
                (None — взять из текущего конфига окна).
        """
        if docks_config is None:
            if self.config is None:
                return
            docks_config = self.config.docks
            if docks_config is None:
                return
        dock_state = docks_config.dock_state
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
        """Пересобрать оверлей из DTO-конфига.

        Старый оверлей снимается со стека (без удаления — виджеты живут
        в реестре фабрики), новый строится фабрикой; cast-поля проброса
        обновляются.
        """
        if self._overlay is not None:
            self._main_layout.removeWidget(self._overlay)
            self._overlay.setParent(None)
            # виджеты реестра живут дольше оверлея — отцепить их от
            # умирающего родителя, иначе shiboken удалит C++-объект
            for widget in self._overlay_factory.widget_registry.values():
                widget.setParent(None)
        display = self._display
        embedded = overlay_config.display_area is not None and display is not None
        if embedded and display is not None:
            if self._display_embedded:
                # view дисплея жил в старом оверлее — переподвесить до его удаления
                display.view.setParent(None)
            else:
                # дисплей уходил из стека в зону оверлея
                self._main_layout.removeWidget(display.view)
                display.view.setParent(None)
        new_overlay = self._overlay_factory.create(
            overlay_config, display=display if embedded else None
        )
        if not embedded and self._display_embedded and display is not None:
            # дисплей возвращается в стек (классический режим)
            self._main_layout.addWidget(display.view)
        self._display_embedded = embedded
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

    @property
    def dock_factory(self) -> DockFactory:
        """Фабрика док-панелей (меню панелей читают живое размещение)."""
        return self._dock_factory

    @property
    def fullscreen_controller(self) -> FullscreenController:
        """Контроллер полных экранов (меню «Режим показа»)."""
        return self._fullscreen_controller

    @property
    def overlay_editing(self) -> bool:
        """Правка оверлея активна (пункт меню «Редактировать оверлей…»)."""
        return self._overlay_editor.is_editing

    def display_view(self) -> Any:
        """View дисплея или None, пока окно ещё не построено."""
        if self._display is None:
            return None
        return self._display.view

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
        модально; при размещении модальный вызов не срабатывает.
        """
        form = self.slide_metadata_form_widget
        if form is None:
            return False
        dock = self.docks.get("slide_metadata_form")
        if dock is not None:
            # панель есть, но закрыта пользователем — модальный диалог нужен
            return dock.isVisible()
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

    def dump_channel_metrics(self) -> None:
        """Выгрузить метрики каналов в CSV (диагностика по шорткату).

        Файл пишется в системный каталог временных файлов; путь — в лог
        уровня info, потому что диалогов и уведомлений у действия нет.
        """
        directory = Path(tempfile.gettempdir())
        path = timestamped_csv_path(directory)
        try:
            export_csv(path)
        except OSError:
            self.logger.exception("channel metrics export failed")
            return
        self.logger.info("channel metrics exported: %s", path)

    def show_calibration_dialog(self) -> None:
        """Открыть диалог калибровки задержки захвата (шорткат и меню).

        Цель калибровки (компонент, устройство, значение из файла) собирает
        UI-компонент: у окна нет доступа к другим компонентам. Нет
        ``audio_stream`` в конфиге — калибровать нечего, действие молча
        игнорируется с записью в лог.
        """
        target = self.calibration_provider() if self.calibration_provider else None
        if target is None:
            self.logger.warning("calibration: no audio_stream component in config")
            return
        # диалог тянет numpy и путь калибровки — импорт ленивый, как у
        # остальных диалогов окна
        from .calibration_dialog import CalibrationDialog

        dialog = CalibrationDialog(
            target, parent=self, applier=self.calibration_applier
        )
        run_dialog_with_geometry(dialog, self._calibration_memo)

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
            self.logger.debug("toggle_overlay: no overlay in config")
            return
        self._overlay.setVisible(not self._overlay.isVisible())
        self.overlay_visible = self._overlay.isVisible()

    def start_overlay_edit(self) -> None:
        """Войти в режим редактирования оверлея (рамки + drag виджетов)."""
        if self._overlay is None:
            self.logger.debug("overlay edit: no overlay in config")
            return
        self._overlay_editor.enter()
        self.logger.info("overlay edit mode entered")

    def show_context_menu(self, pos) -> None:
        """Контекстное меню окна.

        Args:
            pos: локальная позиция запроса меню.
        """
        # pylint: disable-next=no-name-in-module,import-outside-toplevel
        from PySide6.QtWidgets import QMenu

        from .context_menu import build_context_menu

        menu = QMenu(self)
        build_context_menu(self, menu)
        menu.exec(self.mapToGlobal(pos))

    def finish_overlay_edit(self, apply: bool) -> None:
        """Выйти из режима редактирования оверлея (apply=True — применить).

        Args:
            apply: True — commit (правки в DTO окна), False — cancel.
        """
        if apply:
            self._overlay_editor.commit()
            self.logger.info("overlay edit committed")
        else:
            self._overlay_editor.cancel()

    def open_config_editor(self) -> None:
        """Открыть окно конфигурации.

        Модель строится мягко: битый конфиг — пустая схема + предупреждение
        (как в run_config_editor). Изменения применяются кнопкой
        «Применить» в окне редактора (apply_config), файл — Save.
        """
        if self._config_editor_window is not None:
            self._config_editor_window.show()
            self._config_editor_window.raise_()
            self._config_editor_window.activateWindow()
            return
        import json
        import os

        from app.lib.component.ui.config_editor.editor_window import (
            ConfigEditorWindow,
        )
        from app.lib.component.ui.config_editor.model import EditorModel

        model = EditorModel()
        config_path = getattr(self, "config_path", None)
        if config_path and os.path.exists(config_path):
            try:
                with open(config_path, encoding="utf-8") as config_file:
                    data = json.load(config_file)
                # валидация структуры; в модель берём сырьё, чтобы
                # неизвестные секции сохранились как есть
                from app.lib.config.data import ConfigDataSchema

                ConfigDataSchema().load(data)
                model = EditorModel.from_config_data(data)
            except Exception as error:  # pylint: disable=broad-exception-caught
                # падение загрузки конфига для редактора — не причина валить
                # приложение: открываем с пустой схемой
                self.logger.warning(
                    "config load for editor: %s — opening with empty schema",
                    error,
                )
        editor = ConfigEditorWindow(model)
        editor.setWindowTitle(_("Schema editor (application running)"))
        editor.default_save_path = config_path
        # типизируем динамические атрибуты редактора
        editor.apply_to_window = self.apply_config  # type: ignore[assignment]
        editor.ensure_apply_action()
        self._config_editor_window = editor  # type: ignore[assignment]
        editor.show()

    def apply_config(self, data: dict) -> None:
        """Применить конфиг из редактора к живому окну.

        Применяются только секции ui_main.main_window: overlay, docks,
        display, shortcuts. Связи и другие компоненты не трогаются
        (это hot reload — отдельная фича). Файл не пишется.

        Args:
            data: полный конфиг-словарь из модели редактора.
        """
        from app.lib.config.data import ConfigDataSchema

        validated = ConfigDataSchema().load(data)
        main_window = None
        for component in validated.components:
            main_window_dto = getattr(component, "main_window", None)
            # type — StrEnum: сравнение по значению (component.type == "ui_main")
            if str(component.type) != "ui_main" or main_window_dto is None:
                continue
            main_window = main_window_dto
            if main_window.display is not None:
                self._apply_display_config(main_window.display)
            if main_window.overlay is not None:
                self.apply_overlay_config(main_window.overlay)
            if main_window.docks is not None:
                self._apply_docks_config(main_window.docks)
            elif self.docks and self.config is not None:
                # секции docks в новом конфиге нет: живой набор панелей и
                # его запись не трогаем (иначе панели остались бы без
                # конфиг-записи, и раскладка не сохранилась бы)
                main_window.docks = self.config.docks
            self.config = main_window
        # шорткаты пересобираются из обновлённого конфига окна
        self._shortcut_engine.set_config(main_window)
        self._shortcut_engine.create_shortcuts()
        self.logger.info("config applied to main window")

    def _apply_display_config(self, display_config) -> None:
        """Применить секцию display: обновить конфиг дисплея и переложить слайд."""
        self.display.set_display_config(display_config)

    def _apply_docks_config(self, docks_config) -> None:
        """Применить секцию docks: снос текущих панелей, построение новых.

        Виджеты остаются в реестре фабрики (remove_panel их перепарентит),
        поэтому смена набора не пересоздаёт инфо-виджеты.
        """
        for panel_id in list(self._dock_factory.panels):
            self._dock_factory.remove_panel(panel_id)
        self.docks = self._dock_factory.create_docks(docks_config)
        self._restore_dock_state(docks_config)
        self.overlay_visible = docks_config.overlay_visible
        if self._overlay is not None and not self.overlay_visible:
            self._overlay.setVisible(False)
        self._sync_registry_fields()

    # --------------------------- меню панелей ---------------------------

    def build_docks_menu(self) -> None:
        """Меню «Панели»: подменю панелей, ленивое создание.

        Меню строится и для конфига без секции docks (pics-конфиг):
        первое включение панели создаёт секцию лениво (см. ensure_docks_config),
        иначе панели нельзя было бы включить вообще ниоткуда. Содержимое
        пересобирается на aboutToShow — чекбоксы всегда отражают текущий
        набор панелей и вкладок (build_docks_menu вызывается один раз).
        """
        if self.config is None:
            return
        menu = self.menuBar().addMenu(_("&Panels"))
        menu.setObjectName("docks_menu")
        menu.aboutToShow.connect(lambda: fill_panels_menu(self, menu))

    def build_windows_menu(self) -> None:
        """Меню «Окна» (G2): макро-операции док-панелей, только main-окно.

        Действия применяются к docks_state окна (UC-W5: вернуть все,
        UC-W6: отсоединить все, UC-W7: сбросить раскладку); раскладка
        переживает перезапуск через dock_state (пишется при закрытии).
        """
        if self.config is None:
            return
        menu = self.menuBar().addMenu(_("&Windows"))
        menu.setObjectName("windows_menu")
        menu.aboutToShow.connect(lambda: fill_windows_menu(self, menu))

    def ensure_docks_config(self) -> MainUIDocksConfig | None:
        """Секция docks текущего конфига, создавая её при отсутствии.

        Конфиг без секции docks (pics-конфиг: только display/shortcuts/
        overlay) — норма: меню панелей должно работать, а секция появляется
        при первом включении панели и дальше живёт как обычно (dock_state
        пишется в неё при закрытии окна).

        Returns:
            Секция docks окна; None — у окна вообще нет main_window-конфига
            (сохранять панели некуда, вызов становится no-op).
        """
        if self.config is None:
            self.logger.debug("toggle_dock: no main_window config")
            return None
        if self.config.docks is None:
            self.config.docks = MainUIDocksConfig(overlay_visible=self.overlay_visible)
            # панели фабрика складывает в СВОЙ словарь; окно должно смотреть
            # в тот же объект, иначе docks окна останется пустым
            self.docks = self._dock_factory.docks
            self.setDockNestingEnabled(True)
        return self.config.docks

    def toggle_dock(self, add: bool, widget_type: MainUIWidgetType) -> None:
        """Добавить или убрать вкладку-виджет в/из dock-панели по меню.

        Панель создаётся лениво: выбор не-размещённого типа создаёт панель
        «<заголовок типа>» с одной вкладкой (id = type.value). Если тип уже
        числится за существующей панелью конфига (панель ещё не построена),
        вкладка возвращается в неё. Снятие последней вкладки удаляет панель.
        Секция docks при необходимости создаётся лениво (ensure_docks_config).

        Args:
            add: True — добавить вкладку/панель, False — убрать.
            widget_type: тип инфо-виджета.
        """
        key = widget_type.value
        if add:
            if key in self.docks:
                return
            docks_config = self.ensure_docks_config()
            if docks_config is None:
                return
            panel_config = next(
                (
                    p
                    for p in docks_config.panels
                    if any(widget_type in g.widgets for g in p.tabs)
                ),
                None,
            )
            if panel_config is not None and self._dock_factory.add_tab(
                panel_config.id, widget_type
            ):
                dock = self._dock_factory.panels[panel_config.id]
                dock.setVisible(True)
                self._sync_registry_fields()
                return
            if panel_config is None:
                panel_config = MainUIDockPanelConfig(
                    id=key,
                    tabs=[MainUIDockTabConfig(widgets=[widget_type])],
                    area=MainUIDockArea.RIGHT,
                )
                docks_config.panels.append(panel_config)
            new_dock = self._dock_factory.add_panel(panel_config)
            if new_dock is not None:
                new_dock.setVisible(True)
                self._sync_registry_fields()
        else:
            panel_id = self._dock_factory.panel_id_for_type(widget_type)
            if panel_id is not None:
                self._dock_factory.remove_tab(panel_id, widget_type)
            # секция не создаётся ради снятия: если её и не было, записи нет
            docks_config = self.config.docks if self.config is not None else None
            if docks_config is not None:
                for panel in docks_config.panels:
                    for group in panel.tabs:
                        group.widgets = [w for w in group.widgets if w != widget_type]
                    panel.tabs = [g for g in panel.tabs if g.widgets]
                docks_config.panels = [p for p in docks_config.panels if p.tabs]
            self._sync_registry_fields()

    def add_tab_to_panel(self, panel_id: str, widget_type: MainUIWidgetType) -> None:
        """Добавить вкладку-виджет в СУЩЕСТВУЮЩУЮ панель.

        Вкладка в конфиге (docks.panels[i].tabs) и в панели синхронно;
        тип, уже размещённый в другой панели, повторно не добавляется.

        Args:
            panel_id: id панели-контейнера.
            widget_type: тип инфо-виджета.
        """
        if widget_type.value in self.docks:
            return
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        if not self._dock_factory.add_tab(panel_id, widget_type):
            return
        panel = next((p for p in docks_config.panels if p.id == panel_id), None)
        if panel is not None and not any(widget_type in g.widgets for g in panel.tabs):
            panel.tabs.append(MainUIDockTabConfig(widgets=[widget_type]))
        dock = self._dock_factory.panels.get(panel_id)
        if dock is not None:
            dock.setVisible(True)
        self._sync_registry_fields()

    def remove_dock_panel(self, panel_id: str) -> None:
        """Убрать панель целиком со всеми вкладками.

        Панель снимается с окна и удаляется из конфига (docks.panels);
        вкладки-виджеты остаются в реестре фабрики для повторного
        добавления. Вызов с неизвестным id — no-op.

        Args:
            panel_id: id панели-контейнера.
        """
        self._dock_factory.remove_panel(panel_id)
        docks_config = self.config.docks if self.config is not None else None
        if docks_config is not None:
            docks_config.panels = [p for p in docks_config.panels if p.id != panel_id]
        self._sync_registry_fields()

    # --------------------- макро-операции окон (G2, UC-W5..W7) ---------------------

    def _default_panel_area(self, panel_id: str) -> Qt.DockWidgetArea:
        """Дефолтная зона панели из конфига (None — правая, как в toggle_dock)."""
        docks_config = self.config.docks if self.config is not None else None
        if docks_config is not None:
            for panel in docks_config.panels:
                if panel.id == panel_id:
                    return DOCK_AREA_TO_QT[panel.area]
        return Qt.DockWidgetArea.RightDockWidgetArea

    def dock_all_panels(self) -> None:
        """«Вернуть все панели»: все плавающие панели притапливаются (UC-W5).

        Панели возвращаются в дефолтные зоны конфига; dock-вкладки между
        панелями при этом распадаются (каждая панель — сама по себе).
        """
        for panel_id, dock in self._dock_factory.panels.items():
            dock.setFloating(False)
            self.addDockWidget(self._default_panel_area(panel_id), dock)
        self._active_layout_preset = None

    def float_all_panels(self) -> None:
        """«Отсоединить все панели»: все доки становятся плавающими (UC-W6).

        Позиции плавающих окон сохраняются через dock_state (saveState
        хранит floating-геометрию; см. также G3).
        """
        for dock in self._dock_factory.panels.values():
            dock.setFloating(True)
        self._active_layout_preset = None

    def reset_dock_layout(self) -> None:
        """«Сбросить раскладку»: dock_state очищается, панели — в дефолт (UC-W7).

        Конфиг перестаёт содержать dock_state (при закрытии окна новый
        перезапишется от дефолтной раскладки); панели перестраиваются
        в дефолтные зоны из docks.panels, плавание снимается.
        """
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        docks_config.dock_state = None
        self.dock_all_panels()
        self._active_layout_preset = None

    def set_single_window_mode(self, single: bool) -> None:
        """Чекбокс «Однооконный режим»: переключить и записать в конфиг (UC-W9).

        False — все панели отсоединяются (многооконный режим, дисплей
        свободен); True — притапливаются. Режим переживает перезапуск:
        пишется в docks.single_window.

        Args:
            single: True — однооконный режим, False — многооконный.
        """
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        docks_config.single_window = single
        if single:
            self.dock_all_panels()
        else:
            self.float_all_panels()

    # --------------------- пресеты раскладок (G5, UC-W11) ---------------------

    def save_layout_preset(self, name: str) -> None:
        """Сохранить текущую раскладку под именем (docks.layouts).

        Args:
            name: имя пресета (перезапись существующего — норма).
        """
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        state = self.collect_dock_state()
        if state is None:
            return
        docks_config.layouts[name] = state
        self._active_layout_preset = name

    def apply_layout_preset(self, name: str) -> None:
        """Переключиться на пресет ``name`` (раскладка из docks.layouts).

        Неизвестное имя / битый base64 — no-op с warning; активный
        пресет помечается в меню (сброс макро-операциями снимает метку).

        Args:
            name: имя сохранённого пресета.
        """
        docks_config = self.config.docks if self.config is not None else None
        if docks_config is None:
            return
        state = docks_config.layouts.get(name)
        if not state:
            self.logger.warning("layout preset %r not found", name)
            return
        try:
            raw = base64.b64decode(state, validate=True)
        except (ValueError, binascii.Error):
            self.logger.warning("layout preset %r: not valid base64", name)
            return
        if self.restoreState(raw):
            self._active_layout_preset = name
        else:
            self.logger.warning("layout preset %r: restore failed", name)
            self._active_layout_preset = None

    @property
    def active_layout_preset(self) -> str | None:
        """Имя применённого пресета (None — раскладка изменена вне пресета)."""
        return self._active_layout_preset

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
            self._bind_metadata_form(self.slide_metadata_form_widget)

    def _bind_metadata_form(self, form: SlideMetadataForm) -> None:
        """Подключить форму метаданных к окну: сохранение и подсказки тегов.

        Повторные вызовы (sync после правки раскладки) безопасны: колбэки
        просто заменяются теми же методами окна.

        Args:
            form: Размещённая форма метаданных (dock-панель или оверлей).
        """
        form.set_save_callback(self.push_slide_metadata)
        form.set_suggestions_provider(lambda: self.tags_suggestions)

    def _registry_or_none(self, registry: dict, key: str):
        """Виджет реестра, если он реально размещён (панель или оверлей)."""
        widget = registry.get(key)
        if widget is None:
            return None
        # в dock-панели (панель существует) или в оверлее (виден в стеке)
        if key in self.docks:
            return widget
        # форма/виджет в секции оверлея: поднимаемся до совпадения с оверлеем;
        # виджет из снятого оверлея мог быть удалён C++ — защита RuntimeError
        overlay = self._overlay
        try:
            parent = widget.parentWidget()
        except RuntimeError:
            return None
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
        """Отменить текущее действие: закрыть форму метаданных, иначе полный экран.

        Действие отмены (``cancel_action``, по умолчанию Esc/StandardKey.Cancel)
        закрывает то, что пользователь сейчас открыл: пока форма метаданных
        размещена и видна (dock-панель или оверлей), снимается она, а полный
        экран остаётся. Когда формы нет, окно возвращается в развёрнутый режим.
        """
        if self._close_slide_metadata_form():
            return
        if self._fullscreen_controller.is_fullscreen:
            self.exit_fullscreen()

    def _close_slide_metadata_form(self) -> bool:
        """Закрыть видимую форму метаданных; True — форма была закрыта.

        Форма в dock-панели убирается тем же путём, что и снятие галочки в
        меню «Панели» (:meth:`toggle_dock`): вкладка снимается, конфиг
        обновляется, тип снова доступен в меню для возврата. Форма в оверлее
        скрывается — конфиг не трогается, вернуть её можно редактором
        оверлея или меню «Панели» (перенос в панель).

        Returns:
            True, если форма была видна и закрыта.
        """
        form = self.slide_metadata_form_widget
        if form is None:
            return False
        dock = self.docks.get("slide_metadata_form")
        if dock is not None:
            if not dock.isVisible():
                return False
            self.logger.info("Esc: closing slide metadata form panel")
            self.toggle_dock(False, MainUIWidgetType.SLIDE_METADATA_FORM)
            return True
        try:
            visible = form.isVisible()
        except RuntimeError:  # форма удалена C++ — закрывать нечего
            return False
        if not visible:
            return False
        self.logger.info("Esc: hiding slide metadata form in overlay")
        form.setVisible(False)
        return True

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
        запись конфиг-файла выполняет компонент по signal_exit.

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
            # открытые модальные диалоги (рейтинг/теги) относятся к прошлому
            # слайду — контроллер закрывает их по этому сигналу
            self.signal_slide_metadata_changed.emit(value)

    def set_slide_metadata(self, val: None | Metadata) -> None:
        """Установить метаданные слайда.

        Args:
            val: Новые метаданные или None для сброса.
        """
        self.slide_metadata = val

    def push_slide_metadata(self, data: Metadata) -> None:
        """Эмитить сигнал сохранения метаданных слайда.

        В пакете обмена метаданные только для чтения: запись не уходит,
        пользователь видит явное сообщение, а не «молча не сохранилось».

        Args:
            data: Метаданные для сохранения.
        """
        if self.metadata_read_only:
            self.logger.warning("metadata is read-only: change not saved")
            QMessageBox.information(
                self,
                _("Read-only package"),
                _(
                    "Metadata of a shared package is read-only: "
                    "rating and tags were not saved."
                ),
            )
            return
        self.signal_set_slide_metadata.emit(data)

    def on_beat(self, beat: Beat) -> None:
        """Пробросить бит в виджеты информации и осциллограммы.

        Генерируемый (таймлайн) бит дополнительно ставит маркер на нижнюю
        дорожку осциллограммы и запоминается как точка сетки для оценки
        фазы; распознанный (аудио) маркер не ставит — он уже пришёл вместе
        с чанком огибающей по audio_control, — но его метка времени идёт в
        пару с ближайшей точкой сетки (чип Δ).

        Args:
            beat: Данные бита.
        """
        if self.beat_info_widget:
            self.beat_info_widget.on_beat(beat=beat)
        if self.waveform_info_widget is None:
            return
        if beat.origin == BeatOrigin.TIMELINE:
            self.waveform_info_widget.on_generated_beat(
                float(beat.pattern_accent),
                None if beat.t_ns is None else int(beat.t_ns),
            )
            # в off/tempo у бита нет метки времени — фазу по нему не считаем
            if beat.t_ns is not None:
                self.waveform_info_widget.on_grid_beat(int(beat.t_ns))
        elif beat.t_ns is not None:
            self.waveform_info_widget.on_detected_beat(int(beat.t_ns))

    def on_phase_feedback(self, feedback: PhaseFeedbackData) -> None:
        """Вердикт фазовой петли: раскрасить маркер распознанного бита.

        Args:
            feedback: Вердикт по биту (принят / отклонён / ре-лок).
        """
        if self.waveform_info_widget is not None:
            self.waveform_info_widget.on_phase_feedback(feedback)

    def on_bpm_updated(self, bpm: float) -> None:
        """Пробросить обновление BPM в виджет BPM.

        Args:
            bpm: Новое значение BPM.
        """
        if self.bpm_info_widget:
            self.bpm_info_widget.on_bpm_updated(bpm=bpm)

    def on_bpm_measured(self, bpm: float) -> None:
        """Пробросить измеренный BPM (phase) в виджет BPM.

        Args:
            bpm: Измеренный темп аудио.
        """
        if self.bpm_info_widget:
            self.bpm_info_widget.set_measured(bpm)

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
