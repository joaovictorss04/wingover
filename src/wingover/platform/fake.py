"""In-memory ``DesktopBackend`` for unit tests of the agent, tools and policy.

It behaves like a tiny desktop: windows with UIA-like elements, a focused
element that receives typed text, buttons whose ``invoke`` can run a hook,
apps that open windows when launched. Every call is recorded in
``FakeDesktop.actions`` as ``(method, kwargs)``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, ImageDraw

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


@dataclass
class FakeWindow:
    info: WindowInfo
    elements: list[UIElement] = field(default_factory=list)
    ocr_lines: list[OcrLine] = field(default_factory=list)


class FakeDesktop:
    def __init__(
        self,
        windows: list[FakeWindow] | None = None,
        screen: tuple[int, int] = (1920, 1080),
        apps: dict[str, FakeWindow] | None = None,
    ) -> None:
        self.screen = screen
        self.windows: list[FakeWindow] = list(windows or [])
        self.apps: dict[str, FakeWindow] = dict(apps or {})  # launch target (lower) -> window to open
        self.foreground: int | None = self.windows[0].info.hwnd if self.windows else None
        self.focused_id: int | None = None
        self.actions: list[tuple[str, dict[str, Any]]] = []
        self.on_invoke: dict[tuple[int, int], Callable[[FakeDesktop], None]] = {}  # (hwnd, elem id)
        self.typed: list[str] = []
        self.keys: list[str] = []
        self.launched: list[str] = []
        self.cursor = (0, 0)
        self.fail_focus: set[int] = set()

    # -- helpers ------------------------------------------------------------------------------
    @staticmethod
    def make_window(
        hwnd: int,
        title: str,
        process: str,
        elements: list[UIElement] | None = None,
        rect: Rect = (100, 100, 900, 700),
        **kw: Any,
    ) -> FakeWindow:
        return FakeWindow(WindowInfo(hwnd=hwnd, title=title, process_name=process, pid=hwnd, rect=rect, **kw),
                          list(elements or []))  # fmt: skip

    def _rec(self, name: str, **kw: Any) -> None:
        self.actions.append((name, kw))

    def _win(self, hwnd: int | None) -> FakeWindow | None:
        for w in self.windows:
            if w.info.hwnd == hwnd:
                return w
        return None

    def _fg(self) -> FakeWindow | None:
        return self._win(self.foreground)

    def _elem(self, element_id: int) -> UIElement:
        w = self._fg()
        if w:
            for e in w.elements:
                if e.id == element_id:
                    return e
        raise KeyError(f"unknown element id {element_id}")

    def element_at(self, x: int, y: int) -> UIElement | None:
        w = self._fg()
        if not w:
            return None
        hits = [e for e in w.elements if e.rect[0] <= x < e.rect[2] and e.rect[1] <= y < e.rect[3]]
        return max(hits, key=lambda e: e.depth) if hits else None

    # -- windows ---------------------------------------------------------------------------------
    def list_windows(self) -> list[WindowInfo]:
        return [copy.copy(w.info) for w in self.windows]

    def foreground_window(self) -> WindowInfo | None:
        w = self._fg()
        return copy.copy(w.info) if w else None

    def focus_window(self, hwnd: int) -> bool:
        self._rec("focus_window", hwnd=hwnd)
        if hwnd in self.fail_focus or self._win(hwnd) is None:
            return False
        self.foreground = hwnd
        w = self._win(hwnd)
        assert w is not None
        w.info.minimized = False
        self.windows.remove(w)
        self.windows.insert(0, w)
        self.focused_id = None
        return True

    def window_action(self, hwnd: int, action: WindowAction, rect: Rect | None = None) -> bool:
        self._rec("window_action", hwnd=hwnd, action=action, rect=rect)
        w = self._win(hwnd)
        if w is None:
            return False
        if action == "close":
            self.windows.remove(w)
            if self.foreground == hwnd:
                self.foreground = self.windows[0].info.hwnd if self.windows else None
        elif action == "minimize":
            w.info.minimized = True
        elif action == "maximize":
            w.info.maximized = True
        elif action == "restore":
            w.info.minimized = w.info.maximized = False
        elif action in {"move", "resize"} and rect is not None:
            w.info.rect = rect
        return True

    def monitors(self) -> list[MonitorInfo]:
        return [MonitorInfo(index=1, rect=(0, 0, *self.screen), primary=True)]

    # -- apps ---------------------------------------------------------------------------------------
    def launch(self, target: str) -> str:
        self._rec("launch", target=target)
        self.launched.append(target)
        w = self.apps.get(target.strip().lower())
        if w is None:
            raise LookupError(f"could not find an app named {target!r}")
        self.windows.insert(0, copy.deepcopy(w))
        self.foreground = w.info.hwnd
        return f"fake: {target}"

    # -- accessibility --------------------------------------------------------------------------------
    def snapshot(self, hwnd: int | None = None, max_elements: int = 200) -> list[UIElement]:
        self._rec("snapshot", hwnd=hwnd)
        w = self._win(hwnd if hwnd is not None else self.foreground)
        if w is None:
            return []
        out = []
        for e in w.elements[:max_elements]:
            c = copy.copy(e)
            c.focused = e.id == self.focused_id and w.info.hwnd == self.foreground
            out.append(c)
        return out

    def focused_element(self) -> UIElement | None:
        if self.focused_id is None:
            return None
        try:
            e = copy.copy(self._elem(self.focused_id))
        except KeyError:
            return None
        e.focused = True
        return e

    def element_action(self, element_id: int, action: ElementAction) -> bool:
        self._rec("element_action", element_id=element_id, action=action)
        e = self._elem(element_id)
        if action == "focus":
            self.focused_id = element_id
            return True
        if action == "invoke":
            hook = self.on_invoke.get((self.foreground or 0, element_id))
            if hook:
                hook(self)
            return "Invoke" in e.patterns or bool(hook)
        if action == "toggle":
            if "Toggle" not in e.patterns:
                return False
            e.value = "off" if e.value == "on" else "on"
            return True
        return True

    def set_value(self, element_id: int, value: str) -> bool:
        self._rec("set_value", element_id=element_id, value=value)
        e = self._elem(element_id)
        if e.is_password:
            raise PermissionError("refusing to write into a password field")
        e.value = value
        return True

    def element_value(self, element_id: int) -> str | None:
        e = self._elem(element_id)
        return None if e.is_password else e.value

    # -- input ------------------------------------------------------------------------------------------
    def click(self, x: int, y: int, button: MouseButton = "left", count: int = 1) -> None:
        self._rec("click", x=x, y=y, button=button, count=count)
        self.cursor = (x, y)
        e = self.element_at(x, y)
        if e is not None:
            self.focused_id = e.id
            hook = self.on_invoke.get((self.foreground or 0, e.id))
            if hook and button == "left":
                hook(self)

    def move(self, x: int, y: int) -> None:
        self._rec("move", x=x, y=y)
        self.cursor = (x, y)

    def drag(self, x1: int, y1: int, x2: int, y2: int, button: MouseButton = "left") -> None:
        self._rec("drag", x1=x1, y1=y1, x2=x2, y2=y2, button=button)
        self.cursor = (x2, y2)

    def scroll(self, x: int, y: int, dx: int = 0, dy: int = 0) -> None:
        self._rec("scroll", x=x, y=y, dx=dx, dy=dy)

    def type_text(self, text: str) -> None:
        self._rec("type_text", text=text)
        self.typed.append(text)
        if self.focused_id is not None:
            try:
                e = self._elem(self.focused_id)
            except KeyError:
                return
            if "Value" in e.patterns and not e.is_password:
                e.value += text

    def press_keys(self, combo: str) -> None:
        self._rec("press_keys", combo=combo)
        self.keys.append(combo)

    def release_all(self) -> None:
        self._rec("release_all")

    # -- vision -------------------------------------------------------------------------------------------
    def _render(self, size: tuple[int, int], label: str) -> Image.Image:
        img = Image.new("RGB", size, (245, 245, 245))
        ImageDraw.Draw(img).text((10, 10), label, fill=(0, 0, 0))
        return img

    def capture_monitor(self, index: int = 1) -> Capture:
        self._rec("capture_monitor", index=index)
        return Capture(self._render(self.screen, "fake screen"), (0, 0), f"monitor {index}")

    def capture_window(self, hwnd: int) -> Capture:
        self._rec("capture_window", hwnd=hwnd)
        w = self._win(hwnd)
        if w is None:
            raise ValueError(f"window {hwnd} does not exist")
        left, top, right, bottom = w.info.rect
        return Capture(
            self._render((right - left, bottom - top), w.info.title), (left, top), f"window {hwnd}"
        )

    def capture_region(self, rect: Rect) -> Capture:
        self._rec("capture_region", rect=rect)
        return Capture(
            self._render((rect[2] - rect[0], rect[3] - rect[1]), "region"), (rect[0], rect[1]), "region"
        )

    def ocr(self, capture: Capture, language: str = "pt-BR") -> list[OcrLine]:
        w = self._fg()
        return list(w.ocr_lines) if w else []
