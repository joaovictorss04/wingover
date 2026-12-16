from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows virtual-key tables")

if sys.platform == "win32":
    from wingover.platform.windows import win32
    from wingover.platform.windows.apps import ALLOWED_SCHEMES, LaunchError, best_match, normalise, resolve
    from wingover.platform.windows.hotkeys import parse_hotkey
    from wingover.platform.windows.input import KeyParseError, parse_chord, parse_sequence


def test_parse_hotkey_flags() -> None:
    mods, vk = parse_hotkey("ctrl+alt+space")
    assert vk == 0x20
    assert mods == win32.MOD_CONTROL | win32.MOD_ALT | win32.MOD_NOREPEAT
    mods, vk = parse_hotkey("Ctrl + Alt + Backspace")
    assert vk == 0x08 and mods & win32.MOD_CONTROL and mods & win32.MOD_ALT
    assert parse_hotkey("win+shift+f12") == (win32.MOD_WIN | win32.MOD_SHIFT | win32.MOD_NOREPEAT, 0x7B)


@pytest.mark.parametrize("bad", ["ctrl+alt", "ctrl+a+b", "ctrl+nosuchkey", "", "ctrl++"])
def test_parse_hotkey_rejects(bad: str) -> None:
    with pytest.raises(KeyParseError):
        parse_hotkey(bad)


def test_chords_and_sequences() -> None:
    c = parse_chord("ctrl+shift+s")
    assert c.modifiers == (0x11, 0x10) and c.key == ord("S")
    assert parse_chord("win").key == 0x5B
    assert parse_chord("alt+f4").key == 0x73
    assert parse_chord("baixo").key == parse_chord("down").key == 0x28
    seq = parse_sequence("ctrl+a, ctrl+c")
    assert [s.key for s in seq] == [ord("A"), ord("C")]
    assert [s.key for s in parse_sequence("ctrl + a ctrl + c")] == [ord("A"), ord("C")]


def test_app_name_matching() -> None:
    assert normalise("  Configurações ") == "configuracoes"
    names = ["visual studio code", "power bi desktop", "notepad++"]
    assert best_match("power bi", names) == "power bi desktop"
    assert best_match("visual studo code", names) == "visual studio code"
    assert best_match("zzzz", names) is None


def test_launch_resolution_is_safe() -> None:
    assert resolve("https://example.com") == ("https://example.com", "url")
    assert resolve("ms-settings:display")[1] == "url"
    assert resolve("bloco de notas")[1] == "alias"
    assert "ms-msdt" not in ALLOWED_SCHEMES
    with pytest.raises(LaunchError):
        resolve("ms-msdt:/id PCWDiagnostic")
    with pytest.raises(LaunchError):
        resolve("search-ms:query=x")
    exe = sys.executable  # an existing executable path must not be startable by path
    with pytest.raises(LaunchError):
        resolve(exe)
