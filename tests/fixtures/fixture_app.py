"""A small, deterministic window for desktop integration tests.

Run as a subprocess: ``python tests/fixtures/fixture_app.py``. Tests only ever
interact with this window, never with the user's own applications.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

TITLE = "Wingover Test Fixture"
READY_TEXT = "FIXTURE READY"


class Fixture(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(TITLE)
        self.clicks = 0
        self.label = QLabel(READY_TEXT)
        self.label.setObjectName("statusLabel")
        f = QFont("Segoe UI", 28)
        f.setBold(True)
        self.label.setFont(f)
        self.edit = QLineEdit()
        self.edit.setObjectName("inputField")
        self.edit.setAccessibleName("Input Field")
        self.button = QPushButton("Click Me")
        self.button.setObjectName("clickButton")
        self.button.setAccessibleName("Click Me")
        self.button.clicked.connect(self._clicked)
        self.check = QCheckBox("Enable Option")
        self.check.setObjectName("optionCheck")
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setAccessibleName("Items")
        self.list.addItems(["Alpha", "Beta", "Gamma"])
        lay = QVBoxLayout(self)
        for w in (self.label, self.edit, self.button, self.check, self.list):
            lay.addWidget(w)
        self.setGeometry(120, 120, 640, 460)

    def _clicked(self) -> None:
        self.clicks += 1
        self.label.setText(f"CLICKED {self.clicks}")


def main() -> int:
    app = QApplication(sys.argv)
    w = Fixture()
    w.show()
    w.raise_()
    w.activateWindow()
    w.setWindowState(w.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
    print(f"READY {int(w.winId())}", flush=True)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
