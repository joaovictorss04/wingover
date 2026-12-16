"""System-wide hotkeys with RegisterHotKey on a dedicated message-loop thread.

RegisterHotKey (not a low-level keyboard hook) is used because it needs no
hook DLL, cannot slow down the user's typing, and cannot see keystrokes other
than the registered chords. WM_HOTKEY is posted to the registering thread, so
registration is marshalled onto the loop thread.

Callbacks run on the hotkey thread: keep them short (e.g. cancel a token or
post an event). Note: on layouts with AltGr (pt-BR ABNT2), Ctrl+Alt+<letter>
is also AltGr+<letter> and can steal characters such as "/" or "?" — prefer
chords with Space, Backspace, F-keys or letters without AltGr meaning.
"""

from __future__ import annotations

import ctypes
import logging
import threading
from collections.abc import Callable
from ctypes import wintypes as w
from dataclasses import dataclass

from wingover.platform.windows import win32
from wingover.platform.windows.input import MOD_FLAGS, KeyParseError, parse_chord

log = logging.getLogger(__name__)
u32 = win32.user32
_WM_REGISTER = win32.WM_APP + 1
_WM_UNREGISTER = win32.WM_APP + 2


class HotkeyError(Exception):
    pass


def parse_hotkey(text: str) -> tuple[int, int]:
    """Parse "ctrl+alt+space" into (RegisterHotKey modifier flags incl. MOD_NOREPEAT, vk)."""
    chord = parse_chord(text)
    if chord.key is None or chord.key in MOD_FLAGS:
        raise KeyParseError(f"hotkey needs a non-modifier key: {text!r}")
    mods = win32.MOD_NOREPEAT
    for m in chord.modifiers:
        mods |= MOD_FLAGS[m]
    return mods, chord.key


@dataclass
class _Request:
    kind: str
    hotkey_id: int
    mods: int = 0
    vk: int = 0
    done: threading.Event | None = None
    error: str = ""


class HotkeyManager:
    """Owns a thread that registers hotkeys and dispatches WM_HOTKEY to callbacks."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._callbacks: dict[int, tuple[str, Callable[[], None]]] = {}
        self._requests: dict[int, _Request] = {}
        self._next_id = 1
        self._req_seq = 0

    # -- lifecycle ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._loop, name="wingover-hotkeys", daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise HotkeyError("hotkey thread did not start")

    def stop(self) -> None:
        t = self._thread
        if not t or not t.is_alive():
            return
        u32.PostThreadMessageW(self._tid, win32.WM_QUIT, 0, 0)
        t.join(3)
        self._thread = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def registered(self) -> dict[int, str]:
        with self._lock:
            return {k: v[0] for k, v in self._callbacks.items()}

    # -- API ---------------------------------------------------------------------------
    def register(self, combo: str, callback: Callable[[], None]) -> int:
        """Register a global hotkey. Raises HotkeyError if Windows refuses (e.g. already taken)."""
        mods, vk = parse_hotkey(combo)
        if not self.running:
            self.start()
        with self._lock:
            hid = self._next_id
            self._next_id += 1
        req = _Request("register", hid, mods, vk, threading.Event())
        self._submit(req, _WM_REGISTER)
        if req.error:
            raise HotkeyError(f"could not register {combo!r}: {req.error}")
        with self._lock:
            self._callbacks[hid] = (combo, callback)
        return hid

    def unregister(self, hotkey_id: int) -> None:
        if not self.running:
            return
        req = _Request("unregister", hotkey_id, done=threading.Event())
        self._submit(req, _WM_UNREGISTER)
        with self._lock:
            self._callbacks.pop(hotkey_id, None)

    def _submit(self, req: _Request, msg: int) -> None:
        with self._lock:
            self._req_seq += 1
            seq = self._req_seq
            self._requests[seq] = req
        if not u32.PostThreadMessageW(self._tid, msg, seq, 0):
            raise HotkeyError(f"cannot reach hotkey thread (error {ctypes.get_last_error()})")
        assert req.done is not None
        if not req.done.wait(5):
            raise HotkeyError("hotkey thread did not answer")

    # -- thread ------------------------------------------------------------------------
    def _loop(self) -> None:
        msg = w.MSG()
        # Create this thread's message queue before announcing readiness.
        u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._tid = win32.kernel32.GetCurrentThreadId()
        self._ready.set()
        try:
            while True:
                r = u32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r == 0:  # WM_QUIT
                    break
                if r == -1:  # error: do not spin
                    log.error("GetMessage failed: %s", ctypes.get_last_error())
                    break
                if msg.message == win32.WM_HOTKEY:
                    with self._lock:
                        entry = self._callbacks.get(int(msg.wParam))
                    if entry:
                        try:
                            entry[1]()
                        except Exception:
                            log.exception("hotkey callback failed for %s", entry[0])
                elif msg.message in (_WM_REGISTER, _WM_UNREGISTER):
                    with self._lock:
                        req = self._requests.pop(int(msg.wParam), None)
                    if req is None:
                        continue
                    if req.kind == "register":
                        if not u32.RegisterHotKey(None, req.hotkey_id, req.mods, req.vk):
                            err = ctypes.get_last_error()
                            req.error = (
                                "the chord is already registered by another application"
                                if err == win32.ERROR_HOTKEY_ALREADY_REGISTERED
                                else f"RegisterHotKey failed (error {err})"
                            )
                    else:
                        u32.UnregisterHotKey(None, req.hotkey_id)
                    assert req.done is not None
                    req.done.set()
        finally:
            with self._lock:
                ids = list(self._callbacks)
                self._callbacks.clear()
            for hid in ids:
                u32.UnregisterHotKey(None, hid)
