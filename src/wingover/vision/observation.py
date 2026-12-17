"""Builds what the model "sees": structured UI first, pixels second.

Order of preference (cheapest and most precise first):
1. UI Automation tree of the target window → numbered element list.
2. Screenshot of the window, downscaled, with numbered marks over the elements
   ("set-of-marks") so the model can refer to ``[id]`` instead of guessing pixels.
3. OCR text when the accessibility tree is sparse (games, canvases, remote desktops).

Everything produced here is *observed content* and is wrapped as untrusted by
the agent before it reaches a model.
"""

from __future__ import annotations

import io
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Literal

from PIL import Image, ImageDraw, ImageFont

from wingover.core.config import VisionSettings
from wingover.core.events import CaptureActive, EventBus
from wingover.platform.base import Capture, DesktopBackend, UIElement, WindowInfo
from wingover.providers.base import ImagePart
from wingover.security.redact import redact_text
from wingover.vision.change import thumb

log = logging.getLogger(__name__)

Detail = Literal["auto", "elements", "screenshot", "full"]
UIA_RETRY_S = 30.0  # skip UI Automation on a window that just failed

INTERACTIVE = {
    "Button",
    "Edit",
    "ComboBox",
    "CheckBox",
    "RadioButton",
    "MenuItem",
    "Hyperlink",
    "ListItem",
    "TabItem",
    "TreeItem",
    "Slider",
    "Spinner",
    "SplitButton",
    "MenuBar",
    "Menu",
    "Document",
    "DataItem",
    "ScrollBar",
    "Thumb",
}
CANVAS_PROCESSES = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "mstsc.exe",
    "pbidesktop.exe",
    "figma.exe",
    "code.exe",
    "excel.exe",
}
_MARK_COLORS = ["#ff3b30", "#ff9500", "#34c759", "#007aff", "#af52de", "#ff2d55", "#5ac8fa", "#ffcc00"]


@dataclass
class Observation:
    text: str
    window: WindowInfo | None
    elements: list[UIElement] = field(default_factory=list)
    image: ImagePart | None = None
    ocr_used: bool = False
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass
class _ImageMap:
    origin: tuple[int, int] = (0, 0)
    scale: float = 1.0  # image px per screen px
    size: tuple[int, int] = (0, 0)


class Observer:
    def __init__(
        self,
        desktop: DesktopBackend,
        settings: VisionSettings,
        bus: EventBus | None = None,
        *,
        vision_model: bool = True,
        redact_text_for_model: bool = False,
        language: str = "pt-BR",
    ) -> None:
        self.desktop = desktop
        self.s = settings
        self.bus = bus
        self.vision_model = vision_model
        self.redact = redact_text_for_model and settings.redact_sensitive_text
        self.language = language
        self.own_pid = os.getpid()
        self._lock = threading.RLock()
        self._elements: dict[int, UIElement] = {}
        self._map = _ImageMap()
        self._window: WindowInfo | None = None
        self.observations = 0
        self._uia_failed: dict[int, float] = {}  # hwnd -> monotonic time of the last failure

    # -- state used by tools ----------------------------------------------------
    def element(self, element_id: int) -> UIElement | None:
        with self._lock:
            return self._elements.get(element_id)

    def target_window(self) -> WindowInfo | None:
        return self._window

    def to_screen(self, x: int, y: int) -> tuple[int, int]:
        with self._lock:
            m = self._map
        if m.size == (0, 0):
            return x, y  # no screenshot yet: treat as screen coordinates
        return round(m.origin[0] + x / m.scale), round(m.origin[1] + y / m.scale)

    def to_image(self, x: int, y: int) -> tuple[int, int]:
        m = self._map
        return round((x - m.origin[0]) * m.scale), round((y - m.origin[1]) * m.scale)

    def thumbnail(self, window: WindowInfo) -> bytes:
        cap = self.desktop.capture_region(window.rect)
        return thumb(cap.image)

    # -- main entry ---------------------------------------------------------------
    def pick_window(self, hwnd: int | None = None) -> WindowInfo | None:
        wins = self.desktop.list_windows()
        if hwnd is not None:
            return next((w for w in wins if w.hwnd == hwnd), None)
        fg = self.desktop.foreground_window()
        if fg is not None and fg.pid != self.own_pid and fg.title:
            return fg
        # Our own overlay may be in front: use the top-most other visible window.
        for w in wins:
            if w.pid != self.own_pid and w.visible and not w.minimized and w.title:
                return w
        return fg

    def observe(self, detail: Detail = "auto", hwnd: int | None = None, first: bool = False) -> Observation:
        t0 = time.perf_counter()
        timings: dict[str, float] = {}
        win = self.pick_window(hwnd)
        self._window = win
        elements: list[UIElement] = []
        failed_at = self._uia_failed.get(win.hwnd, 0.0) if win is not None else 0.0
        if win is not None and not win.minimized and time.monotonic() - failed_at > UIA_RETRY_S:
            try:
                elements = self.desktop.snapshot(win.hwnd, max_elements=self.s.max_elements)
                self._uia_failed.pop(win.hwnd, None)
            except Exception as exc:  # unresponsive app, access denied, …
                # Do not retry this window for a while: OCR / the screenshot cover it meanwhile.
                level = logging.DEBUG if win.hwnd in self._uia_failed else logging.WARNING
                log.log(level, "UIA snapshot failed (%s): %s", win.process_name, exc)
                self._uia_failed[win.hwnd] = time.monotonic()
        timings["uia"] = (time.perf_counter() - t0) * 1000
        with self._lock:
            self._elements = {e.id: e for e in elements}

        visible = [e for e in elements if not e.offscreen and _area(e.rect) > 0]
        interactive = [e for e in visible if e.control_type in INTERACTIVE]
        want_image = detail in ("screenshot", "full")
        if detail == "auto" and self.vision_model:
            want_image = (
                first
                or len(interactive) < 8
                or (win is not None and win.process_name.lower() in CANVAS_PROCESSES)
            )
        want_ocr = self.s.ocr_fallback and (
            detail == "full" or (len(interactive) < 5 and (not self.vision_model or detail != "elements"))
        )

        capture: Capture | None = None
        image_part: ImagePart | None = None
        if (want_image or want_ocr) and win is not None and not win.minimized:
            t1 = time.perf_counter()
            if self.bus:
                self.bus.publish(CaptureActive(active=True, target=f"window: {win.process_name}"))
            try:
                capture = self.desktop.capture_window(win.hwnd)
            except Exception as exc:
                log.warning("window capture failed (%s); capturing its region", exc)
                capture = self.desktop.capture_region(win.rect)
            finally:
                if self.bus:
                    self.bus.publish(CaptureActive(active=False))
            timings["capture"] = (time.perf_counter() - t1) * 1000
            if want_image and self.vision_model:
                t2 = time.perf_counter()
                image_part = self._encode(capture, visible if self.s.set_of_marks else [])
                timings["encode"] = (time.perf_counter() - t2) * 1000
            else:
                self._set_map(capture, 1.0)

        ocr_lines: list[str] = []
        if want_ocr and capture is not None:
            t3 = time.perf_counter()
            try:
                for line in self.desktop.ocr(capture, self.language)[:120]:
                    cx, cy = (line.rect[0] + line.rect[2]) // 2, (line.rect[1] + line.rect[3]) // 2
                    ix, iy = self.to_image(cx, cy)
                    ocr_lines.append(f"{line.text} @({ix},{iy})")
            except Exception as exc:
                log.warning("OCR failed: %s", exc)
            timings["ocr"] = (time.perf_counter() - t3) * 1000

        text = self._format(win, visible, image_part, ocr_lines)
        timings["total"] = (time.perf_counter() - t0) * 1000
        self.observations += 1
        return Observation(text, win, elements, image_part, bool(ocr_lines), timings)

    # -- helpers ----------------------------------------------------------------
    def _set_map(self, cap: Capture, scale: float) -> None:
        with self._lock:
            self._map = _ImageMap(
                cap.origin, scale, (int(cap.image.width * scale), int(cap.image.height * scale))
            )

    def _encode(self, cap: Capture, marks: list[UIElement]) -> ImagePart:
        img = cap.image.convert("RGB")
        long_side = max(img.width, img.height)
        scale = min(1.0, self.s.max_image_side / float(long_side)) if long_side else 1.0
        if scale < 1.0:
            img = img.resize(
                (max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.Resampling.LANCZOS
            )
        self._set_map(cap, scale)
        if marks:
            _draw_marks(img, marks, cap.origin, scale)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=self.s.jpeg_quality, optimize=True)
        return ImagePart(buf.getvalue(), "image/jpeg", "auto", img.width, img.height)

    def _clean(self, s: str, limit: int) -> str:
        s = " ".join((s or "").split())
        if self.redact:
            s = redact_text(s)
        return s if len(s) <= limit else s[: limit - 1] + "…"

    def _format(
        self, win: WindowInfo | None, elements: list[UIElement], image: ImagePart | None, ocr: list[str]
    ) -> str:
        lines: list[str] = []
        if win is None:
            lines.append("No window in the foreground (desktop).")
        else:
            w, h = win.rect[2] - win.rect[0], win.rect[3] - win.rect[1]
            state = " (minimized)" if win.minimized else (" (maximized)" if win.maximized else "")
            lines.append(
                f'Window: "{self._clean(win.title, 120)}" ({win.process_name}) '
                f"id #{win.hwnd:#x}, {w}x{h}{state}"
            )
            if win.elevated:
                lines.append("NOTE: this window runs as administrator; Wingover cannot control it.")
        others = [
            f'"{self._clean(o.title, 60)}" ({o.process_name})'
            for o in self.desktop.list_windows()
            if o.pid != self.own_pid and o.visible and o.title and (win is None or o.hwnd != win.hwnd)
        ][:8]
        if others:
            lines.append("Other windows: " + "; ".join(others))
        focused = next((e for e in elements if e.focused), None)
        if focused:
            lines.append(f'Focused: [{focused.id}] {focused.control_type} "{self._clean(focused.name, 60)}"')
        if elements:
            coord = "screenshot px" if image else "screen px"
            lines.append(f'Elements ([id] role "name" = value @center in {coord}):')
            for e in elements:
                cx, cy = e.center
                if image:
                    cx, cy = self.to_image(cx, cy)
                flags = []
                if e.focused:
                    flags.append("focused")
                if not e.enabled:
                    flags.append("disabled")
                if e.is_password:
                    flags.append("password")
                val = "" if e.is_password or not e.value else f' = "{self._clean(e.value, 100)}"'
                fl = f" ({', '.join(flags)})" if flags else ""
                indent = "  " * min(e.depth, 4)
                lines.append(
                    f'{indent}[{e.id}] {e.control_type} "{self._clean(e.name, 80)}"{val} @{cx},{cy}{fl}'
                )
        else:
            lines.append("No accessibility elements available for this window.")
        if image:
            lines.append(
                f"Screenshot attached: {image.width}x{image.height} px. Numbered marks match element ids; "
                "click_point uses these pixel coordinates."
            )
        if ocr:
            lines.append("OCR text (text @center):")
            lines.extend("  " + self._clean(o, 140) for o in ocr)
        return "\n".join(lines)


def _area(r: tuple[int, int, int, int]) -> int:
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


def _draw_marks(img: Image.Image, elements: list[UIElement], origin: tuple[int, int], scale: float) -> None:
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("segoeuib.ttf", max(11, int(13 * max(scale, 0.7))))
    except OSError:
        font = ImageFont.load_default()
    for i, e in enumerate(elements[:90]):
        if e.control_type not in INTERACTIVE:
            continue
        left, t, r, b = e.rect
        box = (
            (left - origin[0]) * scale,
            (t - origin[1]) * scale,
            (r - origin[0]) * scale,
            (b - origin[1]) * scale,
        )
        if box[2] <= 0 or box[3] <= 0 or box[0] >= img.width or box[1] >= img.height:
            continue
        color = _MARK_COLORS[i % len(_MARK_COLORS)]
        draw.rectangle(box, outline=color, width=2)
        label = str(e.id)
        tw = draw.textlength(label, font=font)
        lx, ly = max(0, box[0]), max(0, box[1] - 15)
        draw.rectangle((lx, ly, lx + tw + 6, ly + 15), fill=color)
        draw.text((lx + 3, ly), label, fill="white", font=font)
