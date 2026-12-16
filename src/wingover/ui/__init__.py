"""PySide6 desktop UI: floating overlay, tray icon, settings, approvals.

Import :class:`wingover.ui.app.WingoverUi` lazily — importing this package does
not import Qt, so headless code paths stay light.
"""

__all__ = [
    "app",
    "approval",
    "bridge",
    "history",
    "i18n",
    "icons",
    "orb",
    "overlay",
    "settings",
    "theme",
    "tray",
]
