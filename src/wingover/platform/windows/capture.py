"""Screen and window capture.

* Monitors/regions: ``mss`` (GDI BitBlt; ~10-40 ms for 1080p).
* Windows: ``PrintWindow(PW_RENDERFULLCONTENT)`` renders the window even if it
  is partly covered; falls back to cropping the screen when the window
  renders black (some GPU-composited apps).
* :func:`exclude_from_capture` hides one of OUR windows from every capture
  API (``WDA_EXCLUDEFROMCAPTURE``, Windows 10 2004+). It only works on windows
  owned by the calling process — the overlay calls it on itself.
"""

from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes as w

import mss
from PIL import Image

from wingover.platform.base import Capture, Rect
from wingover.platform.windows import win32
from wingover.platform.windows.windows import frame_rect

u32 = win32.user32
g32 = win32.gdi32
_tls = threading.local()


def _sct() -> mss.base.MSSBase:
    s = getattr(_tls, "sct", None)
    if s is None:
        s = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        _tls.sct = s
    return s


def _to_image(shot: object) -> Image.Image:
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")  # type: ignore[attr-defined]


def capture_monitor(index: int = 1) -> Capture:
    """Capture monitor ``index`` (1-based, mss order); 0 = whole virtual desktop."""
    t0 = time.perf_counter()
    sct = _sct()
    if index < 0 or index >= len(sct.monitors):
        raise ValueError(f"monitor {index} does not exist (have {len(sct.monitors) - 1})")
    mon = sct.monitors[index]
    img = _to_image(sct.grab(mon))
    return Capture(
        image=img,
        origin=(mon["left"], mon["top"]),
        source=f"monitor {index}" if index else "virtual desktop",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )


def capture_region(rect: Rect) -> Capture:
    t0 = time.perf_counter()
    left, top, right, bottom = rect
    if right <= left or bottom <= top:
        raise ValueError(f"empty region: {rect}")
    img = _to_image(_sct().grab({"left": left, "top": top, "width": right - left, "height": bottom - top}))
    return Capture(
        image=img, origin=(left, top), source="region", duration_ms=(time.perf_counter() - t0) * 1000
    )


def _print_window(hwnd: int) -> tuple[Image.Image, tuple[int, int]] | None:
    wr = w.RECT()
    if not u32.GetWindowRect(hwnd, ctypes.byref(wr)):
        return None
    width, height = wr.right - wr.left, wr.bottom - wr.top
    if width <= 0 or height <= 0:
        return None
    hdc_win = u32.GetWindowDC(hwnd)
    hdc_mem = g32.CreateCompatibleDC(hdc_win)
    hbmp = g32.CreateCompatibleBitmap(hdc_win, width, height)
    old = g32.SelectObject(hdc_mem, hbmp)
    try:
        if not u32.PrintWindow(hwnd, hdc_mem, win32.PW_RENDERFULLCONTENT):
            return None
        bmi = win32.BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(win32.BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = win32.BI_RGB
        buf = ctypes.create_string_buffer(width * height * 4)
        if not g32.GetDIBits(hdc_mem, hbmp, 0, height, buf, ctypes.byref(bmi), win32.DIB_RGB_COLORS):
            return None
        img = Image.frombuffer("RGB", (width, height), buf.raw, "raw", "BGRX", 0, 1)
        return img, (wr.left, wr.top)
    finally:
        g32.SelectObject(hdc_mem, old)
        g32.DeleteObject(hbmp)
        g32.DeleteDC(hdc_mem)
        u32.ReleaseDC(hwnd, hdc_win)


def _is_blank(img: Image.Image) -> bool:
    small = img.resize((32, 32)).convert("L")
    lo, hi = small.getextrema()
    return hi < 8 or lo == hi


def capture_window(hwnd: int) -> Capture:
    """Capture a top-level window, cropped to its visible frame."""
    t0 = time.perf_counter()
    if not u32.IsWindow(hwnd):
        raise ValueError(f"window 0x{hwnd:x} does not exist")
    fr = frame_rect(hwnd)
    res = None if u32.IsIconic(hwnd) else _print_window(hwnd)
    if res is not None and not _is_blank(res[0]):
        img, (ox, oy) = res
        crop = (fr[0] - ox, fr[1] - oy, fr[2] - ox, fr[3] - oy)
        crop = (max(0, crop[0]), max(0, crop[1]), min(img.width, crop[2]), min(img.height, crop[3]))
        img = img.crop(crop)
        return Capture(
            image=img,
            origin=(ox + crop[0], oy + crop[1]),
            source=f"window 0x{hwnd:x}",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
    if u32.IsIconic(hwnd):
        raise ValueError("window is minimized; restore it before capturing")
    cap = capture_region(fr)
    cap.source = f"window 0x{hwnd:x} (screen crop)"
    cap.duration_ms = (time.perf_counter() - t0) * 1000
    return cap


def exclude_from_capture(hwnd: int, exclude: bool = True) -> bool:
    """Hide (or un-hide) one of this process's windows from screenshots/recordings.

    Returns True on success. Fails (False) for windows owned by other
    processes, and on Windows versions older than 10 2004.
    """
    mode = win32.WDA_EXCLUDEFROMCAPTURE if exclude else win32.WDA_NONE
    return bool(u32.SetWindowDisplayAffinity(hwnd, mode))


def display_affinity(hwnd: int) -> int | None:
    v = w.DWORD()
    return v.value if u32.GetWindowDisplayAffinity(hwnd, ctypes.byref(v)) else None
