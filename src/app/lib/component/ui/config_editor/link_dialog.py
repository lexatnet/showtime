"""Диалог выбора протоколов связи (чекбоксы по Protocol)."""

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.lib.dto.connection.protocol import Protocol
from app.lib.i18n import _


class LinkProtocolsDialog(QDialog):
    """Мультивыбор протоколов для связи source -> target."""

    def __init__(
        self,
        source: str,
        target: str,
        selected: list[str] | None = None,
        parent: QWidget | None = None,
        allowed: list[str] | None = None,
    ) -> None:
        """Диалог связи source -> target.

        ``allowed`` — протоколы, допустимые для этой пары и направления
        (см. ``app.lib.channel.roles.protocols_for_link``). None — показать
        все протоколы (совместимость с прямыми вызовами в тестах).
        Недопустимые протоколы в список не попадают: редактор не должен
        предлагать связь, которая валидна по схеме, но умрёт при линковке.
        """
        super().__init__(parent)
        self.setWindowTitle(_("Link: {} → {}").format(source, target))
        self.protocols: list[str] | None = None  # None = отмена

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(_("{} → {}: protocols").format(source, target)))
        self._checks: list[QCheckBox] = []
        offered = (
            list(Protocol)
            if allowed is None
            else [protocol for protocol in Protocol if protocol.value in allowed]
        )
        for protocol in offered:
            check = QCheckBox(protocol.value)
            check.setChecked(protocol.value in (selected or []))
            layout.addWidget(check)
            self._checks.append(check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        self.protocols = [check.text() for check in self._checks if check.isChecked()]
        self.accept()


__all__ = [
    "LinkProtocolsDialog",
]
