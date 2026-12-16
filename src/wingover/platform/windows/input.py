"""Synthetic mouse and keyboard input with SendInput.

* Mouse uses absolute coordinates over the whole virtual desktop
  (MOUSEEVENTF_VIRTUALDESK), so multi-monitor layouts with negative
  coordinates work.
* Text is typed with KEYEVENTF_UNICODE, independent of the keyboard layout
  (accents, ç, emoji). ``\\n`` becomes Enter and ``\\t`` becomes Tab.
* Every injected event carries ``WINGOVER_INPUT_TAG`` in dwExtraInfo.
* Held keys/buttons are tracked so :func:`release_all` can free them during an
  emergency stop.

Note: UIPI silently drops input aimed at windows of a higher integrity level
(elevated apps). Callers should check ``WindowInfo.elevated`` first.
"""

from __future__ import annotations

import contextlib
import ctypes
import threading
import time
from dataclasses import dataclass

from wingover.platform.windows import win32

u32 = win32.user32

# --- key names ----------------------------------------------------------------
MODIFIERS: dict[str, int] = {
    "ctrl": 0x11, "control": 0x11, "ctl": 0x11,
    "shift": 0x10,
    "alt": 0x12, "menu": 0x12,
    "win": 0x5B, "windows": 0x5B, "meta": 0x5B, "super": 0x5B, "cmd": 0x5B, "lwin": 0x5B,
}  # fmt: skip

KEYS: dict[str, int] = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "space": 0x20, "spacebar": 0x20, "espaco": 0x20,
    "backspace": 0x08, "bksp": 0x08, "esc": 0x1B, "escape": 0x1B,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21, "page_up": 0x21,
    "pagedown": 0x22, "pgdn": 0x22, "page_down": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "esquerda": 0x25, "cima": 0x26, "direita": 0x27, "baixo": 0x28,
    "capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91, "pause": 0x13,
    "printscreen": 0x2C, "prtsc": 0x2C, "prtscr": 0x2C,
    "apps": 0x5D, "contextmenu": 0x5D, "rwin": 0x5C,
    "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF,
    "medianext": 0xB0, "mediaprev": 0xB1, "mediastop": 0xB2, "mediaplaypause": 0xB3, "playpause": 0xB3,
    "browserback": 0xA6, "browserforward": 0xA7, "browserrefresh": 0xA8,
    "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE,
    "multiply": 0x6A, "add": 0x6B, "subtract": 0x6D, "decimal": 0x6E, "divide": 0x6F,
}  # fmt: skip
for _i in range(1, 25):
    KEYS[f"f{_i}"] = 0x70 + _i - 1
for _i in range(10):
    KEYS[f"num{_i}"] = 0x60 + _i

# Keys that need KEYEVENTF_EXTENDEDKEY.
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x6F, 0x90, 0x2C}

MOD_FLAGS = {0x11: win32.MOD_CONTROL, 0x10: win32.MOD_SHIFT, 0x12: win32.MOD_ALT, 0x5B: win32.MOD_WIN}


class KeyParseError(ValueError):
    pass


def vk_for(name: str) -> int:
    """Virtual-key code for a key name or a single character (current layout)."""
    n = name.strip().lower()
    if not n:
        raise KeyParseError("empty key name")
    if n in MODIFIERS:
        return MODIFIERS[n]
    if n in KEYS:
        return KEYS[n]
    if len(n) == 1:
        if "a" <= n <= "z" or "0" <= n <= "9":
            return ord(n.upper())
        res = u32.VkKeyScanW(n)
        if res != -1 and (res & 0xFF) != 0xFF:
            return res & 0xFF
    raise KeyParseError(f"unknown key: {name!r}")


@dataclass(frozen=True)
class Chord:
    modifiers: tuple[int, ...]  # virtual keys, press order
    key: int | None  # None for a modifier-only chord ("win")


def parse_chord(text: str) -> Chord:
    """Parse "ctrl+shift+s" / "alt+tab" / "win" into a :class:`Chord`."""
    parts = [p for p in text.strip().lower().replace(" ", "").split("+")]
    if any(p == "" for p in parts):
        raise KeyParseError(f"malformed chord: {text!r} (use 'plus' for the + key)")
    mods: list[int] = []
    keys: list[int] = []
    for p in parts:
        vk = vk_for(p)
        if p in MODIFIERS:
            if vk not in mods:
                mods.append(vk)
        else:
            keys.append(vk)
    if len(keys) > 1:
        raise KeyParseError(f"a chord takes one main key: {text!r}")
    if not keys:
        if len(mods) == 1:  # e.g. "win" alone
            return Chord((), mods[0])
        raise KeyParseError(f"chord has no main key: {text!r}")
    return Chord(tuple(mods), keys[0])


def parse_sequence(text: str) -> list[Chord]:
    """Parse "ctrl+a, ctrl+c" or "ctrl+a ctrl+c" into a list of chords."""
    norm = text.replace(",", " ")
    norm = " ".join(norm.split())
    norm = norm.replace(" +", "+").replace("+ ", "+")
    tokens = [t for t in norm.split(" ") if t]
    if not tokens:
        raise KeyParseError("no keys given")
    return [parse_chord(t) for t in tokens]


# --- low level -----------------------------------------------------------------
_lock = threading.Lock()
_held_keys: set[int] = set()
_held_buttons: set[str] = set()


def _send(inputs: list[win32.INPUT]) -> int:
    arr = (win32.INPUT * len(inputs))(*inputs)
    sent = u32.SendInput(len(inputs), arr, ctypes.sizeof(win32.INPUT))
    if sent != len(inputs):
        raise OSError(
            ctypes.get_last_error(),
            "SendInput was blocked (UIPI: target may be elevated, or the desktop is locked)",
        )
    return sent


def _key_input(vk: int, up: bool) -> win32.INPUT:
    i = win32.INPUT()
    i.type = win32.INPUT_KEYBOARD
    i.ki.wVk = vk
    i.ki.wScan = u32.MapVirtualKeyW(vk, 0) & 0xFF
    flags = win32.KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED:
        flags |= win32.KEYEVENTF_EXTENDEDKEY
    i.ki.dwFlags = flags
    i.ki.dwExtraInfo = win32.WINGOVER_INPUT_TAG
    return i


def _unicode_input(unit: int, up: bool) -> win32.INPUT:
    i = win32.INPUT()
    i.type = win32.INPUT_KEYBOARD
    i.ki.wVk = 0
    i.ki.wScan = unit
    i.ki.dwFlags = win32.KEYEVENTF_UNICODE | (win32.KEYEVENTF_KEYUP if up else 0)
    i.ki.dwExtraInfo = win32.WINGOVER_INPUT_TAG
    return i


def _mouse_input(flags: int, x: int = 0, y: int = 0, data: int = 0) -> win32.INPUT:
    i = win32.INPUT()
    i.type = win32.INPUT_MOUSE
    i.mi.dx, i.mi.dy = x, y
    i.mi.mouseData = data & 0xFFFFFFFF
    i.mi.dwFlags = flags
    i.mi.dwExtraInfo = win32.WINGOVER_INPUT_TAG
    return i


def virtual_screen() -> tuple[int, int, int, int]:
    """(left, top, width, height) of the virtual desktop in physical pixels."""
    gm = u32.GetSystemMetrics
    return (
        gm(win32.SM_XVIRTUALSCREEN),
        gm(win32.SM_YVIRTUALSCREEN),
        gm(win32.SM_CXVIRTUALSCREEN),
        gm(win32.SM_CYVIRTUALSCREEN),
    )


def _normalise(x: int, y: int) -> tuple[int, int]:
    vx, vy, vw, vh = virtual_screen()
    nx = round((x - vx) * 65535 / max(1, vw - 1))
    ny = round((y - vy) * 65535 / max(1, vh - 1))
    return max(0, min(65535, nx)), max(0, min(65535, ny))


_ABS = win32.MOUSEEVENTF_ABSOLUTE | win32.MOUSEEVENTF_VIRTUALDESK | win32.MOUSEEVENTF_MOVE
_BUTTONS = {
    "left": (win32.MOUSEEVENTF_LEFTDOWN, win32.MOUSEEVENTF_LEFTUP),
    "right": (win32.MOUSEEVENTF_RIGHTDOWN, win32.MOUSEEVENTF_RIGHTUP),
    "middle": (win32.MOUSEEVENTF_MIDDLEDOWN, win32.MOUSEEVENTF_MIDDLEUP),
}


# --- mouse ---------------------------------------------------------------------
def cursor_pos() -> tuple[int, int]:
    p = ctypes.wintypes.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def move(x: int, y: int) -> None:
    nx, ny = _normalise(x, y)
    _send([_mouse_input(_ABS, nx, ny)])


def click(x: int, y: int, button: str = "left", count: int = 1) -> None:
    if button not in _BUTTONS:
        raise ValueError(f"unknown mouse button: {button}")
    down, up = _BUTTONS[button]
    nx, ny = _normalise(x, y)
    _send([_mouse_input(_ABS, nx, ny)])
    time.sleep(0.02)
    gap = min(0.08, u32.GetDoubleClickTime() / 4000)
    for n in range(max(1, count)):
        _send([_mouse_input(down | _ABS, nx, ny), _mouse_input(up | _ABS, nx, ny)])
        if n + 1 < count:
            time.sleep(gap)


def drag(x1: int, y1: int, x2: int, y2: int, button: str = "left", steps: int = 20) -> None:
    down, up = _BUTTONS[button]
    nx, ny = _normalise(x1, y1)
    _send([_mouse_input(_ABS, nx, ny)])
    time.sleep(0.03)
    with _lock:
        _held_buttons.add(button)
    try:
        _send([_mouse_input(down | _ABS, nx, ny)])
        time.sleep(0.05)
        for i in range(1, steps + 1):
            x = x1 + (x2 - x1) * i / steps
            y = y1 + (y2 - y1) * i / steps
            mx, my = _normalise(round(x), round(y))
            _send([_mouse_input(_ABS, mx, my)])
            time.sleep(0.012)
        time.sleep(0.05)
    finally:
        ex, ey = _normalise(x2, y2)
        _send([_mouse_input(up | _ABS, ex, ey)])
        with _lock:
            _held_buttons.discard(button)


def scroll(x: int, y: int, dx: int = 0, dy: int = 0) -> None:
    """Scroll at (x, y). ``dy > 0`` scrolls DOWN, ``dx > 0`` scrolls RIGHT (in wheel notches)."""
    move(x, y)
    events = []
    if dy:
        events.append(_mouse_input(win32.MOUSEEVENTF_WHEEL, data=-dy * win32.WHEEL_DELTA))
    if dx:
        events.append(_mouse_input(win32.MOUSEEVENTF_HWHEEL, data=dx * win32.WHEEL_DELTA))
    if events:
        _send(events)


# --- keyboard ------------------------------------------------------------------
def press_chord(chord: Chord, hold_s: float = 0.0) -> None:
    keys = [*chord.modifiers, *([chord.key] if chord.key is not None else [])]
    with _lock:
        _held_keys.update(keys)
    try:
        _send([_key_input(k, False) for k in keys])
        if hold_s:
            time.sleep(hold_s)
    finally:
        _send([_key_input(k, True) for k in reversed(keys)])
        with _lock:
            _held_keys.difference_update(keys)


def press_keys(combo: str) -> None:
    """Press one chord or a sequence: "ctrl+s", "alt+tab", "ctrl+a, ctrl+c", "win"."""
    for i, chord in enumerate(parse_sequence(combo)):
        if i:
            time.sleep(0.04)
        press_chord(chord)


def type_text(text: str, chunk: int = 16, delay_s: float = 0.008) -> None:
    """Type Unicode text. Characters outside the BMP are sent as surrogate pairs."""
    batch: list[win32.INPUT] = []

    def flush() -> None:
        if batch:
            _send(batch)
            batch.clear()
            time.sleep(delay_s)

    count = 0
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for ch in text:
        if ch == "\n" or ch == "\t":
            flush()
            vk = 0x0D if ch == "\n" else 0x09
            _send([_key_input(vk, False), _key_input(vk, True)])
            time.sleep(delay_s)
            continue
        data = ch.encode("utf-16-le")
        for j in range(0, len(data), 2):
            unit = int.from_bytes(data[j : j + 2], "little")
            batch.append(_unicode_input(unit, False))
            batch.append(_unicode_input(unit, True))
        count += 1
        if count % chunk == 0:
            flush()
    flush()


def release_all() -> None:
    """Release every key/button Wingover may be holding (safe to call from any thread)."""
    with _lock:
        keys = list(_held_keys)
        buttons = list(_held_buttons)
        _held_keys.clear()
        _held_buttons.clear()
    events = [_key_input(k, True) for k in keys]
    events += [_mouse_input(_BUTTONS[b][1]) for b in buttons]
    # Also release modifiers that are physically reported down: a stuck Ctrl/Alt/Shift/Win
    # is the worst outcome. (Releasing keys that are up could open an app's menu bar.)
    events += [
        _key_input(k, True)
        for k in (0x11, 0x10, 0x12, 0x5B)
        if k not in keys and u32.GetAsyncKeyState(k) & 0x8000
    ]
    if not events:
        return
    with contextlib.suppress(OSError):
        _send(events)
