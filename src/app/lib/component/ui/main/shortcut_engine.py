"""Движок горячих клавиш главного окна: шорткаты из конфига + скрипты.

Действие шортката из конфига — либо ``action`` (имя метода окна из
белого списка), либо ``script`` (пользовательский скрипт в ограниченном
контексте, см. :class:`ShortcutEngine.script_context`).

Сопоставление клавиш — раскладко-независимое: QShortcut матчит по
``QKeyEvent.key()``, который при русской раскладке даёт ``Key_Cyrillic*``
для той же физической клавиши, и латинский триггер конфига перестаёт
срабатывать. Клавиша события нормализуется в «каноническую» (латинскую)
через :data:`CYRILLIC_TO_LATIN`, после чего сопоставляется с деревом
шорткатов.

Возможности:

- множественные модификаторы (``"Ctrl+Shift+F"``) — точное равенство
  набора модификаторов;
- последовательности клавиш в стиле IDE (``"G G"``, ``"Ctrl+K B"``) —
  накопление нажатий с таймаутом (см. :data:`SEQUENCE_TIMEOUT_MS`);
- раскладко-независимость для любой раскладки через нормализацию.
"""

import logging
from pprint import pformat
from typing import Any, Callable

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, QObject, Qt, QTimer

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QKeySequence, QWindow

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QDockWidget,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

from app.lib.dto.component.ui.main.config import (
    MainUIMainWindowConfig,
    MainUIMainWindowShortcutConfig,
)
from app.lib.expressions import script_from_config

logger = logging.getLogger(__name__)

#: Латинская буква -> кириллический эквивалент той же физической клавиши
#: (стандартная русская ЙЦУКЕН). Для сопоставления шорткатов независимо
#: от текущей раскладки клавиатуры.
LAYOUT_PAIRS: dict[str, str] = {
    "q": "й",
    "w": "ц",
    "e": "у",
    "r": "к",
    "t": "е",
    "y": "н",
    "u": "г",
    "i": "ш",
    "o": "щ",
    "p": "з",
    "a": "ф",
    "s": "ы",
    "d": "в",
    "f": "а",
    "g": "п",
    "h": "р",
    "j": "о",
    "k": "л",
    "l": "д",
    "z": "я",
    "x": "ч",
    "c": "с",
    "v": "м",
    "b": "и",
    "n": "т",
    "m": "ь",
}

#: Обратный маппинг Qt.Key кириллической клавиши -> Qt.Key латинского
#: аналога той же физической клавиши. Строится из LAYOUT_PAIRS; при
#: сопоставлении нормализует клавишу события к «канонической» латинской.
CYRILLIC_TO_LATIN: dict[int, int] = {
    int(Qt.Key(ord(cyr.upper()))): int(Qt.Key(ord(lat.upper())))
    for lat, cyr in LAYOUT_PAIRS.items()
}


def extend_layout_map(layout_map: dict[str, str]) -> None:
    """Дополнить таблицу соответствия раскладок пользовательской.

    Args:
        layout_map: Словарь «латинская буква -> символ той же физической
            клавиши в раскладке пользователя» (из конфига layout_map).
            Записи перезаписывают встроенные (ЙЦУКЕН).
    """
    for latin, alt in layout_map.items():
        latin = latin.strip().lower()[:1]
        alt = alt.strip().lower()[:1]
        if not latin or not alt or latin == alt:
            continue
        LAYOUT_PAIRS[latin] = alt
    CYRILLIC_TO_LATIN.clear()
    CYRILLIC_TO_LATIN.update(
        {
            int(Qt.Key(ord(cyr.upper()))): int(Qt.Key(ord(lat.upper())))
            for lat, cyr in LAYOUT_PAIRS.items()
        }
    )


#: Таймаут последовательности клавиш (мс): нажатия дальше этого
#: промежутка начинают новую последовательность.
SEQUENCE_TIMEOUT_MS = 1000

Combo = tuple[int, int]  # (модификаторы, Qt.Key)
Node = dict  # шаг дерева: Combo -> Node, лист содержит CALLBACK_KEY

CALLBACK_KEY = "__callback__"
#: Действие окна «отмена»: Esc/StandardKey.Cancel закрывает открытую форму,
#: а вне её выходит из полного экрана (MainWindow.cancel_action).
CANCEL_ACTION = "cancel_action"
#: Метка листа «нажатие привязано к cancel_action»: в полях ввода такая
#: клавиша остаётся отменой (Esc/StandardKey.Cancel), а не набором текста.
CANCEL_KEY = "__cancel__"
#: Служебные ключи узла дерева (не шаги последовательности).
SERVICE_KEYS = frozenset({CALLBACK_KEY, CANCEL_KEY})


def _normalize_key(key: int) -> int:
    """Клавиша события -> каноническая (латинская) клавиша.

    Кириллические клавиши маппятся в латинский аналог той же физической
    клавиши (ЙЦУКЕН); остальные возвращаются как есть.
    """
    return CYRILLIC_TO_LATIN.get(key, key)


def _canonical_combo(modifiers: int, key: int) -> Combo:
    """(модификаторы, клавиша события) -> каноническая пара дерева."""
    return (modifiers, _normalize_key(key))


def _trigger_steps(trigger: str) -> list[Combo]:
    """Разобрать триггер в шаги последовательности (канонические пары).

    Одиночный триггер (``"B"``, ``"Ctrl+Shift+F"``) — один шаг;
    последовательность (``"G G"``, ``"Ctrl+K B"``) — шаг на нажатие,
    шаги разделяются пробелом, модификаторы внутри шага — ``+``.

    Args:
        trigger: Строка триггера из конфигурации.

    Returns:
        Список шагов; пустой — триггер не распознан.
    """
    steps: list[Combo] = []
    for step in trigger.split(" "):
        if not step:
            continue
        sequence = QKeySequence(step)
        if not sequence.count():
            logger.warning("Shortcut step '%s' is not recognized", step)
            return []
        combination = sequence[0]  # type: ignore[index]
        if combination.key() == Qt.Key.Key_unknown:
            logger.warning("Shortcut step '%s' is not recognized", step)
            return []
        steps.append(
            (int(combination.keyboardModifiers().value), int(combination.key()))
        )
    return steps


def trigger_keys(trigger: str) -> set[Combo]:
    """Разобрать триггер конфига в набор канонических (модификаторы, Key).

    Args:
        trigger: Строка триггера из конфигурации.

    Returns:
        Множество пар (int-модификаторы, int-код Qt.Key); пустое —
        триггер не распознан.
    """
    steps = _trigger_steps(trigger)
    return {steps[0]} if steps else set()


class ShortcutEngine(QObject):
    """Создаёт шорткаты из конфигурации и исполняет их действия.

    Действие шортката — либо метод окна по имени (из белого списка
    ``ALLOWED_ACTIONS``), либо пользовательский скрипт, исполняемый в
    контексте окна (см. ``script_context``).

    Поддерживаются множественные модификаторы (``Ctrl+Shift+F``),
    последовательности клавиш (``"G G"``, ``"Ctrl+K B"``) и
    раскладко-независимое сопоставление (ЙЦУКЕН).
    """

    #: Методы окна, разрешённые в ``action`` шортката. getattr без
    #: списка биндил на окне всё, включая close() и deleteLater().
    ALLOWED_ACTIONS: frozenset[str] = frozenset(
        {
            "toggle_pause",
            "tap_tempo",
            "reset_tap_tempo",
            "display_next_slide",
            "display_previous_slide",
            "reset_beat_progress",
            "reset_pattern_progress",
            "next_beat",
            "prev_beat",
            "next_pattern",
            "prev_pattern",
            "toggle_fullscreen",
            "enter_fullscreen",
            "enter_fullscreen_clean",
            "enter_fullscreen_panels",
            "toggle_overlay",
            "open_config_editor",
            "exit_fullscreen",
            "cancel_action",
            "show_tags_dialog",
            "vote_slide",
            "push_slide_metadata",
            "dump_channel_metrics",
            "show_calibration_dialog",
        }
    )

    def __init__(
        self,
        window,  # MainWindow (утинная типизация: hasattr + script_context)
        parent,  # QWidget-родитель для eventFilter
        config: MainUIMainWindowConfig | None,
    ) -> None:
        """Запомнить окно и собрать префиксное дерево шорткатов."""
        # parent может быть пустышкой в тестах — QObject-родитель только
        # если он им является
        super().__init__(parent if isinstance(parent, QObject) else None)
        self._window = window
        self._parent = parent
        self._config = config
        self._roots: Node = {}  # шаг Combo -> поддерево; лист: CALLBACK_KEY
        self._sequence_pos: Node | None = None
        self._sequence_timer = QTimer()
        self._sequence_timer.setSingleShot(True)
        self._sequence_timer.setInterval(SEQUENCE_TIMEOUT_MS)
        self._sequence_timer.timeout.connect(self._reset_sequence)

    def set_config(self, config: MainUIMainWindowConfig | None) -> None:
        """Заменить конфиг шорткатов (для пересборки после apply_config)."""
        self._config = config

    def create_shortcuts(self) -> None:
        """Собрать префиксное дерево и включить перехват нажатий.

        Клавиши сопоставляются через eventFilter окна (раскладко-независимо,
        см. модульный докстринг), поэтому QShortcut не используется.
        Пользовательский layout_map расширяет таблицу раскладок.
        Повторный вызов пересобирает дерево:
        старые callback-и в узлах заменяются, дубликаты шагов не плодятся.
        """
        self._roots = {}
        if not self._config:
            return
        if self._config.layout_map:
            extend_layout_map(self._config.layout_map)

        standard_keys_map: dict[str, Qt.Key] = {
            # QKeySequence.Cancel — Escape (Key_Cancel — отдельная
            # мультимедийная клавиша, не Esc!)
            "StandardKey.Cancel": Qt.Key.Key_Escape,
            "StandardKey.MoveToNextChar": Qt.Key.Key_Right,
            "StandardKey.MoveToPreviousChar": Qt.Key.Key_Left,
        }

        for shortcut in self._config.shortcuts:
            callback = self._callback(shortcut=shortcut)
            if not callback:
                continue
            if shortcut.trigger in standard_keys_map:
                steps: list[Combo] = [(0, int(standard_keys_map[shortcut.trigger]))]
            else:
                steps = _trigger_steps(shortcut.trigger)
            if not steps:
                logger.warning(
                    "Shortcut trigger '%s' is not recognized, skipped",
                    shortcut.trigger,
                )
                continue
            node = self._roots
            for step in steps:
                node = node.setdefault(step, {})
            node[CALLBACK_KEY] = callback
            if shortcut.action == CANCEL_ACTION:
                # отмена остаётся отменой и в поле ввода (см. eventFilter)
                node[CANCEL_KEY] = True

        # Фильтр ставится на QApplication, а не на окно: фильтры предков
        # не видят KeyPress, отправленные напрямую виджету в фокусе
        # (QGraphicsView), — фильтр на окне ловил нажатия, только когда
        # фокус был на самом окне. Глобальный фильтр получает все события;
        # eventFilter отсекает всё, кроме KeyPress/ShortcutOverride.
        app = QApplication.instance()
        if app is None:  # pragma: no cover — движок живёт только в GUI
            logger.warning("QApplication not available, shortcuts disabled")
            return
        app.installEventFilter(self)

    def _is_own_window(self, window: QWindow) -> bool:
        """QWindow — окно самого показа (главное окно или откреплённая панель)?

        Платформа отдаёт нажатие СНАЧАЛА в ``QWindow`` окна, и только затем
        QWidgetWindow передаёт его виджету с фокусом — на этой первой
        доставке адресат не виджет, и без проверки окна шорткат срабатывал
        даже в диалоге («добавить компонент»: имя не набрать).

        Сравниваются только СВОИ окна (``windowHandle()`` главного окна и
        его плавающих доков): перебор ``QApplication.topLevelWidgets()``
        или ``QWindow.focusObject()`` дёргает чужие C++-объекты из фильтра
        событий — PySide отдаёт focusObject с владением, и меню/диалоги Qt
        умирали при первом же событии окна.

        Args:
            window: Окно-адресат события.

        Returns:
            True, если окно принадлежит главному окну показа.
        """
        try:
            if self._window.windowHandle() is window:
                return True
            return any(
                dock.isFloating() and dock.windowHandle() is window
                for dock in self._window.findChildren(QDockWidget)
            )
        except RuntimeError:
            # фильтр живёт на QApplication и переживает удаление окна
            return False

    def _target_widget(self, obj) -> QWidget | None:
        """Виджет-адресат события, если адресат — виджет (или наше окно).

        Не-виджетовые адресаты (QWindow диалога, сцена, модель, action)
        остаются неразрешёнными: их принадлежность определяет вызывающий
        код, а разыскивать виджет по чужим объектам из фильтра событий
        нельзя (см. :meth:`_is_own_window`).

        Args:
            obj: Объект-адресат события.

        Returns:
            Виджет-адресат либо None.
        """
        if isinstance(obj, QWidget):
            return obj
        if isinstance(obj, QWindow) and self._is_own_window(obj):
            return self._window
        return None

    def _belongs_to_window(self, obj) -> bool:
        """Событие адресовано главному окну (или его панели), а не диалогу?

        Фильтр стоит на QApplication и получает нажатия ВСЕХ окон, включая
        модальные диалоги поверх полноэкранного показа. Без этой проверки
        Esc в диалоге рейтинга/тегов уходил в cancel_action и выключал
        полный экран вместо закрытия диалога: диалог ждал Esc, а шорткат
        срабатывал первым. По той же причине буквы съедались в формах
        редактора конфига — нажатие приходит сначала в QWindow диалога,
        и он не должен считаться главным окном.

        Своими считаются главное окно, его дети (дисплей, оверлей) и
        откреплённые dock-панели (их parentWidget — главное окно).
        Остальные окна (диалоги, окно конфигурации) чужие.

        Args:
            obj: Объект-адресат события.

        Returns:
            True, если нажатие обслуживает главное окно показа.
        """
        widget: QWidget | None = self._target_widget(obj)
        if widget is None:
            if isinstance(obj, QWindow):
                # окно не наше (диалог, редактор конфига, меню, popup)
                return False
            # прочие не-виджетовые адресаты (сцена, модель): принадлежность
            # не определить — прежнее поведение, не глушить шорткаты целиком
            return True
        while widget is not None:
            if widget is self._window:
                return True
            if widget.isWindow():
                return (
                    isinstance(widget, QDockWidget)
                    and widget.parentWidget() is self._window
                )
            widget = widget.parentWidget()
        return False

    def eventFilter(  # pylint: disable=invalid-name,unused-argument
        self, obj, event
    ) -> bool:
        """Перехват нажатий клавиш: сопоставить с деревом шорткатов."""
        # нажатие в диалоге/другом окне обслуживает само окно: Esc закрывает
        # диалог, а не выключает полный экран, и шорткаты там не работают
        own_event = self._belongs_to_window(obj)
        if own_event and event.type() == QEvent.Type.ShortcutOverride and self._roots:
            # Стрелки — встроенные QShortcut-ы скроллинга QGraphicsView/
            # QScrollBar: Qt шлёт ShortcutOverride, скроллбар его принимает,
            # и KeyPress до нашего фильтра не доходит. Если клавиша — наш
            # шорткат, принимаем ShortcutOverride (QShortcut не сработает,
            # нажатие продолжит доставку как обычный KeyPress). Возврат
            # False — не блокировать доставку: блокировка на этом типе
            # события прерывает и последующий KeyPress.
            combo = _canonical_combo(int(event.modifiers().value), int(event.key()))
            if combo in self._roots:
                event.accept()
            return False
        if not own_event or event.type() != QEvent.Type.KeyPress or not self._roots:
            return False
        combo = _canonical_combo(int(event.modifiers().value), int(event.key()))
        typing = self._is_typing_context(obj)
        if (
            typing
            and not (
                int(event.modifiers().value)
                & (
                    Qt.KeyboardModifier.ControlModifier.value
                    | Qt.KeyboardModifier.AltModifier.value
                    | Qt.KeyboardModifier.MetaModifier.value
                )
            )
            and not self._is_cancel_press(combo, event)
        ):
            # фокус в текстовом поле, модификаторов нет: не перехватывать,
            # буквы должны набираться (шорткаты с Ctrl/Alt/Meta работают).
            # Отмена (cancel_action) — исключение: она не набирает текст.
            return False
        node = self._sequence_pos if self._sequence_pos is not None else self._roots
        if combo not in node:
            # не продолжение: сброс накопления и, если клавиша сама —
            # начало нового шортката, обработать её сразу
            self._sequence_pos = None
            if combo not in self._roots:
                return False
            node = self._roots[combo]
        else:
            node = node[combo]
        callback = node.get(CALLBACK_KEY)
        if callback is not None and not (set(node) - SERVICE_KEYS):
            # лист: полное совпадение — исполнить и сбросить накопление
            callback()
            self._sequence_pos = None
            return True
        # промежуточный узел: ждать продолжения последовательности
        self._sequence_pos = node
        self._sequence_timer.start()
        return True

    @staticmethod
    def _is_text_widget(widget: QWidget) -> bool:
        """Виджет — поле ввода текста (или число спинбокса)?"""
        return isinstance(
            widget, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)
        )

    def _is_typing_context(self, obj) -> bool:
        """Нажатие попало туда, где пользователь набирает текст?

        Проверяется цель доставки KeyPress (obj и её родители); для QWindow
        первой доставки платформы — виджет верхнего уровня этого окна.

        Если в цепочке цели поля ввода нет, берётся виджет фокуса того же
        окна: необработанный KeyPress всплывает от поля к родителям
        (QWidget::event пробрасывает клавишу вверх), и движок видит нажатие
        второй раз уже с адресатом-окном — без этой проверки буква,
        набранная в поле главного окна, срабатывала как шорткат.
        """
        widget: QWidget | None = self._target_widget(obj)
        focus = widget
        while focus is not None:
            if self._is_text_widget(focus):
                return True
            focus = focus.parentWidget()
        app = QApplication.instance()
        if not isinstance(app, QApplication):  # pragma: no cover — GUI-only
            return False
        # focusWidget() окна (QApplication.focusWidget() пуст в offscreen и
        # в окнах без активации); QWindow.focusObject() не используется —
        # PySide передаёт владение и убивает C++-объект
        focused = widget.focusWidget() if widget is not None else None
        if focused is None:
            focused = app.focusWidget()
            # поле ввода чужого окна (диалога, редактора) не делает нажатие
            # в главном окне набором текста
            if focused is not None and widget is not None:
                if focused.window() is not widget.window():
                    return False
        if focused is None:
            return False
        typing_focus: QWidget | None = focused
        while typing_focus is not None:
            if self._is_text_widget(typing_focus):
                return True
            typing_focus = typing_focus.parentWidget()
        return False

    def _is_cancel_press(self, combo: Combo, event) -> bool:
        """Нажатие в поле ввода — настроенная отмена (cancel_action), не текст?

        Отмена не набирает символ: Esc (StandardKey.Cancel), F-клавиши.
        Клавиша считается отменой, если она привязана к ``cancel_action`` и не
        производит печатного текста — буква, цифра или пробел продолжают
        набираться, даже если пользователь назначил их на отмену.

        Args:
            combo: Каноническая пара (модификаторы, клавиша) события.
            event: Событие нажатия (QKeyEvent).

        Returns:
            True, если нажатие обслуживает отмена, а не набор текста.
        """
        if event.text() and event.text().isprintable():
            # у непечатных клавиш text() пуст, а ''.isprintable() == True
            return False
        node = self._roots.get(combo)
        return bool(node and node.get(CANCEL_KEY))

    def _reset_sequence(self) -> None:
        """Таймаут последовательности: исполнить накопленный лист, сброс.

        Если накопленный узел — лист с callback'ом (одиночный шорткат,
        являющийся также префиксом последовательности, например ``B`` при
        ``"B B"``), по таймауту исполняется его callback: одиночный
        шорткат не теряется, если пользователь не продолжил нажатия.
        """
        if self._sequence_pos is not None:
            callback = self._sequence_pos.get(CALLBACK_KEY)
            if callback is not None:
                callback()
        self._sequence_pos = None

    def _callback(
        self, shortcut: MainUIMainWindowShortcutConfig
    ) -> Callable[[], None] | None:
        """Выбрать callback для шортката: метод по имени либо скрипт.

        Args:
            shortcut: Конфигурация одного шортката.

        Returns:
            Callable без аргументов либо None, если действие не задано.
        """
        if shortcut.action:
            if shortcut.action not in self.ALLOWED_ACTIONS:
                logger.warning(
                    "Shortcut action '%s' is not in the allowed list, skipped",
                    shortcut.action,
                )
            elif hasattr(self._window, shortcut.action):
                return getattr(self._window, shortcut.action)
        if shortcut.script:
            # код шортката подчиняется гейту согласия: без
            # согласия файловый скрипт не загружается, --no-scripts — никакой
            policy = getattr(self._config, "code", None)
            script = script_from_config(shortcut.script, policy)
            if script is None:
                return None
            return lambda: script.exec(context=self.script_context())
        return None

    def script_context(self) -> dict[str, Any]:
        """Собрать контекст выполнения пользовательских скриптов шорткатов."""
        window = self._window
        return {
            "log": lambda data: window.logger.info(pformat(data)),
            "display_next_slide": window.display_next_slide,
            "display_previous_slide": window.display_previous_slide,
            "reset_beat_progress": window.reset_beat_progress,
            "reset_pattern_progress": window.reset_pattern_progress,
            "next_beat": window.next_beat,
            "prev_beat": window.prev_beat,
            "next_pattern": window.next_pattern,
            "prev_pattern": window.prev_pattern,
            "get_status": lambda: window.status.value,
        }


__all__ = [
    "ShortcutEngine",
    "CANCEL_ACTION",
    "trigger_keys",
    "LAYOUT_PAIRS",
    "CYRILLIC_TO_LATIN",
    "SEQUENCE_TIMEOUT_MS",
    "extend_layout_map",
]
