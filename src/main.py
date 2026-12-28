"""Точка входа showtime: сборка приложения и запуск хоста."""

import logging
import signal
import sys

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QTimer

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication
from wakepy import keep

from app.lib.args import ArgNamespace, parse_args
from app.lib.config.bundle import CONFIG_NAME, is_bundle
from app.lib.config.code_consent import (
    CONSENT_ACCEPTED,
    CodeConsentError,
    resolve_code_policy,
)
from app.lib.config.config import Config
from app.lib.host import Host
from app.lib.i18n import _
from app.lib.log import setup_logger
from app.lib.save_pid import save_pid
from app.ui.theme import load_theme


def create_app(gui: bool = True):
    """Создать Qt-приложение: GUI-вариант или консольный (без GUI).

    Args:
        gui: создать ``QApplication`` (True) либо ``QCoreApplication``.
    """
    if gui:
        app = QApplication()
        load_theme(app)
        return app
    return QCoreApplication()


def _apply_ui_language(config_file_path: str) -> None:
    """Прочитать ui.language из файла конфига (мягко) и применить к i18n.

    Вызывается ДО создания окон: переводы берутся при построении строк.
    Ошибки чтения/валидации не прерывают запуск — дефолтный язык.
    """
    import json
    from pathlib import Path

    from app.lib.i18n import set_language

    path = config_file_path
    if is_bundle(path):
        # пакет: язык берётся из его config.json
        path = str(Path(path) / CONFIG_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        language = (data.get("ui") or {}).get("language")
        set_language(language if language is None else str(language))
    except (OSError, ValueError, AttributeError):
        pass  # нет файла/битый json — остаётся дефолтный язык


def run_config_editor(args: ArgNamespace, logger) -> None:
    """Открыть редактор схемы конфигурации и выйти после его закрытия.

    Конфиг загружается мягко: ошибки валидации не прерывают запуск —
    редактор открывается с тем, что удалось распарсить (пустая схема
    при полном провале), ошибки показываются валидацией при сохранении.

    Args:
        args: аргументы командной строки (путь к конфигу).
        logger: логгер; также используется обработчиком SIGINT.
    """
    import json
    import os

    from marshmallow import ValidationError

    from app.lib.component.ui.config_editor.editor_window import ConfigEditorWindow
    from app.lib.component.ui.config_editor.model import EditorModel
    from app.lib.config.data import ConfigDataSchema

    _apply_ui_language(args.config_file_path)
    app = create_app(gui=True)
    # Ctrl+C в терминале завершает редактор так же, как обычный запуск.
    # Python-обработчик сигнала получает управление только когда Qt-цикл
    # просыпается; у редактора нет собственных таймеров, поэтому будим
    # цикл периодическим нулевым таймером.
    signal.signal(signal.SIGINT, get_sigint_handler(app=app, logger=logger))
    keepalive = QTimer()
    keepalive.setInterval(200)
    keepalive.timeout.connect(lambda: None)
    keepalive.start()
    model = EditorModel()
    if os.path.exists(args.config_file_path):
        data = None
        try:
            with open(args.config_file_path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as error:
            logging.getLogger(__name__).warning(
                "Config load for editor: %s — opening with empty schema", error
            )
        if data is not None:
            # валидация только предупреждает: в модель берём сырьё, чтобы
            # невалидный конфиг (например, перевёрнутая связь) можно было
            # открыть и исправить, а не получить пустую схему
            try:
                ConfigDataSchema().load(data)
            except ValidationError as error:
                logging.getLogger(__name__).warning(
                    "Config invalid, opening anyway: %s", error.messages
                )
            try:
                model = EditorModel.from_config_data(data)
            except (AttributeError, TypeError, ValueError) as error:
                logging.getLogger(__name__).warning(
                    "Config model: %s — opening with empty schema", error
                )
    window = ConfigEditorWindow(model)
    # build.py кладёт оба QSS (dark + light) — своп без перегенерации
    if isinstance(app, QApplication):
        load_theme(app, model.editor_theme)
    window.default_save_path = args.config_file_path
    window.show()
    app.exec()


def get_sigint_handler(app: QCoreApplication | QApplication, logger):
    """Построить обработчик SIGINT, аккуратно завершающий Qt-цикл.

    Args:
        app: Qt-приложение, чей ``quit`` вызывается по сигналу.
        logger: логгер для записи факта получения SIGINT.
    """

    def sigint_handler(_signum, _frame) -> None:
        """Записать событие и корректно завершить Qt-приложение.

        closeAllWindows нужен, когда SIGINT приходит во время модального
        диалога: dialog.exec() крутит вложенный цикл событий, который
        app.quit() не завершает — без закрытия диалогов выход зависает.
        Вызов делается через getattr: у QCoreApplication (gui=False)
        closeAllWindows нет, а там модальных циклов не бывает.
        """
        logger.info("SIGINT received. Shutting down application.")
        close_all = getattr(app, "closeAllWindows", None)
        if close_all is not None:
            close_all()
        app.quit()

    return sigint_handler


def _consent_asker(app: QCoreApplication | QApplication, logger):
    """Построить интерактивный запрос согласия: диалог GUI либо терминал.

    Returns:
        Функция ``ask(text) -> bool`` либо ``None``, если спросить нечем
        (нет GUI и stdin не терминал) — тогда гейт даст явную ошибку.
    """
    if isinstance(app, QApplication):
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QMessageBox

        def ask_gui(text: str) -> bool:
            answer = QMessageBox.question(
                None,
                _("Run code from this config?"),
                text,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            return answer == QMessageBox.StandardButton.Yes

        return ask_gui

    if sys.stdin is not None and sys.stdin.isatty():

        def ask_terminal(text: str) -> bool:
            print(text)
            try:
                answer = input("Allow? [y/N]: ")
            except EOFError:
                return False
            return answer.strip().lower() in CONSENT_ACCEPTED

        return ask_terminal

    logger.warning("no GUI and no TTY: cannot ask for code consent")
    return None


def _trusted_config_dir() -> str:
    """Каталог доверенного расположения конфига (рядом с приложением)."""
    import os

    from app.lib.args.args import default_config_path

    return os.path.dirname(os.path.abspath(default_config_path))


def apply_code_consent(
    config: Config, args: ArgNamespace, app: QCoreApplication | QApplication, logger
) -> None:
    """Решить, что разрешено исполнять, и раздать решение компонентам.

    Пакет всегда требует согласия; обычный конфиг — только если он
    ссылается на кодовые файлы и лежит вне каталога установки.

    Raises:
        SystemExit: спросить нечем и флагов нет (явная ошибка, не
            молчаливый запуск).
    """
    trusted = False
    if config.bundle is None:
        import os

        trusted = os.path.dirname(
            os.path.abspath(config.config_file_path)
        ) == os.path.abspath(_trusted_config_dir())
    try:
        policy = resolve_code_policy(
            code_files=config.code_files,
            fingerprint=config.code_fingerprint,
            no_scripts=getattr(args, "no_scripts", False),
            allow_code=getattr(args, "allow_code", False),
            trusted=trusted,
            manifest=config.code_manifest,
            ask=_consent_asker(app=app, logger=logger),
        )
    except CodeConsentError as error:
        logger.error("%s", error.report)
        sys.exit(2)
    config.apply_code_policy(policy)


def main(args: ArgNamespace) -> None:
    """Настроить логирование и запустить хост со сконфигурированными компонентами.

    Args:
        args: разобранные аргументы командной строки.
    """
    setup_logger(level=args.logging_level.to_logging_level())
    save_pid()
    logger = logging.getLogger(__name__)

    if getattr(args, "calibrate", False):
        # калибровка — консольное действие: ни окна, ни хоста, ни wakepy
        from app.lib.audio.calibration_cli import main as calibrate_main

        sys.exit(calibrate_main(args.config_file_path))

    _apply_ui_language(args.config_file_path)

    if getattr(args, "edit", False):
        if getattr(args, "bundle", None) or is_bundle(args.config_file_path):
            logger.error(
                "Opening a bundle in the config editor is not supported yet: "
                "edit config.json inside the bundle directly"
            )
            sys.exit(2)
        run_config_editor(args, logger)
        return

    app = create_app(args.gui)
    config = Config(args)
    apply_code_consent(config=config, args=args, app=app, logger=logger)
    # Register the SIGINT handler
    signal.signal(signal.SIGINT, get_sigint_handler(app=app, logger=logger))
    # Ctrl+C в терминале: Python-обработчик получает управление только
    # когда Qt-цикл будит интерпретатор. Во время паузы битовый таймер
    # стоит и будить цикл некому — держим нулевой keepalive-таймер
    # (как в run_config_editor).
    keepalive = QTimer()
    keepalive.setInterval(200)
    keepalive.timeout.connect(lambda: None)
    keepalive.start()
    host = Host(config=config, app=app)
    host.run()
    sys.exit(app.exec())


if __name__ == "__main__":
    # --help/--version выходят внутри parse_args: не будим wakepy и не
    # пишем pidfile ради справки или версии.
    parsed_args = parse_args()
    with keep.presenting():
        main(args=parsed_args)
