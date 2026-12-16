from __future__ import annotations

import pytest

from wingover.platform.base import DesktopBackend, OcrLine, UIElement
from wingover.platform.fake import FakeDesktop


def _desktop() -> FakeDesktop:
    edit = UIElement(id=1, name="Search", control_type="Edit", rect=(110, 110, 400, 140), patterns=["Value"])
    btn = UIElement(id=2, name="Go", control_type="Button", rect=(410, 110, 480, 140), patterns=["Invoke"])
    pw = UIElement(id=3, name="Password", control_type="Edit", rect=(110, 150, 400, 180), is_password=True,
                   patterns=["Value"])  # fmt: skip
    main = FakeDesktop.make_window(10, "App — Main", "app.exe", [edit, btn, pw])
    main.ocr_lines = [OcrLine("Hello", (120, 200, 180, 220))]
    other = FakeDesktop.make_window(20, "Other", "other.exe")
    calc = FakeDesktop.make_window(30, "Calculator", "calculatorapp.exe")
    return FakeDesktop([main, other], apps={"calculator": calc})


def test_satisfies_protocol() -> None:
    assert isinstance(_desktop(), DesktopBackend)


def test_windows_and_focus() -> None:
    d = _desktop()
    assert [w.hwnd for w in d.list_windows()] == [10, 20]
    assert d.foreground_window().hwnd == 10
    assert d.focus_window(20)
    assert d.foreground_window().title == "Other"
    d.fail_focus.add(10)
    assert not d.focus_window(10)
    assert d.window_action(20, "close")
    assert d.foreground_window().hwnd == 10


def test_typing_and_values() -> None:
    d = _desktop()
    d.click(*d.snapshot()[0].center)
    d.type_text("olá")
    assert d.element_value(1) == "olá"
    assert d.set_value(1, "x")
    assert d.element_value(1) == "x"
    assert d.element_value(3) is None
    with pytest.raises(PermissionError):
        d.set_value(3, "secret")


def test_invoke_hook_and_launch() -> None:
    d = _desktop()
    hits: list[int] = []
    d.on_invoke[(10, 2)] = lambda desk: hits.append(1)
    assert d.element_action(2, "invoke")
    d.click(445, 125)
    assert hits == [1, 1]
    assert "fake" in d.launch("Calculator")
    assert d.foreground_window().title == "Calculator"
    with pytest.raises(LookupError):
        d.launch("nope")


def test_capture_ocr_and_recording() -> None:
    d = _desktop()
    cap = d.capture_window(10)
    assert cap.image.size == (800, 600)
    assert d.ocr(cap)[0].text == "Hello"
    d.press_keys("ctrl+s")
    d.release_all()
    names = [a[0] for a in d.actions]
    assert "capture_window" in names and names[-1] == "release_all"
    assert d.keys == ["ctrl+s"]
