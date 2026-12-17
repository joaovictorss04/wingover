"""Live screen watching: keep an up-to-date observation ready before the user asks.

While Wingover is idle and listening, a background loop fingerprints the
foreground window a few times per second (a 96x60 grayscale thumbnail, a few
milliseconds) and re-reads it — UI Automation text plus, with a vision model, a
screenshot — only when it changed, at most every ``min_refresh_s``. When the user
starts speaking it refreshes at once, so by the time the sentence is transcribed
the agent already has the screen.

Privacy: everything stays in memory in this process. The cached observation is
used only when a turn starts, exactly like an on-demand observation would be.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from wingover.core.cancellation import CancelToken
from wingover.vision.change import thumb_difference
from wingover.vision.observation import Observation, Observer

log = logging.getLogger(__name__)

RunOnAutomation = Callable[[Callable[[], Any]], Awaitable[Any]]


@dataclass
class _Snapshot:
    obs: Observation
    hwnd: int
    fingerprint: bytes
    observer_count: int
    t: float


class LiveScreen:
    """Background, change-gated observation cache (see module docstring)."""

    def __init__(
        self,
        observer: Observer,
        run_on_automation: RunOnAutomation,
        *,
        interval_s: float = 0.5,
        min_refresh_s: float = 2.0,
        change_threshold: float = 0.02,
        busy: Callable[[], bool] | None = None,
    ) -> None:
        self.observer = observer
        self._run = run_on_automation
        self.interval_s = interval_s
        self.min_refresh_s = min_refresh_s
        self.change_threshold = change_threshold
        self.busy = busy or (lambda: False)
        self._snap: _Snapshot | None = None
        self._refresh_task: asyncio.Task[None] | None = None
        self._last_refresh = 0.0
        self.refreshes = 0
        self.hits = 0
        self.misses = 0

    # -- automation-thread helpers ---------------------------------------------------
    def _fingerprint(self) -> tuple[int, bytes]:
        win = self.observer.pick_window()
        if win is None or win.minimized:
            return 0, b""
        return win.hwnd, self.observer.thumbnail(win)

    def _observe(self) -> _Snapshot | None:
        obs = self.observer.observe(detail="auto", first=True)
        if obs.window is None:
            return None
        fp = self.observer.thumbnail(obs.window) if not obs.window.minimized else b""
        return _Snapshot(obs, obs.window.hwnd, fp, self.observer.observations, time.monotonic())

    # -- public API --------------------------------------------------------------------
    async def run(self, cancel: CancelToken) -> None:
        """Watch until ``cancel`` fires. Skips work while ``busy()`` (turn running, paused, muted)."""
        while not cancel.cancelled:
            await asyncio.sleep(self.interval_s)
            if self.busy() or self.refreshing:
                continue
            try:
                hwnd, fp = await self._run(self._fingerprint)
            except Exception as exc:  # window vanished, capture failed, …
                log.debug("live fingerprint failed: %s", exc)
                continue
            snap = self._snap
            changed = (
                snap is None
                or hwnd != snap.hwnd
                or thumb_difference(fp, snap.fingerprint) > self.change_threshold
                or snap.observer_count != self.observer.observations
            )
            if changed and hwnd and time.monotonic() - self._last_refresh >= self.min_refresh_s:
                self.prefetch()

    @property
    def refreshing(self) -> bool:
        return self._refresh_task is not None and not self._refresh_task.done()

    def prefetch(self) -> None:
        """Start a refresh now (e.g. when the user starts speaking). Must run on the event loop."""
        if self.refreshing or self.busy():
            return
        self._refresh_task = asyncio.get_running_loop().create_task(self._refresh())

    async def _refresh(self) -> None:
        self._last_refresh = time.monotonic()
        try:
            snap = await self._run(self._observe)
        except Exception as exc:
            log.debug("live observation failed: %s", exc)
            return
        if snap is not None:
            self._snap = snap
            self.refreshes += 1

    async def take(self, wait_s: float = 1.5) -> Observation | None:
        """The cached observation if it still matches the screen, else ``None``.

        Waits up to ``wait_s`` for a refresh already in flight, then re-checks
        the fingerprint so a stale screen is never handed to the model.
        """
        task = self._refresh_task
        if task is not None and not task.done():
            with contextlib.suppress(asyncio.TimeoutError, Exception):
                await asyncio.wait_for(asyncio.shield(task), timeout=wait_s)
        snap = self._snap
        if snap is None or snap.observer_count != self.observer.observations:
            self.misses += 1
            return None
        try:
            hwnd, fp = await self._run(self._fingerprint)
        except Exception:
            self.misses += 1
            return None
        if hwnd != snap.hwnd or thumb_difference(fp, snap.fingerprint) > self.change_threshold:
            self.misses += 1
            return None
        self.hits += 1
        return snap.obs


__all__ = ["LiveScreen"]
