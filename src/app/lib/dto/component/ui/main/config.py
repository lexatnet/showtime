from dataclasses import dataclass, field
from enum import StrEnum, auto
from functools import reduce
from operator import or_
from typing import Optional, Self, Union

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QBoxLayout, QSizePolicy

from app.lib.code_policy import CodePolicy
from app.lib.dto.component.ui.base.config import BaseUIComponentConfig


class MainUIWidgetType(StrEnum):
    SPACER = auto()
    BPM_INFO = auto()
    BEAT_INFO = auto()
    SLIDES_STREAM_INFO = auto()
    WAVEFORM_INFO = auto()
    SLIDE_METADATA_FORM = auto()


class MainUIDockArea(StrEnum):
    """Зона главного окна для прикрепления dock-панели."""

    LEFT = auto()
    RIGHT = auto()
    TOP = auto()
    BOTTOM = auto()


class MainUIDockFullscreenDefault(StrEnum):
    """Полноэкранный режим по умолчанию для enter_fullscreen/toggle_fullscreen.

    CLEAN — «чистый показ» (только дисплей + оверлей, доки скрыты),
    PANELS — полный экран с видимыми dock-панелями.
    """

    CLEAN = auto()
    PANELS = auto()


class MainUIDisplayScaleMode(StrEnum):
    """Стратегия масштабирования изображения при отображении слайда."""

    # вписывание с сохранением пропорций (весь слайд виден, возможны поля)
    FIT = auto()
    # растягивание на весь дисплей без сохранения пропорций
    STRETCH = auto()
    # заполнение дисплея с сохранением пропорций (лишнее за краем)
    FILL = auto()
    # масштаб по ширине (избыток по высоте за краем)
    FIT_WIDTH = auto()
    # масштаб по высоте (избыток по ширине за краем)
    FIT_HEIGHT = auto()
    # вписывание, поля заполняются сплошным цветом
    FIT_COLOR_BG = auto()
    # вписывание, поля заполняются увеличенной расфокусированной копией
    FIT_BLUR_BG = auto()
    # как FIT_BLUR_BG, фоновая копия отражена по недостающей оси
    FIT_BLUR_MIRROR_BG = auto()
    # как FIT_BLUR_BG, размытие усиливается к краям
    FIT_BLUR_GRADIENT_BG = auto()
    # без масштабирования (1:1)
    ORIGINAL_SIZE = auto()
    # вписывание с медленным дрейфом/зумом (Ken Burns)
    KEN_BURNS = auto()


class MainUILayoutType(StrEnum):
    GRID = auto()
    VBOX = auto()
    HBOX = auto()


class MainUIVDirection(StrEnum):
    TOP_TO_BOTTOM = auto()
    BOTTOM_TO_TOP = auto()

    def to_q_box_layout_direction(self) -> QBoxLayout.Direction:
        mapping = {
            MainUIVDirection.TOP_TO_BOTTOM: QBoxLayout.Direction.TopToBottom,
            MainUIVDirection.BOTTOM_TO_TOP: QBoxLayout.Direction.BottomToTop,
        }
        return mapping[self]


class MainUIHDirection(StrEnum):
    LEFT_TO_RIGHT = auto()
    RIGHT_TO_LEFT = auto()

    def to_q_box_layout_direction(self) -> QBoxLayout.Direction:
        mapping = {
            MainUIHDirection.LEFT_TO_RIGHT: QBoxLayout.Direction.LeftToRight,
            MainUIHDirection.RIGHT_TO_LEFT: QBoxLayout.Direction.RightToLeft,
        }
        return mapping[self]


class MainUIAlignment(StrEnum):
    LEADING = auto()
    LEFT = auto()
    RIGHT = auto()
    TRAILING = auto()
    H_CENTER = auto()
    JUSTIFY = auto()
    ABSOLUTE = auto()
    HORIZONTAL_MASK = auto()
    TOP = auto()
    BOTTOM = auto()
    V_CENTER = auto()
    CENTER = auto()
    BASELINE = auto()
    VERTICAL_MASK = auto()

    def to_qt_alignment_flag(self) -> Qt.AlignmentFlag:

        mapping = {
            MainUIAlignment.LEADING: Qt.AlignmentFlag.AlignLeading,
            MainUIAlignment.LEFT: Qt.AlignmentFlag.AlignLeft,
            MainUIAlignment.RIGHT: Qt.AlignmentFlag.AlignRight,
            MainUIAlignment.TRAILING: Qt.AlignmentFlag.AlignTrailing,
            MainUIAlignment.H_CENTER: Qt.AlignmentFlag.AlignHCenter,
            MainUIAlignment.JUSTIFY: Qt.AlignmentFlag.AlignJustify,
            MainUIAlignment.ABSOLUTE: Qt.AlignmentFlag.AlignAbsolute,
            MainUIAlignment.HORIZONTAL_MASK: Qt.AlignmentFlag.AlignHorizontal_Mask,
            MainUIAlignment.TOP: Qt.AlignmentFlag.AlignTop,
            MainUIAlignment.BOTTOM: Qt.AlignmentFlag.AlignBottom,
            MainUIAlignment.V_CENTER: Qt.AlignmentFlag.AlignVCenter,
            MainUIAlignment.CENTER: Qt.AlignmentFlag.AlignCenter,
            MainUIAlignment.BASELINE: Qt.AlignmentFlag.AlignBaseline,
            MainUIAlignment.VERTICAL_MASK: Qt.AlignmentFlag.AlignVertical_Mask,
        }
        return mapping[self]

    @classmethod
    def merge_qt_flags(cls, alignments: list[Self]):
        flags = [alignment.to_qt_alignment_flag() for alignment in alignments]
        return reduce(or_, flags)


class MainUISizingPolicyType(StrEnum):
    # The sizeHint() is the only acceptable alternative, so the widget can
    # never grow or shrink (e.g. the vertical direction of a push button).
    FIXED = auto()
    # The sizeHint() is minimal, and sufficient. The widget can be expanded,
    # but there is no advantage to it being larger (e.g. the horizontal
    # direction of a push button). It cannot be smaller than sizeHint().
    MINIMUM = auto()
    # The sizeHint() is a maximum. The widget can be shrunk any amount
    # without detriment if other widgets need the space (e.g. a separator
    # line). It cannot be larger than the size provided by sizeHint().
    MAXIMUM = auto()
    # The sizeHint() is best, but the widget can be shrunk and still be
    # useful. The widget can be expanded, but there is no advantage to it
    # being larger than the size provided by sizeHint(). (the default QWidget policy)
    PREFERRED = auto()
    # The sizeHint() is a sensible size, but the widget can be shrunk and still
    # be useful. The widget can make use of extra space, so it should
    # get as much space as possible (e.g. a horizontal slider).
    EXPANDING = auto()
    # The sizeHint() is minimal, and sufficient. The widget can make use of
    # extra space, so it should get as much space as possible (e.g. the horizontal
    # direction of a horizontal slider).
    MINIMUM_EXPANDING = auto()
    # The sizeHint() is ignored. The widget will get as much space as possible.
    IGNORED = auto()

    def to_qt_sizing_policy(self) -> QSizePolicy.Policy:
        mapping = {
            MainUISizingPolicyType.FIXED: QSizePolicy.Policy.Fixed,
            MainUISizingPolicyType.MINIMUM: QSizePolicy.Policy.Minimum,
            MainUISizingPolicyType.MAXIMUM: QSizePolicy.Policy.Maximum,
            MainUISizingPolicyType.PREFERRED: QSizePolicy.Policy.Preferred,
            MainUISizingPolicyType.EXPANDING: QSizePolicy.Policy.Expanding,
            MainUISizingPolicyType.MINIMUM_EXPANDING: QSizePolicy.Policy.MinimumExpanding,
            MainUISizingPolicyType.IGNORED: QSizePolicy.Policy.Ignored,
        }
        return mapping[self]


@dataclass(kw_only=True)
class MainUIWidgetStylesConfig:
    background: str | None = None  # color string


@dataclass(kw_only=True)
class MainUIWidgetSizingConfig:
    horizontal: MainUISizingPolicyType | None = None
    vertical: MainUISizingPolicyType | None = None


@dataclass(kw_only=True)
class MainUIWidgetConfig:
    type: MainUIWidgetType
    area: str
    styles: MainUIWidgetStylesConfig | None = None
    sizing: MainUIWidgetSizingConfig | None = None


@dataclass(kw_only=True)
class MainUIDockWidgetConfig:
    """Размещение инфо-виджета/формы в dock-панели."""

    type: MainUIWidgetType
    area: MainUIDockArea
    # имя типа (type.value), с которым панель стартует одной вкладкой
    tab_with: str | None = None
    # стартовое положение: плавающее окно (True) или прикреплённая панель
    floating: bool | None = None
    # стартовая ширина (левая/правая) или высота (верхняя/нижняя) зоны
    size: int | None = None


@dataclass(kw_only=True)
class MainUIDockTabConfig:
    """Вкладка панели: один или несколько виджетов в splitter.

    widgets — типы виджетов вкладки; один виджет рендерится напрямую,
    несколько — вертикальным QSplitter. title — заголовок вкладки
    (None — заголовок первого виджета группы).
    """

    widgets: list[MainUIWidgetType] = field(default_factory=list)
    title: str | None = None


@dataclass(kw_only=True)
class MainUIDockPanelConfig:
    """Панель-контейнер: QDockWidget со вкладками (QTabWidget) из виджетов.

    id — уникальное имя панели (objectName = ``dock/<id>``, ключ dock_state);
    tabs — вкладки-группы (каждый тип виджета максимум в одной панели или
    секции оверлея — уникальность экземпляра); tab_with — id панели, с
    которой панель стартует dock-вкладкой (tabifyDockWidget, старый
    механизм Qt между ПАНЕЛЯМИ — не путать с вкладками внутри панели).
    """

    id: str
    tabs: list[MainUIDockTabConfig] = field(default_factory=list)
    title: str | None = None
    area: MainUIDockArea = MainUIDockArea.RIGHT
    tab_with: str | None = None
    floating: bool | None = None
    size: int | None = None


@dataclass(kw_only=True)
class MainUIDocksConfig:
    """Секция dock-панелей главного окна (None в main_window — старый режим)."""

    # легаси-вход: «1 запись = 1 панель с 1 вкладкой», мигрируется в panels
    # на load схемы; новой записью не наполняется
    widgets: list[MainUIDockWidgetConfig] = field(default_factory=list)
    # панели-контейнеры (панель = QTabWidget из виджетов-вкладок)
    panels: list[MainUIDockPanelConfig] = field(default_factory=list)
    # base64 QMainWindow.saveState(): приоритет над panels — если задан,
    # раскладка восстанавливается из него (записывается при закрытии окна)
    dock_state: str | None = None
    # полноэкранный режим по умолчанию для enter/toggle_fullscreen
    fullscreen_default: MainUIDockFullscreenDefault = MainUIDockFullscreenDefault.CLEAN
    # оверлей показан при старте (toggle_overlay переключает во время работы)
    overlay_visible: bool = True
    # однооконный режим (G4, UC-W9): False — плавающие панели отсоединены
    single_window: bool = True
    # пресеты раскладок (G5, UC-W11): имя -> base64 saveState
    layouts: dict[str, str] = field(default_factory=dict)


@dataclass(kw_only=True)
class MainUIAreaConfig:
    name: str | None
    layout: Optional["MainUILayoutConfig"] = field(
        # pylint: disable-next=unnecessary-lambda
        default_factory=lambda: MainUIVBoxLayoutConfig()
    )


@dataclass(kw_only=True)
class MainUIVBoxAreaConfig(MainUIAreaConfig):
    pass


@dataclass(kw_only=True)
class MainUIHBoxAreaConfig(MainUIAreaConfig):
    pass


@dataclass(kw_only=True)
class MainUIGridAreaConfig(MainUIAreaConfig):
    row: int
    column: int


MainUILayoutConfig = Union[
    "MainUIVBoxLayoutConfig", "MainUIHBoxLayoutConfig", "MainUIGridLayoutConfig"
]


@dataclass(kw_only=True)
class MainUIGridLayoutRowConfig:
    stretch_factor: int | None
    row: int | None


@dataclass(kw_only=True)
class MainUIGridLayoutColumnConfig:
    stretch_factor: int | None
    column: int | None


@dataclass(kw_only=True)
class MainUIBaseLayoutConfig:
    debug: bool = False


@dataclass(kw_only=True)
class MainUIGridLayoutConfig(MainUIBaseLayoutConfig):
    rows: list[MainUIGridLayoutRowConfig | None]
    columns: list[MainUIGridLayoutColumnConfig | None]
    areas: list[MainUIGridAreaConfig]


@dataclass(kw_only=True)
class MainUIBaseLayoutNestedConfig:
    alignment: list[MainUIAlignment] | None = None


@dataclass(kw_only=True)
class MainUIVBoxLayoutConfig(MainUIBaseLayoutConfig):
    direction: MainUIVDirection | None = None
    alignment: list[MainUIAlignment] | None = None
    nested: MainUIBaseLayoutNestedConfig | None = None
    areas: list[MainUIVBoxAreaConfig] | None = field(default=None)


@dataclass(kw_only=True)
class MainUIHBoxLayoutConfig(MainUIBaseLayoutConfig):
    direction: MainUIHDirection | None = None
    alignment: list[MainUIAlignment] | None = None
    nested: MainUIBaseLayoutNestedConfig | None = None
    areas: list[MainUIHBoxAreaConfig] | None = field(default=None)


@dataclass(kw_only=True)
class MainUIMainWindowOverlayConfig:
    layout: MainUILayoutConfig
    widgets: list[MainUIWidgetConfig]
    #: имя зоны, в которую встроен дисплей слайдов (None = классический
    #: режим: дисплей вне оверлея, сосед в стеке)
    display_area: str | None = None


@dataclass(kw_only=True)
class MainUIMainWindowShortcutConfig:
    trigger: str
    action: str | None
    script: str | None


@dataclass(kw_only=True)
class MainUIDisplayConfig:
    """Настройка масштабирования отображения слайдов."""

    scale_mode: MainUIDisplayScaleMode = MainUIDisplayScaleMode.FIT
    background_color: str = "#000000"  # для fit_color_bg
    blur_radius: float = 30.0  # для fit_blur_* режимов


@dataclass(kw_only=True)
class MainUIMainWindowConfig:
    overlay: MainUIMainWindowOverlayConfig | None = None
    docks: MainUIDocksConfig | None = None
    display: MainUIDisplayConfig | None = None
    shortcuts: list[MainUIMainWindowShortcutConfig] = field(
        default_factory=list[MainUIMainWindowShortcutConfig]
    )
    #: Переопределение таблицы соответствия раскладок: латинская буква
    #: (символ триггера конфига) -> символ той же физической клавиши в
    #: раскладке пользователя. Дополняет встроенную ЙЦУКЕН. Формат:
    #: {"b": "и", "q": "й", ...} — по одной букве на пару.
    layout_map: dict[str, str] = field(default_factory=dict[str, str])
    #: политика исполнения кода шорткатов;
    #: заполняется ``Config.apply_code_policy`` до создания компонента
    code: CodePolicy | None = None


@dataclass(kw_only=True)
class MainUIComponentConfig(BaseUIComponentConfig):
    main_window: MainUIMainWindowConfig | None = None
