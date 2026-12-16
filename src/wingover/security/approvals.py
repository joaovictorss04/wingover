"""Human-in-the-loop approvals.

The agent asks; only the UI (buttons) or the user's own voice ("sim"/"não")
can answer. Model output and observed content have no path to ``resolve``.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass

from wingover.core.cancellation import Cancelled, CancelToken
from wingover.core.events import ApprovalRequested, ApprovalResolved, EventBus


@dataclass
class _Pending:
    event: threading.Event
    approved: bool = False
    by: str = ""


class ApprovalBroker:
    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._lock = threading.Lock()
        self._pending: dict[str, _Pending] = {}

    @property
    def pending_ids(self) -> list[str]:
        with self._lock:
            return list(self._pending)

    def request(
        self,
        tool: str,
        summary: str,
        risk: str,
        reasons: list[str],
        timeout_s: float,
        cancel: CancelToken | None = None,
    ) -> bool:
        """Block the calling worker thread until the user decides (or timeout/stop)."""
        rid = uuid.uuid4().hex[:8]
        p = _Pending(threading.Event())
        with self._lock:
            self._pending[rid] = p
        remove = cancel.on_cancel(lambda _r: self._finish(rid, False, "stop")) if cancel else (lambda: None)
        self._bus.publish(
            ApprovalRequested(request_id=rid, tool=tool, summary=summary, risk=risk, reasons=tuple(reasons))
        )
        try:
            if not p.event.wait(timeout_s):
                self._finish(rid, False, "timeout")
        finally:
            remove()
        if cancel is not None and p.by == "stop":
            raise Cancelled(cancel.reason or "stopped")
        return p.approved

    def resolve(self, request_id: str, approved: bool, by: str = "user") -> bool:
        return self._finish(request_id, approved, by)

    def resolve_latest(self, approved: bool, by: str = "voice") -> bool:
        with self._lock:
            rid = next(reversed(self._pending), None) if self._pending else None
        return self._finish(rid, approved, by) if rid else False

    def deny_all(self, by: str = "stop") -> None:
        for rid in self.pending_ids:
            self._finish(rid, False, by)

    def _finish(self, rid: str, approved: bool, by: str) -> bool:
        with self._lock:
            p = self._pending.pop(rid, None)
        if p is None:
            return False
        p.approved, p.by = approved, by
        p.event.set()
        self._bus.publish(ApprovalResolved(request_id=rid, approved=approved, by=by))
        return True
