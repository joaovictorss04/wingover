"""ctypes declarations for the Win32 APIs used by the Windows backend.

All handle-returning functions get explicit ``restype`` so 64-bit handles are
never truncated. DLLs are loaded with ``use_last_error=True``; read errors
with ``ctypes.get_last_error()``.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
try:
    shcore = ctypes.WinDLL("shcore")
except OSError:  # pragma: no cover - very old Windows
    shcore = None

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t

# Marker placed in dwExtraInfo of every input Wingover injects, so hooks can
# tell our own input apart from the user's ("WING").
WINGOVER_INPUT_TAG = 0x57494E47

# --- constants ---------------------------------------------------------------
INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000
MOUSEEVENTF_VIRTUALDESK, MOUSEEVENTF_ABSOLUTE = 0x4000, 0x8000
WHEEL_DELTA = 120
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x4, 0x8

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79

SW_HIDE, SW_SHOWNORMAL, SW_MAXIMIZE, SW_SHOW, SW_MINIMIZE, SW_RESTORE = 0, 1, 3, 5, 6, 9
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x2, 0x4, 0x10
WM_CLOSE, WM_QUIT, WM_HOTKEY, WM_APP = 0x0010, 0x0012, 0x0312, 0x8000
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_VISIBLE, WS_CHILD = 0x10000000, 0x40000000
WS_EX_TOOLWINDOW, WS_EX_APPWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x00040000, 0x08000000
GW_OWNER = 4
GA_ROOTOWNER = 3

DWMWA_EXTENDED_FRAME_BOUNDS, DWMWA_CLOAKED = 9, 14
MONITOR_DEFAULTTONEAREST = 2
MONITORINFOF_PRIMARY = 1
MDT_EFFECTIVE_DPI = 0

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TokenElevation, TokenIntegrityLevel = 20, 25
ERROR_ACCESS_DENIED = 5
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

PW_RENDERFULLCONTENT = 0x2
SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
BI_RGB = 0

WDA_NONE, WDA_MONITOR, WDA_EXCLUDEFROMCAPTURE = 0x0, 0x1, 0x11

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
PROCESS_PER_MONITOR_DPI_AWARE = 2


# --- structures ----------------------------------------------------------------
class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("mouseData", w.DWORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", w.WORD),
        ("wScan", w.WORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (("uMsg", w.DWORD), ("wParamL", w.WORD), ("wParamH", w.WORD))


class _INPUTUNION(ctypes.Union):
    _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = (("type", w.DWORD), ("u", _INPUTUNION))


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = (
        ("cbSize", w.DWORD),
        ("rcMonitor", w.RECT),
        ("rcWork", w.RECT),
        ("dwFlags", w.DWORD),
        ("szDevice", w.WCHAR * 32),
    )


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = (
        ("biSize", w.DWORD),
        ("biWidth", w.LONG),
        ("biHeight", w.LONG),
        ("biPlanes", w.WORD),
        ("biBitCount", w.WORD),
        ("biCompression", w.DWORD),
        ("biSizeImage", w.DWORD),
        ("biXPelsPerMeter", w.LONG),
        ("biYPelsPerMeter", w.LONG),
        ("biClrUsed", w.DWORD),
        ("biClrImportant", w.DWORD),
    )


class BITMAPINFO(ctypes.Structure):
    _fields_ = (("bmiHeader", BITMAPINFOHEADER), ("bmiColors", w.DWORD * 3))


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = (("Sid", ctypes.c_void_p), ("Attributes", w.DWORD))


class TOKEN_MANDATORY_LABEL(ctypes.Structure):
    _fields_ = (("Label", SID_AND_ATTRIBUTES),)


WNDENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
MONITORENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)


def _proto(dll: ctypes.WinDLL, name: str, restype: object, *argtypes: object) -> None:
    fn = getattr(dll, name)
    fn.restype = restype
    fn.argtypes = argtypes


# user32
_proto(user32, "EnumWindows", w.BOOL, WNDENUMPROC, w.LPARAM)
_proto(user32, "EnumChildWindows", w.BOOL, w.HWND, WNDENUMPROC, w.LPARAM)
_proto(user32, "GetWindowTextLengthW", ctypes.c_int, w.HWND)
_proto(user32, "GetWindowTextW", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
_proto(user32, "GetClassNameW", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
_proto(user32, "IsWindow", w.BOOL, w.HWND)
_proto(user32, "IsWindowVisible", w.BOOL, w.HWND)
_proto(user32, "IsIconic", w.BOOL, w.HWND)
_proto(user32, "IsZoomed", w.BOOL, w.HWND)
_proto(user32, "IsHungAppWindow", w.BOOL, w.HWND)
_proto(user32, "GetWindowRect", w.BOOL, w.HWND, ctypes.POINTER(w.RECT))
_proto(user32, "GetWindowThreadProcessId", w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
_proto(user32, "GetForegroundWindow", w.HWND)
_proto(user32, "SetForegroundWindow", w.BOOL, w.HWND)
_proto(user32, "BringWindowToTop", w.BOOL, w.HWND)
_proto(user32, "SetFocus", w.HWND, w.HWND)
_proto(user32, "SetActiveWindow", w.HWND, w.HWND)
_proto(user32, "ShowWindow", w.BOOL, w.HWND, ctypes.c_int)
_proto(
    user32,
    "SetWindowPos",
    w.BOOL,
    w.HWND,
    w.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    w.UINT,
)
_proto(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_proto(user32, "AttachThreadInput", w.BOOL, w.DWORD, w.DWORD, w.BOOL)
_proto(user32, "AllowSetForegroundWindow", w.BOOL, w.DWORD)
_proto(user32, "GetWindowLongW", w.LONG, w.HWND, ctypes.c_int)
_proto(user32, "GetWindow", w.HWND, w.HWND, w.UINT)
_proto(user32, "GetAncestor", w.HWND, w.HWND, w.UINT)
_proto(user32, "SendInput", w.UINT, w.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_proto(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
_proto(user32, "MapVirtualKeyW", w.UINT, w.UINT, w.UINT)
_proto(user32, "VkKeyScanW", ctypes.c_short, w.WCHAR)
_proto(user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
_proto(user32, "GetCursorPos", w.BOOL, ctypes.POINTER(w.POINT))
_proto(user32, "GetDoubleClickTime", w.UINT)
_proto(user32, "MonitorFromWindow", w.HMONITOR, w.HWND, w.DWORD)
_proto(user32, "GetMonitorInfoW", w.BOOL, w.HMONITOR, ctypes.POINTER(MONITORINFOEXW))
_proto(user32, "EnumDisplayMonitors", w.BOOL, w.HDC, ctypes.POINTER(w.RECT), MONITORENUMPROC, w.LPARAM)
_proto(user32, "RegisterHotKey", w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT)
_proto(user32, "UnregisterHotKey", w.BOOL, w.HWND, ctypes.c_int)
_proto(user32, "GetMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
_proto(user32, "PeekMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)
_proto(user32, "PostThreadMessageW", w.BOOL, w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
_proto(user32, "TranslateMessage", w.BOOL, ctypes.POINTER(w.MSG))
_proto(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(w.MSG))
_proto(user32, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
_proto(user32, "GetDC", w.HDC, w.HWND)
_proto(user32, "GetWindowDC", w.HDC, w.HWND)
_proto(user32, "ReleaseDC", ctypes.c_int, w.HWND, w.HDC)
_proto(user32, "SetWindowDisplayAffinity", w.BOOL, w.HWND, w.DWORD)
_proto(user32, "GetWindowDisplayAffinity", w.BOOL, w.HWND, ctypes.POINTER(w.DWORD))
try:
    _proto(user32, "SetProcessDpiAwarenessContext", w.BOOL, ctypes.c_void_p)
    _proto(user32, "GetDpiForWindow", w.UINT, w.HWND)
except AttributeError:  # pragma: no cover - pre Windows 10 1703
    pass

# kernel32
_proto(kernel32, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
_proto(kernel32, "CloseHandle", w.BOOL, w.HANDLE)
_proto(kernel32, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
_proto(kernel32, "GetCurrentThreadId", w.DWORD)
_proto(kernel32, "GetCurrentProcess", w.HANDLE)
_proto(kernel32, "GetCurrentProcessId", w.DWORD)

# advapi32
_proto(advapi32, "OpenProcessToken", w.BOOL, w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
_proto(
    advapi32,
    "GetTokenInformation",
    w.BOOL,
    w.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    w.DWORD,
    ctypes.POINTER(w.DWORD),
)
_proto(advapi32, "GetSidSubAuthorityCount", ctypes.POINTER(ctypes.c_ubyte), ctypes.c_void_p)
_proto(advapi32, "GetSidSubAuthority", ctypes.POINTER(w.DWORD), ctypes.c_void_p, w.DWORD)

# gdi32
_proto(gdi32, "CreateCompatibleDC", w.HDC, w.HDC)
_proto(gdi32, "CreateCompatibleBitmap", w.HBITMAP, w.HDC, ctypes.c_int, ctypes.c_int)
_proto(gdi32, "SelectObject", w.HGDIOBJ, w.HDC, w.HGDIOBJ)
_proto(gdi32, "DeleteObject", w.BOOL, w.HGDIOBJ)
_proto(gdi32, "DeleteDC", w.BOOL, w.HDC)
_proto(
    gdi32,
    "GetDIBits",
    ctypes.c_int,
    w.HDC,
    w.HBITMAP,
    w.UINT,
    w.UINT,
    ctypes.c_void_p,
    ctypes.POINTER(BITMAPINFO),
    w.UINT,
)

# dwmapi
_proto(dwmapi, "DwmGetWindowAttribute", ctypes.c_long, w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD)

if shcore is not None:
    _proto(
        shcore,
        "GetDpiForMonitor",
        ctypes.c_long,
        w.HMONITOR,
        ctypes.c_int,
        ctypes.POINTER(w.UINT),
        ctypes.POINTER(w.UINT),
    )
    _proto(shcore, "SetProcessDpiAwareness", ctypes.c_long, ctypes.c_int)


def hwnd_int(h: object) -> int:
    """Normalise an HWND (``None``/int/c_void_p) to a Python int (0 = null)."""
    if h is None:
        return 0
    if isinstance(h, int):
        return h
    return int(getattr(h, "value", 0) or 0)
