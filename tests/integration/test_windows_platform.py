"""Real-desktop tests of the Windows backend.

They ONLY interact with the fixture window launched by ``fixture_app`` and
verify it is in the foreground before any synthetic input. Opt-in:
``WINGOVER_DESKTOP_TESTS=1``.
"""

from __future__ import annotations

import os
import sys
import time

import pytest
from tests.conftest import FIXTURE_TITLE

pytestmark = [pytest.mark.windows]


def _wait(pred, timeout: float = 3.0, step: float = 0.05):
    end = time.monotonic() + timeout
    val = pred()
    while not val and time.monotonic() < end:
        time.sleep(step)
        val = pred()
    return val


def _ensure_front(desk, app) -> None:
    assert desk.focus_window(app.hwnd), "could not focus the fixture window"
    fg = desk.foreground_window()
    if fg is None or fg.hwnd != app.hwnd or fg.title != FIXTURE_TITLE:
        pytest.fail(f"aborting: foreground is not the fixture window ({fg.short if fg else None})")


def _find(elements, ctype: str, name: str | None = None):
    for e in elements:
        if e.control_type == ctype and (name is None or e.name == name):
            return e
    raise AssertionError(f"{ctype} {name!r} not in snapshot: {[(e.control_type, e.name) for e in elements]}")


def _label_text(desk, hwnd: int) -> str:
    for e in desk.snapshot(hwnd):
        if e.control_type == "Text" and (e.name.startswith("CLICKED") or e.name == "FIXTURE READY"):
            return e.name
    return ""


# --- safe, read-only ---------------------------------------------------------------------
def test_dpi_and_monitors(win_desktop) -> None:
    assert win_desktop.dpi_mode in {"per-monitor-v2", "already-set", "per-monitor"}
    mons = win_desktop.monitors()
    assert mons and any(m.primary for m in mons)


def test_ocr_on_synthetic_image() -> None:
    from PIL import Image, ImageDraw, ImageFont

    from wingover.platform.windows.ocr import available_languages, recognize

    assert "en-US" in available_languages() or "pt-BR" in available_languages()
    img = Image.new("RGB", (700, 120), "white")
    font = ImageFont.truetype(os.path.join(os.environ["WINDIR"], "Fonts", "arial.ttf"), 44)
    ImageDraw.Draw(img).text((10, 30), "Wingover OCR 2026", fill="black", font=font)
    t0 = time.perf_counter()
    lines = recognize(img, "pt-BR")
    ms = (time.perf_counter() - t0) * 1000
    text = " ".join(ln.text for ln in lines)
    print(f"\nOCR synthetic: {text!r} in {ms:.0f} ms")
    assert "Wingover" in text and "2026" in text


# --- desktop-driving (fixture window only) ------------------------------------------------
@pytest.mark.desktop
def test_list_and_focus(win_desktop, fixture_app) -> None:
    wins = win_desktop.list_windows()
    mine = [w for w in wins if w.hwnd == fixture_app.hwnd]
    assert mine and mine[0].process_name.startswith("python") and not mine[0].elevated
    _ensure_front(win_desktop, fixture_app)


@pytest.mark.desktop
def test_snapshot_finds_controls(win_desktop, fixture_app) -> None:
    _ensure_front(win_desktop, fixture_app)
    times = []
    for _ in range(3):
        t0 = time.perf_counter()
        els = win_desktop.snapshot(fixture_app.hwnd)
        times.append((time.perf_counter() - t0) * 1000)
    print(f"\nUIA snapshot: {len(els)} elements, best {min(times):.1f} ms, worst {max(times):.1f} ms")
    _find(els, "Edit")
    _find(els, "Button", "Click Me")
    _find(els, "CheckBox", "Enable Option")
    assert any(e.control_type == "ListItem" and e.name == "Beta" for e in els)
    assert els[0].parent_id is None and all(e.parent_id is not None for e in els[1:])
    assert min(times) < 1500


@pytest.mark.desktop
def test_set_value_round_trip(win_desktop, fixture_app) -> None:
    _ensure_front(win_desktop, fixture_app)
    edit = _find(win_desktop.snapshot(fixture_app.hwnd), "Edit")
    assert win_desktop.set_value(edit.id, "valor via UIA")
    assert win_desktop.element_value(edit.id) == "valor via UIA"


@pytest.mark.desktop
def test_invoke_and_click_button(win_desktop, fixture_app) -> None:
    _ensure_front(win_desktop, fixture_app)
    btn = _find(win_desktop.snapshot(fixture_app.hwnd), "Button", "Click Me")
    before = _label_text(win_desktop, fixture_app.hwnd)
    assert win_desktop.element_action(btn.id, "invoke")
    after_invoke = _wait(lambda: (t := _label_text(win_desktop, fixture_app.hwnd)) != before and t)
    assert after_invoke and after_invoke.startswith("CLICKED")

    _ensure_front(win_desktop, fixture_app)
    btn = _find(win_desktop.snapshot(fixture_app.hwnd), "Button", "Click Me")
    win_desktop.click(*btn.center)
    after_click = _wait(lambda: (t := _label_text(win_desktop, fixture_app.hwnd)) != after_invoke and t)
    assert after_click and after_click.startswith("CLICKED")
    assert int(after_click.split()[1]) == int(after_invoke.split()[1]) + 1


@pytest.mark.desktop
def test_toggle_checkbox(win_desktop, fixture_app) -> None:
    _ensure_front(win_desktop, fixture_app)
    chk = _find(win_desktop.snapshot(fixture_app.hwnd), "CheckBox", "Enable Option")
    assert "Toggle" in chk.patterns
    assert win_desktop.element_action(chk.id, "toggle")


@pytest.mark.desktop
def test_unicode_typing_and_keys(win_desktop, fixture_app) -> None:
    _ensure_front(win_desktop, fixture_app)
    edit = _find(win_desktop.snapshot(fixture_app.hwnd), "Edit")
    win_desktop.click(*edit.center)
    _ensure_front(win_desktop, fixture_app)
    win_desktop.press_keys("ctrl+a")
    win_desktop.press_keys("delete")
    text = "Olá, ação ção ü 123"
    win_desktop.type_text(text)
    assert _wait(lambda: win_desktop.element_value(edit.id) == text), win_desktop.element_value(edit.id)
    _ensure_front(win_desktop, fixture_app)
    win_desktop.press_keys("end")
    win_desktop.press_keys("backspace")
    assert _wait(lambda: win_desktop.element_value(edit.id) == text[:-1])
    focused = win_desktop.focused_element()
    assert focused is not None and focused.control_type == "Edit"


@pytest.mark.desktop
def test_capture_and_ocr_fixture(win_desktop, fixture_app) -> None:
    _ensure_front(win_desktop, fixture_app)
    win = next(w for w in win_desktop.list_windows() if w.hwnd == fixture_app.hwnd)
    cap = win_desktop.capture_window(fixture_app.hwnd)
    left, t, r, b = win.rect
    assert abs(cap.image.width - (r - left)) <= 2 and abs(cap.image.height - (b - t)) <= 2
    print(f"\ncapture_window: {cap.image.size} in {cap.duration_ms:.1f} ms ({cap.source})")
    mon = win_desktop.capture_monitor(1)
    m = win_desktop.monitors()[0].rect
    assert mon.image.size == (m[2] - m[0], m[3] - m[1])
    print(f"capture_monitor: {mon.image.size} in {mon.duration_ms:.1f} ms")
    t0 = time.perf_counter()
    lines = win_desktop.ocr(cap)
    print(f"OCR fixture: {[ln.text for ln in lines]} in {(time.perf_counter() - t0) * 1000:.0f} ms")
    joined = " ".join(ln.text for ln in lines).upper()
    assert "CLICKED" in joined or "FIXTURE" in joined
    # OCR rects are in screen coordinates inside the window
    assert all(left - 2 <= ln.rect[0] <= r and t - 2 <= ln.rect[1] <= b for ln in lines)


@pytest.mark.desktop
def test_exclude_from_capture_own_window(win_desktop) -> None:
    """WDA_EXCLUDEFROMCAPTURE works on windows of THIS process (as the overlay uses it)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QWidget

    from wingover.platform.windows.capture import display_affinity, exclude_from_capture

    app = QApplication.instance() or QApplication(sys.argv[:1])
    w = QWidget()
    w.setWindowTitle("Wingover Capture Exclusion Test")
    pal = w.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor(255, 0, 255))
    w.setAutoFillBackground(True)
    w.setPalette(pal)
    w.setStyleSheet("background-color: #ff00ff;")
    w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    w.setGeometry(200, 200, 300, 200)
    w.show()
    try:
        for _ in range(20):
            app.processEvents()
            time.sleep(0.02)
        hwnd = int(w.winId())
        from wingover.platform.windows.windows import frame_rect

        win_desktop.focus_window(hwnd)  # our own window: bring it above everything

        rect = frame_rect(hwnd)
        inner = (rect[0] + 60, rect[1] + 80, rect[2] - 60, rect[3] - 40)

        def magenta_ratio() -> float:
            import numpy as np

            a = np.asarray(win_desktop.capture_region(inner).image.convert("RGB")).astype(int)
            mask = (a[..., 0] > 230) & (a[..., 1] < 30) & (a[..., 2] > 230)
            return float(mask.mean())

        visible_ratio = magenta_ratio()
        for _ in range(40):  # wait until the window is actually painted on screen
            if visible_ratio > 0.5:
                break
            app.processEvents()
            time.sleep(0.05)
            visible_ratio = magenta_ratio()
        if visible_ratio <= 0.5:
            pytest.skip("test window never became visible on screen (covered?); exclusion not measurable")
        assert exclude_from_capture(hwnd) is True
        assert display_affinity(hwnd) == 0x11
        for _ in range(10):
            app.processEvents()
            time.sleep(0.03)
        hidden_ratio = magenta_ratio()
        print(f"\nmagenta visible={visible_ratio:.2f} excluded={hidden_ratio:.2f}")
        assert hidden_ratio < 0.05
    finally:
        w.close()
        app.processEvents()


@pytest.mark.desktop
def test_hotkey_register_unregister() -> None:
    from wingover.platform.windows.hotkeys import HotkeyError, HotkeyManager

    m = HotkeyManager()
    m.start()
    try:
        hid = m.register("ctrl+alt+shift+f23", lambda: None)
        assert m.registered()[hid] == "ctrl+alt+shift+f23"
        with pytest.raises(HotkeyError):  # same chord twice in the same process is refused
            m.register("ctrl+alt+shift+f23", lambda: None)
        m.unregister(hid)
        assert hid not in m.registered()
        hid2 = m.register("ctrl+alt+shift+f23", lambda: None)  # free again
        m.unregister(hid2)
    finally:
        m.stop()
    assert not m.running


@pytest.mark.desktop
def test_window_actions(win_desktop, fixture_app) -> None:
    assert win_desktop.window_action(fixture_app.hwnd, "move", (150, 150, 790, 610))
    assert win_desktop.window_action(fixture_app.hwnd, "minimize")
    assert win_desktop.window_action(fixture_app.hwnd, "restore")
    _ensure_front(win_desktop, fixture_app)
