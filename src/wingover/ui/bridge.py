"""Bridge from the thread-agnostic EventBus to Qt signals.

The bridge lives on the GUI thread. Events published from worker threads are
re-emitted as signals; Qt's AutoConnection queues them onto the GUI thread
because the receivers live there.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from wingover.core import events as ev
from wingover.core.events import EventBus


class EventBridge(QObject):
    state_changed = Signal(str, str, str)  # old, new, detail
    audio_level = Signal(str, float, float)  # source, rms, peak
    transcript = Signal(str, str, bool, str)  # role, text, final, turn_id
    capture = Signal(bool, str)  # active, target
    action_started = Signal(str, str, str, str)  # id, tool, summary, risk
    action_finished = Signal(str, str, bool, object, str, float)  # id, tool, ok, verified, message, ms
    approval_requested = Signal(str, str, str, str, object)  # id, tool, summary, risk, reasons
    approval_resolved = Signal(str, bool, str)  # id, approved, by
    usage = Signal(object)  # ev.UsageUpdate
    error = Signal(str, bool, str)  # message, recoverable, source
    notice = Signal(str, str)  # text, level
    emergency_stop = Signal(str)
    injection = Signal(str, str)  # source, excerpt

    def __init__(self, bus: EventBus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus = bus
        self._unsub: Callable[[], None] | None = bus.subscribe(ev.Event, self._dispatch)

    def close(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    def _dispatch(self, e: ev.Event) -> None:  # runs in the publisher's thread
        match e:
            case ev.StateChanged():
                self.state_changed.emit(e.old, e.new, e.detail)
            case ev.AudioLevel():
                self.audio_level.emit(e.source, float(e.rms), float(e.peak))
            case ev.TranscriptDelta():
                self.transcript.emit(e.role, e.text, e.final, e.turn_id)
            case ev.UserUtterance():
                if e.source == "text":
                    self.transcript.emit("user", e.text, True, e.turn_id or "text")
            case ev.CaptureActive():
                self.capture.emit(e.active, e.target)
            case ev.ActionStarted():
                self.action_started.emit(e.action_id, e.tool, e.summary, e.risk)
            case ev.ActionFinished():
                self.action_finished.emit(
                    e.action_id, e.tool, e.ok, e.verified, e.message, float(e.duration_ms)
                )
            case ev.ApprovalRequested():
                self.approval_requested.emit(e.request_id, e.tool, e.summary, e.risk, list(e.reasons))
            case ev.ApprovalResolved():
                self.approval_resolved.emit(e.request_id, e.approved, e.by)
            case ev.UsageUpdate():
                self.usage.emit(e)
            case ev.ErrorRaised():
                self.error.emit(e.message, e.recoverable, e.source)
            case ev.Notice():
                self.notice.emit(e.text, e.level)
            case ev.EmergencyStop():
                self.emergency_stop.emit(e.reason)
            case ev.InjectionSuspected():
                self.injection.emit(e.source, e.excerpt)
            case _:
                pass
