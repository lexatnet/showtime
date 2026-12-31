"""Диалог «Code execution»: что исполнялось в этом запуске и что запомнено.

Гейт согласия решает судьбу кода ДО создания окна, поэтому диалог ничего не
перезапускает: он показывает состояние и меняет только стор решений
(``app.lib.config.consent_store``). Кнопки действуют со следующего запуска —
иначе клик выглядел бы несработавшим, потому что скрипты этого запуска уже
импортированы либо пропущены.

Две строки состояния отвечают разным вопросам:

- «this run» — ``CodePolicy.reason``: что произошло при старте (флаг,
  доверенное расположение, запомненное решение, ответ в этом запуске);
- «next launch» — решение в сторе по отпечатку: «allowed (remembered
  decision)», «restricted (remembered decision)» или «not remembered».

Диалог не тянет Qt-независимый слой в окно: стор и политику передаёт
вызывающий (``MainWindow.show_code_execution_dialog``).
"""

import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.lib.code_policy import CodePolicy
from app.lib.config.consent_store import (
    DECISION_ALLOW,
    DECISION_DENY,
    ConsentStore,
)
from app.lib.i18n import _
from app.lib.version import get_version

logger = logging.getLogger(__name__)


def _run_state_labels() -> dict[str, str]:
    """Подписи состояний текущего запуска по ``CodePolicy.reason``.

    Словарь собирается в вызове, а не на уровне модуля: текст берётся из
    каталога тогда, когда диалог уже создан (язык применён раньше).
    """
    return {
        "no code": _("no code files"),
        "--no-scripts": _("scripts disabled (--no-scripts)"),
        "--allow-code": _("allowed (--allow-code)"),
        "trusted location": _("allowed (trusted location)"),
        "remembered allow": _("allowed (remembered decision)"),
        "remembered deny": _("restricted (remembered decision)"),
        "consent granted": _("allowed (confirmed this run)"),
        "consent declined": _("restricted (declined this run)"),
    }


def run_state_text(policy: CodePolicy) -> str:
    """Текст «this run» для политики исполнения (неизвестная причина — как есть)."""
    return _run_state_labels().get(policy.reason, policy.reason)


def next_launch_text(decision: str | None) -> str:
    """Текст «next launch» по решению в сторе (``None`` — решения нет)."""
    if decision == DECISION_ALLOW:
        return _("allowed (remembered decision)")
    if decision == DECISION_DENY:
        return _("restricted (remembered decision)")
    return _("not remembered: you will be asked")


class CodeExecutionDialog(QDialog):
    """Показать политику запуска и записать/отозвать запомненное решение.

    ``Allow for this configuration`` пишет в стор ``allow``, ``Forget
    decision`` удаляет запись по отпечатку; живой реимпорт скриптов не
    делается. Кнопки неактивны, когда действовать нечем: без отпечатка
    (кода нет или задан ``--no-scripts``) и без записи (отзывать нечего).
    """

    # pylint: disable-next=too-many-arguments
    def __init__(
        self,
        policy: CodePolicy,
        manifest: list[str] | tuple[str, ...],
        store: ConsentStore,
        *,
        config_path: str | None = None,
        app_version: str = "",
        parent: QWidget | None = None,
    ) -> None:
        """Собрать диалог по политике, манифесту и стору.

        Args:
            policy: политика текущего запуска (``Config.code_policy``).
            manifest: строки со списком кодовых файлов (``Config.code_manifest``).
            store: стор запомненных решений.
            config_path: путь конфига — метаданные записи и отзыва.
            app_version: версия приложения для записи (по умолчанию текущая).
            parent: родитель окна.
        """
        super().__init__(parent)
        self._policy = policy
        self._manifest = tuple(manifest)
        self._store = store
        self._config_path = config_path
        self._app_version = app_version or get_version()
        self._fingerprint = policy.fingerprint

        self.setWindowTitle(_("Code execution"))
        self._run_label: QLabel | None = None
        self._next_label: QLabel | None = None
        self._status_label: QLabel | None = None
        self._allow_button: QPushButton | None = None
        self._forget_button: QPushButton | None = None
        self._build()
        self.refresh()

    # ------------------------------ построение ------------------------------

    def _build(self) -> None:
        """Разложить строки состояния, список файлов, подсказку и кнопки."""
        layout = QVBoxLayout(self)

        self._run_label = QLabel(self)
        self._run_label.setObjectName("code_run_state")
        layout.addWidget(self._run_label)

        self._next_label = QLabel(self)
        self._next_label.setObjectName("code_next_state")
        layout.addWidget(self._next_label)

        layout.addWidget(self._files_box())

        hint = QLabel(
            _(
                "A decision applies from the next launch: the scripts of this "
                "run are already loaded or skipped. Editing the config or any "
                "code file resets the decision and asks again."
            ),
            self,
        )
        hint.setWordWrap(True)
        hint.setObjectName("code_hint")
        layout.addWidget(hint)

        self._status_label = QLabel(self)
        self._status_label.setObjectName("code_status")
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        self._allow_button = QPushButton(_("Allow for this configuration"), self)
        self._allow_button.setObjectName("code_allow")
        self._allow_button.clicked.connect(self.allow)
        buttons.addButton(self._allow_button, QDialogButtonBox.ButtonRole.ApplyRole)

        self._forget_button = QPushButton(_("Forget decision"), self)
        self._forget_button.setObjectName("code_forget")
        self._forget_button.clicked.connect(self.forget)
        buttons.addButton(self._forget_button, QDialogButtonBox.ButtonRole.ResetRole)

        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _files_box(self) -> QGroupBox:
        """Список кодовых файлов, к которым привязано решение."""
        box = QGroupBox(_("Code files"), self)
        box.setObjectName("code_files_box")
        inner = QVBoxLayout(box)
        text = "\n".join(self._manifest) if self._manifest else _("none")
        files = QLabel(text, box)
        files.setObjectName("code_files")
        files.setWordWrap(True)
        inner.addWidget(files)
        return box

    # ------------------------------ состояние -------------------------------

    def refresh(self) -> None:
        """Перечитать стор и пересчитать тексты и доступность кнопок."""
        decision = self._store.decision(self._fingerprint)
        if self._run_label is not None:
            self._run_label.setText(
                _("This run: {}").format(run_state_text(self._policy))
            )
        if self._next_label is not None:
            self._next_label.setText(
                _("Next launch: {}").format(next_launch_text(decision))
            )
        if self._allow_button is not None:
            self._allow_button.setEnabled(bool(self._fingerprint))
        if self._forget_button is not None:
            self._forget_button.setEnabled(
                bool(self._fingerprint) and decision is not None
            )

    def allow(self) -> None:
        """Запомнить разрешение для этой конфигурации (со следующего запуска)."""
        if not self._fingerprint:
            return
        try:
            self._store.remember(
                self._fingerprint,
                DECISION_ALLOW,
                path=self._config_path or "",
                app_version=self._app_version,
            )
        except Exception as error:  # pylint: disable=broad-exception-caught
            # ошибка стора не валит окно: решение просто не записалось
            logger.warning("code consent: cannot remember allow: %s", error)
            self._set_status(_("Could not save the decision: {}").format(error))
            return
        logger.info(
            "code consent: allow remembered for %s (next launch)",
            self._fingerprint[:12],
        )
        self._set_status(_("Remembered: allow (applies after restart)"))
        self.refresh()

    def forget(self) -> None:
        """Удалить запомненное решение по отпечатку (со следующего запуска)."""
        if not self._fingerprint:
            return
        try:
            removed = self._store.forget_fingerprint(self._fingerprint)
        except Exception as error:  # pylint: disable=broad-exception-caught
            logger.warning("code consent: cannot forget decision: %s", error)
            self._set_status(_("Could not save the decision: {}").format(error))
            return
        if removed:
            logger.info(
                "code consent: decision forgotten for %s (next launch)",
                self._fingerprint[:12],
            )
            self._set_status(_("Decision forgotten (applies after restart)"))
        else:
            self._set_status(_("No remembered decision to forget"))
        self.refresh()

    def _set_status(self, text: str) -> None:
        """Показать результат последнего действия."""
        if self._status_label is not None:
            self._status_label.setText(text)

    # ------------------------------ для тестов ------------------------------

    @property
    def run_text(self) -> str:
        """Текст строки «this run» (пустая строка, если виджет не построен)."""
        return self._run_label.text() if self._run_label is not None else ""

    @property
    def next_text(self) -> str:
        """Текст строки «next launch» (пустая строка, если не построен)."""
        return self._next_label.text() if self._next_label is not None else ""

    @property
    def status_text(self) -> str:
        """Текст строки результата последнего действия."""
        return self._status_label.text() if self._status_label is not None else ""

    @property
    def allow_button(self) -> QPushButton | None:
        """Кнопка «Allow for this configuration»."""
        return self._allow_button

    @property
    def forget_button(self) -> QPushButton | None:
        """Кнопка «Forget decision»."""
        return self._forget_button


__all__ = [
    "CodeExecutionDialog",
    "next_launch_text",
    "run_state_text",
]
