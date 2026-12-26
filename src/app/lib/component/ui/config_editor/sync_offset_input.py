"""Визуальный трим эмиссии битов таймлайна (`sync_offset_ms`, этап 4b).

SyncOffsetInput — надпись с текущим значением и три кнопки: «опаздывают»
(+5 мс), «спешат» (−5 мс) и «сброс 0». Пользователь не вводит
отрицательных чисел: смысл остаётся одним знако-определённым числом

    t_emit = точка сетки − sync_offset_ms

и правило одно: биты опаздывают относительно музыки — значение
увеличивается, спешат — уменьшается. Два разных правила «меняем так/этак»
тестом не проверить.

Контракт value()/setValue() совпадает с QDoubleSpinBox — сборщик формы
(component_form._make_editor/_collect_form) работает с ним тем же кодом,
что и с числовым полем.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from app.lib.i18n import _

# шаг кнопок, мс
SYNC_OFFSET_STEP_MS = 5.0


class SyncOffsetInput(QWidget):
    """Трим `sync_offset_ms`: кнопки ±шаг и сброс вместо поля ввода."""

    def __init__(self, value: float = 0.0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = float(value or 0.0)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._label = QLabel()
        self._label.setMinimumWidth(64)
        layout.addWidget(self._label)

        late = QPushButton(_("Late (+5 ms)"))
        late.setToolTip(
            _("Beats lag behind the music — increase the offset by {step} ms").format(
                step=int(SYNC_OFFSET_STEP_MS)
            )
        )
        late.clicked.connect(lambda: self._shift(SYNC_OFFSET_STEP_MS))
        layout.addWidget(late)

        early = QPushButton(_("Early (−5 ms)"))
        early.setToolTip(
            _("Beats run ahead of the music — decrease the offset by {step} ms").format(
                step=int(SYNC_OFFSET_STEP_MS)
            )
        )
        early.clicked.connect(lambda: self._shift(-SYNC_OFFSET_STEP_MS))
        layout.addWidget(early)

        reset = QPushButton(_("Reset 0"))
        reset.clicked.connect(lambda: self.setValue(0.0))
        layout.addWidget(reset)

        self._refresh()

    def value(self) -> float:
        """Текущее значение трима, мс."""
        return self._value

    def setValue(self, value: float) -> None:  # noqa: N802 (QDoubleSpinBox-контракт)
        """Установить значение трима, мс."""
        self._value = float(value)
        self._refresh()

    def _shift(self, delta_ms: float) -> None:
        self.setValue(self._value + delta_ms)

    def _refresh(self) -> None:
        self._label.setText(f"{self._value:g} ms")


__all__ = ["SYNC_OFFSET_STEP_MS", "SyncOffsetInput"]
