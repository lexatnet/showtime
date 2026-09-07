import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# pylint: disable-next=no-name-in-module
import pytest
from PySide6.QtCore import QCoreApplication

from tests.support.qt_spy import QSignalSpy

_APP = None


@pytest.fixture(scope="session")
def qapp():
    global _APP
    if _APP is None:
        _APP = QCoreApplication([])
    return _APP


@pytest.fixture
def spy(qapp):
    def _spy(signal):
        return QSignalSpy(signal)

    return _spy
