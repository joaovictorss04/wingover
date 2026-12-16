"""Native Windows implementation of the desktop backend.

Import ``WindowsDesktop`` lazily so that importing ``wingover.platform``
on other operating systems (docs builds, CI linters) does not fail.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from wingover.platform.windows.backend import AutomationThread, WindowsDesktop
    from wingover.platform.windows.capture import exclude_from_capture
    from wingover.platform.windows.hotkeys import HotkeyError, HotkeyManager

__all__ = ["AutomationThread", "HotkeyError", "HotkeyManager", "WindowsDesktop", "exclude_from_capture"]


def __getattr__(name: str) -> Any:
    if name in {"WindowsDesktop", "AutomationThread"}:
        from wingover.platform.windows import backend

        return getattr(backend, name)
    if name in {"HotkeyManager", "HotkeyError"}:
        from wingover.platform.windows import hotkeys

        return getattr(hotkeys, name)
    if name == "exclude_from_capture":
        from wingover.platform.windows.capture import exclude_from_capture

        return exclude_from_capture
    raise AttributeError(name)
