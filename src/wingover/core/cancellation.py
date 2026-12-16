"""Cooperative cancellation that works across threads and asyncio.

A :class:`CancelToken` is checked by long-running code (agent loop, tool
handlers, audio playback, network streams). Tokens form a tree: cancelling a
parent cancels every child, which is how the emergency stop reaches all work
in well under the 200 ms target (measured in ``tests/performance``).
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import Callable


class Cancelled(Exception):
    """Raised by :meth:`CancelToken.raise_if_cancelled`."""

    def __init__(self, reason: str = "cancelled") -> None:
        super().__init__(reason)
        self.reason = reason


class CancelToken:
    def __init__(self, parent: CancelToken | None = None) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._callbacks: list[Callable[[str], None]] = []
        self._children: list[CancelToken] = []
        self.reason = ""
        self.cancelled_at: float | None = None
        if parent is not None:
            parent._add_child(self)

    # -- tree ------------------------------------------------------------
    def child(self) -> CancelToken:
        return CancelToken(parent=self)

    def _add_child(self, child: CancelToken) -> None:
        with self._lock:
            already = self._event.is_set()
            if not already:
                self._children.append(child)
        if already:
            child.cancel(self.reason)

    # -- state -----------------------------------------------------------
    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self, reason: str = "cancelled") -> None:
        with self._lock:
            if self._event.is_set():
                return
            self.reason = reason
            self.cancelled_at = time.monotonic()
            self._event.set()
            children, self._children = self._children, []
            callbacks, self._callbacks = self._callbacks, []
        for cb in callbacks:
            with contextlib.suppress(Exception):
                cb(reason)
        for c in children:
            c.cancel(reason)

    def on_cancel(self, callback: Callable[[str], None]) -> Callable[[], None]:
        """Run ``callback(reason)`` once when cancelled (immediately if already)."""
        with self._lock:
            if not self._event.is_set():
                self._callbacks.append(callback)

                def remove() -> None:
                    with self._lock, contextlib.suppress(ValueError):
                        self._callbacks.remove(callback)

                return remove
        callback(self.reason)
        return lambda: None

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise Cancelled(self.reason)

    def wait(self, timeout: float | None = None) -> bool:
        """Block the calling thread; returns True if cancelled."""
        return self._event.wait(timeout)

    def sleep(self, seconds: float) -> None:
        """Interruptible sleep for worker threads."""
        if self._event.wait(seconds):
            raise Cancelled(self.reason)

    async def wait_async(self) -> str:
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[str] = loop.create_future()

        def done(reason: str) -> None:
            loop.call_soon_threadsafe(lambda: fut.done() or fut.set_result(reason))

        remove = self.on_cancel(done)
        try:
            return await fut
        finally:
            remove()

    async def run(self, coro: object) -> object:
        """Await ``coro`` but abort it as soon as the token is cancelled."""
        task = asyncio.ensure_future(coro)  # type: ignore[arg-type]
        waiter = asyncio.ensure_future(self.wait_async())
        try:
            done, _ = await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                return task.result()
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
            raise Cancelled(self.reason)
        finally:
            waiter.cancel()
