"""Top-level window enumeration, focus and window management."""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes as w

from wingover.platform.base import MonitorInfo, Rect, WindowInfo
from wingover.platform.windows import win32
from wingover.platform.windows.dpi import monitor_scale

u32 = win32.user32
k32 = win32.kernel32

FRAME_HOST_CLASS = "ApplicationFrameWindow"
CORE_WINDOW_CLASS = "Windows.UI.Core.CoreWindow"
FRAME_HOST_IMAGE = "applicationframehost.exe"
# Shell surfaces that are "windows" but never useful targets.
_IGNORED_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
}


# --- small helpers -------------------------------------------------------------
def window_text(hwnd: int) -> str:
    n = u32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_pid(hwnd: int) -> tuple[int, int]:
    """Return (pid, thread id) of the thread that created ``hwnd``."""
    pid = w.DWORD()
    tid = u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value, tid


def process_image(pid: int) -> str:
    """Full image path of a process ('' if it cannot be queried)."""
    h = k32.OpenProcess(win32.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        size = w.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        k32.CloseHandle(h)


def process_name(pid: int) -> str:
    return os.path.basename(process_image(pid)).lower()


def _token_integrity(token: int) -> int | None:
    needed = w.DWORD()
    win32.advapi32.GetTokenInformation(token, win32.TokenIntegrityLevel, None, 0, ctypes.byref(needed))
    if not needed.value:
        return None
    buf = ctypes.create_string_buffer(needed.value)
    if not win32.advapi32.GetTokenInformation(
        token, win32.TokenIntegrityLevel, buf, needed.value, ctypes.byref(needed)
    ):
        return None
    label = ctypes.cast(buf, ctypes.POINTER(win32.TOKEN_MANDATORY_LABEL)).contents
    sid = label.Label.Sid
    count = win32.advapi32.GetSidSubAuthorityCount(sid).contents.value
    return int(win32.advapi32.GetSidSubAuthority(sid, count - 1).contents.value)


def process_integrity(pid: int | None) -> int | None:
    """Mandatory integrity RID (0x2000 medium, 0x3000 high, 0x4000 system).

    ``None`` means it could not be read — for another process this almost
    always means it runs at a higher integrity level than we do.
    """
    if pid is None:
        h = k32.GetCurrentProcess()
        close = False
    else:
        h = k32.OpenProcess(win32.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        close = True
        if not h:
            return None
    token = w.HANDLE()
    try:
        if not win32.advapi32.OpenProcessToken(h, win32.TOKEN_QUERY, ctypes.byref(token)):
            return None
        try:
            return _token_integrity(token.value)
        finally:
            k32.CloseHandle(token)
    finally:
        if close:
            k32.CloseHandle(h)


_OWN_INTEGRITY: int | None = None


def is_elevated_target(pid: int) -> bool:
    """True if UIPI will block our input to ``pid`` (higher integrity or unreadable)."""
    global _OWN_INTEGRITY
    if _OWN_INTEGRITY is None:
        _OWN_INTEGRITY = process_integrity(None) or 0x2000
    if pid == os.getpid():
        return False
    level = process_integrity(pid)
    if level is None:
        return _OWN_INTEGRITY < 0x3000  # access denied: assume higher than a medium process
    return level > _OWN_INTEGRITY


def frame_rect(hwnd: int) -> Rect:
    """Visible window bounds (DWM extended frame, without invisible resize borders)."""
    r = w.RECT()
    hr = win32.dwmapi.DwmGetWindowAttribute(
        hwnd, win32.DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r), ctypes.sizeof(r)
    )
    if hr != 0:
        u32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def is_cloaked(hwnd: int) -> bool:
    """Cloaked windows are on another virtual desktop or are suspended UWP frames."""
    v = w.DWORD()
    hr = win32.dwmapi.DwmGetWindowAttribute(hwnd, win32.DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    return hr == 0 and v.value != 0


def _store_app_pid(frame_hwnd: int) -> int | None:
    """Real app pid of a Store-app frame (read from its CoreWindow child).

    Adapted from Freefall (MIT), clients/windows/src/winlist.rs: every Store
    app is framed by ApplicationFrameHost.exe; the app's own process owns the
    CoreWindow child, so attributing the frame to the host would make e.g.
    Calculator and Settings indistinguishable.
    """
    found: list[int] = []

    @win32.WNDENUMPROC
    def _child(h: int, _lp: int) -> bool:
        if class_name(h) == CORE_WINDOW_CLASS:
            pid, _ = window_pid(h)
            found.append(pid)
            return False
        return True

    u32.EnumChildWindows(frame_hwnd, _child, 0)
    return found[0] if found else None


# --- monitors ------------------------------------------------------------------
def monitors() -> list[MonitorInfo]:
    """Monitors in EnumDisplayMonitors order (the same order mss uses), 1-based."""
    out: list[MonitorInfo] = []

    @win32.MONITORENUMPROC
    def _cb(hmon: int, _hdc: int, _rect: object, _lp: int) -> bool:
        mi = win32.MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(mi)
        if u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            out.append(
                MonitorInfo(
                    index=len(out) + 1,
                    rect=(r.left, r.top, r.right, r.bottom),
                    primary=bool(mi.dwFlags & win32.MONITORINFOF_PRIMARY),
                    scale=monitor_scale(hmon),
                )
            )
        return True

    u32.EnumDisplayMonitors(None, None, _cb, 0)
    return out


def monitor_index_for_rect(rect: Rect, mons: list[MonitorInfo] | None = None) -> int:
    """1-based index of the monitor containing the rect's centre (0 if none)."""
    mons = mons if mons is not None else monitors()
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    for m in mons:
        if m.rect[0] <= cx < m.rect[2] and m.rect[1] <= cy < m.rect[3]:
            return m.index
    return 0


# --- windows -------------------------------------------------------------------
def _is_app_window(hwnd: int) -> bool:
    if not u32.IsWindowVisible(hwnd):
        return False
    if is_cloaked(hwnd):
        return False
    ex = u32.GetWindowLongW(hwnd, win32.GWL_EXSTYLE)
    if ex & win32.WS_EX_TOOLWINDOW and not ex & win32.WS_EX_APPWINDOW:
        return False
    if win32.hwnd_int(u32.GetWindow(hwnd, win32.GW_OWNER)) and not ex & win32.WS_EX_APPWINDOW:
        return False
    return class_name(hwnd) not in _IGNORED_CLASSES


def describe(hwnd: int, mons: list[MonitorInfo] | None = None) -> WindowInfo:
    pid, _ = window_pid(hwnd)
    name = process_name(pid)
    if name == FRAME_HOST_IMAGE and class_name(hwnd) == FRAME_HOST_CLASS:
        real = _store_app_pid(hwnd)
        if real:
            pid, name = real, process_name(real) or name
    rect = frame_rect(hwnd)
    return WindowInfo(
        hwnd=hwnd,
        title=window_text(hwnd),
        process_name=name,
        pid=pid,
        rect=rect,
        visible=bool(u32.IsWindowVisible(hwnd)),
        minimized=bool(u32.IsIconic(hwnd)),
        maximized=bool(u32.IsZoomed(hwnd)),
        elevated=is_elevated_target(pid) if pid else False,
        monitor=monitor_index_for_rect(rect, mons),
    )


def list_windows(include_untitled: bool = False) -> list[WindowInfo]:
    """Visible, uncloaked top-level app windows in Z-order (topmost first)."""
    handles: list[int] = []

    @win32.WNDENUMPROC
    def _cb(hwnd: int, _lp: int) -> bool:
        h = win32.hwnd_int(hwnd)
        if _is_app_window(h):
            handles.append(h)
        return True

    u32.EnumWindows(_cb, 0)
    mons = monitors()
    out = []
    for h in handles:
        info = describe(h, mons)
        if info.title or include_untitled:
            out.append(info)
    return out


def foreground_window() -> WindowInfo | None:
    h = win32.hwnd_int(u32.GetForegroundWindow())
    if not h:
        return None
    root = win32.hwnd_int(u32.GetAncestor(h, win32.GA_ROOTOWNER)) or h
    return describe(root)


def _foreground_is(hwnd: int) -> bool:
    fg = win32.hwnd_int(u32.GetForegroundWindow())
    if fg == hwnd:
        return True
    return win32.hwnd_int(u32.GetAncestor(fg, win32.GA_ROOTOWNER)) == hwnd if fg else False


def _tap_unassigned_key() -> None:
    """Inject a key press with an unassigned virtual key (0xE8).

    Windows lets the process that generated the last input event change the
    foreground window. An unassigned key gives us that right without side
    effects (an ALT tap would open the menu bar of the current app).
    """
    arr = (win32.INPUT * 2)()
    for i, flags in enumerate((0, win32.KEYEVENTF_KEYUP)):
        arr[i].type = win32.INPUT_KEYBOARD
        arr[i].ki.wVk = 0xE8
        arr[i].ki.dwFlags = flags
        arr[i].ki.dwExtraInfo = win32.WINGOVER_INPUT_TAG
    u32.SendInput(2, arr, ctypes.sizeof(win32.INPUT))


def focus_window(hwnd: int, timeout_s: float = 1.0) -> bool:
    """Bring ``hwnd`` to the foreground despite the foreground lock; verifies the result."""
    if not u32.IsWindow(hwnd):
        return False
    if u32.IsIconic(hwnd):
        u32.ShowWindow(hwnd, win32.SW_RESTORE)
    if _foreground_is(hwnd):
        return True

    def _wait() -> bool:
        end = time.monotonic() + timeout_s / 3
        while time.monotonic() < end:
            if _foreground_is(hwnd):
                return True
            time.sleep(0.02)
        return _foreground_is(hwnd)

    u32.SetForegroundWindow(hwnd)
    if _wait():
        return True
    _tap_unassigned_key()
    u32.SetForegroundWindow(hwnd)
    if _wait():
        return True
    # Last resort: attach our input queue to the foreground thread's.
    fg = win32.hwnd_int(u32.GetForegroundWindow())
    our_tid = k32.GetCurrentThreadId()
    fg_tid = window_pid(fg)[1] if fg else 0
    attached = bool(fg_tid and fg_tid != our_tid and u32.AttachThreadInput(our_tid, fg_tid, True))
    try:
        u32.BringWindowToTop(hwnd)
        u32.ShowWindow(hwnd, win32.SW_SHOW)
        u32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            u32.AttachThreadInput(our_tid, fg_tid, False)
    return _wait()


def window_action(hwnd: int, action: str, rect: Rect | None = None) -> bool:
    """minimize | maximize | restore | close (WM_CLOSE, app may prompt) | move | resize."""
    if not u32.IsWindow(hwnd):
        return False
    if action == "minimize":
        u32.ShowWindow(hwnd, win32.SW_MINIMIZE)
        return bool(u32.IsIconic(hwnd))
    if action == "maximize":
        u32.ShowWindow(hwnd, win32.SW_MAXIMIZE)
        return bool(u32.IsZoomed(hwnd))
    if action == "restore":
        u32.ShowWindow(hwnd, win32.SW_RESTORE)
        return not u32.IsIconic(hwnd)
    if action == "close":
        return bool(u32.PostMessageW(hwnd, win32.WM_CLOSE, 0, 0))
    if action in {"move", "resize"}:
        if rect is None:
            raise ValueError(f"{action} needs a rect (left, top, right, bottom)")
        if u32.IsZoomed(hwnd) or u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, win32.SW_RESTORE)
        left, top, right, bottom = rect
        flags = win32.SWP_NOZORDER | win32.SWP_NOACTIVATE
        if action == "move":
            flags |= win32.SWP_NOSIZE
        return bool(u32.SetWindowPos(hwnd, None, left, top, right - left, bottom - top, flags))
    raise ValueError(f"unknown window action: {action}")
