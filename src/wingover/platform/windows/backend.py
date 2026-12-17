"""``WindowsDesktop``: the native implementation of ``DesktopBackend``.

Thread model: every UI Automation / capture / OCR / input call is marshalled
onto ONE worker thread (:class:`AutomationThread`, COM MTA). Methods are
therefore safe to call from any thread. If a call exceeds its timeout (e.g.
``Invoke`` on a button that opens a modal dialog blocks inside the target
app), the caller gets ``TimeoutError`` and the worker is replaced so later
calls are not stuck behind it. ``release_all`` bypasses the worker so the
emergency stop always works.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any, TypeVar

from wingover.platform.base import (
    Capture,
    ElementAction,
    MonitorInfo,
    MouseButton,
    OcrLine,
    Rect,
    UIElement,
    WindowAction,
    WindowInfo,
)
from wingover.platform.windows import apps, capture, dpi, input, ocr, windows
from wingover.platform.windows.uia import UiaClient, UiaError

log = logging.getLogger(__name__)
T = TypeVar("T")

DEFAULT_TIMEOUT_S = 10.0
SNAPSHOT_TIMEOUT_S = 15.0


class AutomationThread:
    """Single COM-MTA worker that runs submitted callables in order."""

    def __init__(self, name: str = "wingover-automation") -> None:
        self._name = name
        self._queue: queue.Queue[tuple[Callable[[], Any], Future[Any]] | None] = queue.Queue()
        self._lock = threading.Lock()
        self._generation = 0
        self._worker: threading.Thread | None = None
        self._local = threading.local()
        self._closed = False
        self._spawn()

    def _spawn(self) -> None:
        with self._lock:
            self._generation += 1
            gen = self._generation
            t = threading.Thread(target=self._run, args=(gen,), name=f"{self._name}-{gen}", daemon=True)
            self._worker = t
        t.start()

    def _run(self, gen: int) -> None:
        import comtypes

        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        self._local.is_worker = True
        try:
            while True:
                with self._lock:
                    if gen != self._generation:
                        return  # replaced after a timeout: retire quietly
                item = self._queue.get()
                if item is None:
                    return
                fn, fut = item
                if not fut.set_running_or_notify_cancel():
                    continue
                try:
                    fut.set_result(fn())
                except BaseException as exc:
                    fut.set_exception(exc)
        finally:
            comtypes.CoUninitialize()

    def in_worker(self) -> bool:
        return bool(getattr(self._local, "is_worker", False))

    def call(self, fn: Callable[[], T], timeout: float | None = DEFAULT_TIMEOUT_S) -> T:
        if self.in_worker():
            return fn()
        if self._closed:
            raise RuntimeError("automation thread is shut down")
        fut: Future[T] = Future()
        self._queue.put((fn, fut))
        try:
            return fut.result(timeout=timeout)
        except TimeoutError:
            fut.cancel()
            log.warning("automation call timed out after %.1fs; replacing worker thread", timeout)
            self._spawn()
            raise

    def shutdown(self) -> None:
        self._closed = True
        self._queue.put(None)


class WindowsDesktop:
    """Native Windows ``DesktopBackend`` (UIA + SendInput + GDI/mss capture + WinRT OCR)."""

    def __init__(self) -> None:
        self.dpi_mode = dpi.ensure_dpi_awareness()
        self._thread = AutomationThread()
        self._uia: UiaClient | None = None
        self._last_hwnd: int | None = None

    # -- infrastructure ----------------------------------------------------------------
    def _call(self, fn: Callable[[], T], timeout: float | None = DEFAULT_TIMEOUT_S) -> T:
        return self._thread.call(fn, timeout)

    def _client(self) -> UiaClient:
        # Created lazily on the worker; MTA interface pointers stay valid if the worker is replaced.
        if self._uia is None:
            self._uia = UiaClient()
        return self._uia

    def close(self) -> None:
        self._thread.shutdown()

    @property
    def last_snapshot_ms(self) -> float:
        return self._uia.last_snapshot_ms if self._uia else 0.0

    # -- windows ---------------------------------------------------------------------------
    def list_windows(self) -> list[WindowInfo]:
        return windows.list_windows()

    def foreground_window(self) -> WindowInfo | None:
        return windows.foreground_window()

    def focus_window(self, hwnd: int) -> bool:
        return self._call(lambda: windows.focus_window(hwnd))

    def window_action(self, hwnd: int, action: WindowAction, rect: Rect | None = None) -> bool:
        return self._call(lambda: windows.window_action(hwnd, action, rect))

    def monitors(self) -> list[MonitorInfo]:
        return windows.monitors()

    # -- apps ---------------------------------------------------------------------------------
    def launch(self, target: str) -> str:
        return str(apps.launch(target))

    # -- accessibility ----------------------------------------------------------------------
    def warm_app_index(self) -> None:
        """Index Start-menu shortcuts and Store apps ahead of time (Store lookup takes ~1–2 s cold)."""
        try:
            apps.start_menu_shortcuts()
            apps.store_apps()
        except Exception as exc:
            log.debug("app index warm-up failed: %s", exc)

    def knows_app(self, target: str) -> bool:
        """True when ``target`` is an exact app/folder name (indexes only, never blocks)."""
        return apps.is_known_name(target)

    def prepare_launch(self, target: str) -> None:
        """Resolve ``target`` now so a launch moments later is instant (nothing is started)."""
        with contextlib.suppress(Exception):
            apps.resolve(target)

    def snapshot(self, hwnd: int | None = None, max_elements: int = 200) -> list[UIElement]:
        def run() -> list[UIElement]:
            h = hwnd
            if h is None:
                fg = windows.foreground_window()
                if fg is None:
                    raise UiaError("there is no foreground window")
                h = fg.hwnd
            self._last_hwnd = h
            return self._client().snapshot(h, max_elements)

        return self._call(run, SNAPSHOT_TIMEOUT_S)

    def focused_element(self) -> UIElement | None:
        return self._call(lambda: self._client().focused_element())

    def element_action(self, element_id: int, action: ElementAction) -> bool:
        """UIA pattern first; for invoke/select/focus falls back to a real click at the centre."""

        def run() -> bool:
            client = self._client()
            if client.element_action(element_id, action):
                return True
            if action in {"invoke", "select", "toggle"}:
                rect = client.element_rect(element_id)
                if rect and rect[2] > rect[0] and rect[3] > rect[1]:
                    input.click((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
                    return True
            return False

        return self._call(run)

    def set_value(self, element_id: int, value: str) -> bool:
        """ValuePattern.SetValue; fallback: focus + Ctrl+A + type. Verified by reading back."""

        def run() -> bool:
            client = self._client()
            if client.set_value(element_id, value):
                got = client.element_value(element_id)
                if got is None or got == value:
                    return True
            client.element_action(element_id, "focus")
            time.sleep(0.05)
            input.press_keys("ctrl+a")
            input.type_text(value)
            time.sleep(0.05)
            got = client.element_value(element_id)
            return got is None or got == value

        return self._call(run)

    def element_value(self, element_id: int) -> str | None:
        return self._call(lambda: self._client().element_value(element_id))

    def element_info(self, element_id: int) -> UIElement | None:
        """Element metadata from the latest snapshot (no cross-process call)."""
        return self._uia.info(element_id) if self._uia else None

    # -- input -----------------------------------------------------------------------------------
    def click(self, x: int, y: int, button: MouseButton = "left", count: int = 1) -> None:
        self._call(lambda: input.click(x, y, button, count))

    def move(self, x: int, y: int) -> None:
        self._call(lambda: input.move(x, y))

    def drag(self, x1: int, y1: int, x2: int, y2: int, button: MouseButton = "left") -> None:
        self._call(lambda: input.drag(x1, y1, x2, y2, button))

    def scroll(self, x: int, y: int, dx: int = 0, dy: int = 0) -> None:
        """``dy > 0`` scrolls down, ``dx > 0`` scrolls right (wheel notches)."""
        self._call(lambda: input.scroll(x, y, dx, dy))

    def type_text(self, text: str) -> None:
        timeout = DEFAULT_TIMEOUT_S + len(text) * 0.01
        self._call(lambda: input.type_text(text), timeout)

    def press_keys(self, combo: str) -> None:
        self._call(lambda: input.press_keys(combo))

    def release_all(self) -> None:
        input.release_all()  # deliberately NOT marshalled: must work while the worker is stuck

    # -- vision ------------------------------------------------------------------------------------
    def capture_monitor(self, index: int = 1) -> Capture:
        return self._call(lambda: capture.capture_monitor(index))

    def capture_window(self, hwnd: int) -> Capture:
        return self._call(lambda: capture.capture_window(hwnd))

    def capture_region(self, rect: Rect) -> Capture:
        return self._call(lambda: capture.capture_region(rect))

    def ocr(self, capture_: Capture, language: str = "pt-BR") -> list[OcrLine]:
        return self._call(lambda: ocr.ocr_capture(capture_, language), 30.0)
