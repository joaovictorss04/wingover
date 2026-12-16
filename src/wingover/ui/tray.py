"""System-tray icon and menu."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from wingover.ui import icons, theme
from wingover.ui.i18n import I18n


class TrayIcon(QObject):
    show_hide = Signal()
    pause = Signal()
    resume = Signal()
    stop = Signal()
    settings = Signal()
    quit = Signal()

    def __init__(self, i18n: I18n, palette: theme.Palette, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tr = i18n
        self._palette = palette
        self.state = "idle"
        self.icon = QSystemTrayIcon(self)
        self.menu = QMenu()
        self.a_show = QAction(self.menu)
        self.a_pause = QAction(self.menu)
        self.a_stop = QAction(self.menu)
        self.a_settings = QAction(self.menu)
        self.a_quit = QAction(self.menu)
        self.a_show.triggered.connect(self.show_hide.emit)
        self.a_pause.triggered.connect(self._pause_resume)
        self.a_stop.triggered.connect(self.stop.emit)
        self.a_settings.triggered.connect(self.settings.emit)
        self.a_quit.triggered.connect(self.quit.emit)
        self.menu.addAction(self.a_show)
        self.menu.addSeparator()
        self.menu.addAction(self.a_pause)
        self.menu.addAction(self.a_stop)
        self.menu.addSeparator()
        self.menu.addAction(self.a_settings)
        self.menu.addAction(self.a_quit)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.retranslate()
        self.set_state("idle")

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_hide.emit()

    def _pause_resume(self) -> None:
        (self.resume if self.state == "paused" else self.pause).emit()

    def retranslate(self) -> None:
        t = self._tr
        self.a_show.setText(t("tray.show"))
        self.a_pause.setText(t("tray.resume" if self.state == "paused" else "tray.pause"))
        self.a_stop.setText(t("tray.stop"))
        self.a_settings.setText(t("tray.settings"))
        self.a_quit.setText(t("tray.quit"))

    def set_palette(self, palette: theme.Palette) -> None:
        self._palette = palette
        self.set_state(self.state)

    def set_state(self, state: str) -> None:
        self.state = state
        color = self._palette.state(state) if state != "idle" else self._palette.accent
        self.icon.setIcon(icons.app_icon(color))
        self.icon.setToolTip(f"Wingover — {self._tr(f'state.{state}')}")
        self.a_pause.setText(self._tr("tray.resume" if state == "paused" else "tray.pause"))

    def show(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.icon.show()

    def hide(self) -> None:
        self.icon.hide()
