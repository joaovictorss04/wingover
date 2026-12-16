"""DPI awareness: make every coordinate a physical pixel.

Per-Monitor-DPI-Aware V2 means GetWindowRect, UI Automation bounding
rectangles, screen capture and SendInput all agree on physical pixels on
every monitor, whatever its scale factor.
"""

from __future__ import annotations

import ctypes
import logging

from wingover.platform.windows import win32

log = logging.getLogger(__name__)
_done = False


def ensure_dpi_awareness() -> str:
    """Enable Per-Monitor-V2 awareness once per process. Returns the mode in effect.

    Calling it after Qt (which already sets Per-Monitor-V2) or another
    library set the awareness is harmless: Windows rejects the second call
    with ERROR_ACCESS_DENIED and the existing mode stays.
    """
    global _done
    if _done:
        return "already-set"
    _done = True
    try:
        if win32.user32.SetProcessDpiAwarenessContext(win32.DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
            return "per-monitor-v2"
        err = ctypes.get_last_error()
        if err == win32.ERROR_ACCESS_DENIED:
            return "already-set"
    except AttributeError:
        pass
    if win32.shcore is not None:
        try:
            hr = win32.shcore.SetProcessDpiAwareness(win32.PROCESS_PER_MONITOR_DPI_AWARE)
            if hr == 0:
                return "per-monitor"
        except OSError:
            pass
    log.warning("could not set DPI awareness; coordinates may be scaled on HiDPI monitors")
    return "unaware"


def window_scale(hwnd: int) -> float:
    """Scale factor of the monitor hosting ``hwnd`` (1.0 = 96 DPI)."""
    try:
        dpi = win32.user32.GetDpiForWindow(hwnd)
        return dpi / 96.0 if dpi else 1.0
    except AttributeError:
        return 1.0


def monitor_scale(hmonitor: int) -> float:
    if win32.shcore is None:
        return 1.0
    x, y = ctypes.c_uint(), ctypes.c_uint()
    hr = win32.shcore.GetDpiForMonitor(hmonitor, win32.MDT_EFFECTIVE_DPI, ctypes.byref(x), ctypes.byref(y))
    return x.value / 96.0 if hr == 0 and x.value else 1.0
