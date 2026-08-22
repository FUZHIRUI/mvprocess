from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_DISPLAY_NAME, APP_NAME
from .logging_config import configure_logging
from .main_window import MainWindow

logger = logging.getLogger(__name__)


def _install_exception_hook() -> None:
    def handle_exception(exc_type, exc_value, exc_traceback) -> None:  # noqa: ANN001
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_traceback))
        QMessageBox.critical(None, "程序错误", f"程序遇到未处理错误：\n{exc_value}")

    sys.excepthook = handle_exception


def main() -> int:
    log_file = configure_logging()
    logger.info("Starting %s, log file: %s", APP_NAME, log_file)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)

    _install_exception_hook()

    window = MainWindow()
    window.show()
    return app.exec()
