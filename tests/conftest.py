"""Shared pytest configuration.

Markers (declared in pyproject.toml):
* ``windows`` — needs Windows; skipped elsewhere.
* ``desktop`` — drives real windows/input; skipped unless ``WINGOVER_DESKTOP_TESTS=1``.
* ``audio`` — needs audio devices; skipped unless ``WINGOVER_AUDIO_TESTS=1``.
* ``network`` — needs network; skipped unless ``WINGOVER_NETWORK_TESTS=1``.
* ``local_models`` — needs downloaded models; skipped unless ``WINGOVER_LOCAL_MODEL_TESTS=1``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

FIXTURE_TITLE = "Wingover Test Fixture"
FIXTURE_SCRIPT = Path(__file__).parent / "fixtures" / "fixture_app.py"

_OPT_IN = {
    "desktop": "WINGOVER_DESKTOP_TESTS",
    "audio": "WINGOVER_AUDIO_TESTS",
    "network": "WINGOVER_NETWORK_TESTS",
    "local_models": "WINGOVER_LOCAL_MODEL_TESTS",
}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if "windows" in item.keywords and sys.platform != "win32":
            item.add_marker(pytest.mark.skip(reason="needs Windows"))
        for marker, env in _OPT_IN.items():
            if marker in item.keywords and os.environ.get(env) != "1":
                item.add_marker(pytest.mark.skip(reason=f"opt-in: set {env}=1"))


@dataclass
class FixtureApp:
    proc: subprocess.Popen[str]
    hwnd: int
    pid: int


@pytest.fixture(scope="session")
def win_desktop() -> Iterator[object]:
    if sys.platform != "win32":
        pytest.skip("needs Windows")
    from wingover.platform.windows.backend import WindowsDesktop

    d = WindowsDesktop()
    yield d
    d.release_all()
    d.close()


@pytest.fixture(scope="module")
def fixture_app(win_desktop: object) -> Iterator[FixtureApp]:
    """Launch the test fixture window; closed (terminated) after the module."""
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)  # must be a real on-screen window
    proc = subprocess.Popen(
        [sys.executable, "-I", str(FIXTURE_SCRIPT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=env,
    )
    hwnd = 0
    try:
        # A venv python.exe on Windows is a redirector that starts the real interpreter as a
        # child process, so proc.pid is not the window's pid: read the hwnd the app prints.
        hwnd = 0
        lines: list[str] = []
        reader = threading.Thread(target=lambda: lines.append(proc.stdout.readline()), daemon=True)  # type: ignore[union-attr]
        reader.start()
        reader.join(20)
        if lines and lines[0].startswith("READY "):
            hwnd = int(lines[0].split()[1])
        if not hwnd:
            pytest.fail("fixture window did not appear")
        info = None
        deadline = time.monotonic() + 10
        while info is None and time.monotonic() < deadline:
            info = next((w for w in win_desktop.list_windows() if w.hwnd == hwnd), None)  # type: ignore[attr-defined]
            time.sleep(0.1)
        if info is None or info.title != FIXTURE_TITLE:
            pytest.fail("fixture window is not listed")
        time.sleep(0.5)
        yield FixtureApp(proc, hwnd, info.pid)
    finally:
        # Close the window itself: terminating the venv redirector may leave the real
        # interpreter (and its window) running.
        if hwnd:
            win_desktop.window_action(hwnd, "close")  # type: ignore[attr-defined]
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
