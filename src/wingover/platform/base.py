"""OS-neutral contract for desktop control.

``wingover.platform.windows.backend.WindowsDesktop`` implements it with
native Windows APIs (UI Automation, SendInput, DXGI/GDI capture, WinRT OCR).
Tests use ``wingover.platform.fake.FakeDesktop``. A future macOS/Linux port
only needs another implementation of this protocol.

Coordinates are always *physical screen pixels* in the virtual-desktop space
(the process is Per-Monitor-DPI-aware v2).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from PIL import Image

Rect = tuple[int, int, int, int]  # left, top, right, bottom


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    process_name: str
    pid: int
    rect: Rect
    visible: bool = True
    minimized: bool = False
    maximized: bool = False
    elevated: bool = False  # target runs at higher integrity (UIPI blocks input)
    monitor: int = 0

    @property
    def short(self) -> str:
        return f"{self.title or '(untitled)'} — {self.process_name}"


@dataclass
class UIElement:
    id: int  # stable only within one snapshot
    name: str
    control_type: str  # "Button", "Edit", "MenuItem", ...
    rect: Rect
    automation_id: str = ""
    class_name: str = ""
    enabled: bool = True
    focused: bool = False
    offscreen: bool = False
    is_password: bool = False
    value: str = ""
    patterns: list[str] = field(default_factory=list)  # "Invoke", "Value", "Toggle", ...
    depth: int = 0
    parent_id: int | None = None

    @property
    def center(self) -> tuple[int, int]:
        left, top, right, bottom = self.rect
        return (left + right) // 2, (top + bottom) // 2


@dataclass
class MonitorInfo:
    index: int  # 1-based like mss; 0 = whole virtual desktop
    rect: Rect
    primary: bool = False
    scale: float = 1.0


@dataclass
class Capture:
    image: Image.Image  # RGB, physical pixels
    origin: tuple[int, int]  # screen coords of image (0,0)
    source: str  # "monitor 1", "window 0x1234", "region"
    duration_ms: float = 0.0


@dataclass
class OcrLine:
    text: str
    rect: Rect  # screen coordinates
    confidence: float | None = None


MouseButton = Literal["left", "right", "middle"]
ElementAction = Literal["invoke", "toggle", "expand", "collapse", "select", "focus", "scroll_into_view"]
WindowAction = Literal["minimize", "maximize", "restore", "close", "move", "resize"]


@runtime_checkable
class DesktopBackend(Protocol):
    # --- windows -----------------------------------------------------------
    def list_windows(self) -> list[WindowInfo]: ...
    def foreground_window(self) -> WindowInfo | None: ...
    def focus_window(self, hwnd: int) -> bool: ...
    def window_action(self, hwnd: int, action: WindowAction, rect: Rect | None = None) -> bool: ...
    def monitors(self) -> list[MonitorInfo]: ...

    # --- apps ----------------------------------------------------------------
    def launch(self, target: str) -> str:
        """Open an app by friendly name, path, URI or URL. Returns what was launched."""
        ...

    # --- accessibility -------------------------------------------------------
    def snapshot(self, hwnd: int | None = None, max_elements: int = 200) -> list[UIElement]:
        """UI Automation snapshot of a window (foreground if None); assigns ids."""
        ...

    def focused_element(self) -> UIElement | None: ...
    def element_action(self, element_id: int, action: ElementAction) -> bool: ...
    def set_value(self, element_id: int, value: str) -> bool: ...
    def element_value(self, element_id: int) -> str | None: ...

    # --- input ----------------------------------------------------------------
    def click(self, x: int, y: int, button: MouseButton = "left", count: int = 1) -> None: ...
    def move(self, x: int, y: int) -> None: ...
    def drag(self, x1: int, y1: int, x2: int, y2: int, button: MouseButton = "left") -> None: ...
    def scroll(self, x: int, y: int, dx: int = 0, dy: int = 0) -> None: ...
    def type_text(self, text: str) -> None: ...
    def press_keys(self, combo: str) -> None:
        """Press a chord like "ctrl+s", "alt+tab", "enter", "win+d"."""
        ...

    def release_all(self) -> None:
        """Release any keys/buttons held by Wingover (emergency stop)."""
        ...

    # --- vision ---------------------------------------------------------------
    def capture_monitor(self, index: int = 1) -> Capture: ...
    def capture_window(self, hwnd: int) -> Capture: ...
    def capture_region(self, rect: Rect) -> Capture: ...
    def ocr(self, capture: Capture, language: str = "pt-BR") -> list[OcrLine]: ...
