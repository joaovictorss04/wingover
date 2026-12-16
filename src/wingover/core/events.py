"""Typed application events and a small thread-safe event bus.

Every subsystem (audio, vision, automation, agent, UI) communicates through
events published on a single :class:`EventBus`. Handlers run synchronously in
the publisher's thread, so they must be fast and thread-safe; UI code bridges
them onto the Qt thread (see ``wingover.ui.bridge``) and async code hops onto
its loop with ``loop.call_soon_threadsafe``.

Events are plain frozen dataclasses so they can later be serialised to JSON
and sent over IPC without changing their producers (see ADR-0002).
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, TypeVar

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """Base class of all events. ``ts`` is a monotonic timestamp in seconds."""

    ts: float = field(default_factory=time.monotonic)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["type"] = type(self).__name__
        return data


# --- assistant lifecycle -------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class StateChanged(Event):
    old: str
    new: str
    detail: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrorRaised(Event):
    message: str
    recoverable: bool = True
    source: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class EmergencyStop(Event):
    reason: str = "user"


@dataclass(frozen=True, slots=True, kw_only=True)
class Notice(Event):
    """Short human-readable status line for the UI (not spoken)."""

    text: str
    level: str = "info"  # info | warning | error


# --- conversation --------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TranscriptDelta(Event):
    """Incremental transcript text. ``final`` marks the end of an utterance."""

    role: str  # "user" | "assistant"
    text: str
    final: bool = False
    turn_id: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class UserUtterance(Event):
    """A complete user request (from speech-to-text or typed input)."""

    text: str
    source: str = "voice"  # voice | text
    turn_id: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioLevel(Event):
    source: str  # "mic" | "speaker"
    rms: float  # 0.0 .. 1.0
    peak: float = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechStarted(Event):
    during_playback: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechEnded(Event):
    duration_ms: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class BargeIn(Event):
    """The user started talking while the assistant was speaking or acting."""

    latency_ms: float = 0.0


# --- vision / actions ----------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureActive(Event):
    active: bool
    target: str = ""  # e.g. "monitor 1", "window: Notepad"


@dataclass(frozen=True, slots=True, kw_only=True)
class ActionStarted(Event):
    action_id: str
    tool: str
    summary: str
    risk: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ActionFinished(Event):
    action_id: str
    tool: str
    ok: bool
    verified: bool | None
    message: str
    duration_ms: float = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalRequested(Event):
    request_id: str
    tool: str
    summary: str
    risk: str
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalResolved(Event):
    request_id: str
    approved: bool
    by: str = "user"  # user | timeout | stop


@dataclass(frozen=True, slots=True, kw_only=True)
class InjectionSuspected(Event):
    source: str
    excerpt: str


# --- usage ---------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageUpdate(Event):
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0
    images: int = 0
    cost_usd: float = 0.0


E = TypeVar("E", bound=Event)
Handler = Callable[[Any], None]


class EventBus:
    """Synchronous, thread-safe publish/subscribe hub.

    Subscribing to :class:`Event` receives every event. Exceptions raised by
    handlers are logged and never propagate to publishers.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._handlers: dict[type[Event], list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> Callable[[], None]:
        with self._lock:
            self._handlers[event_type].append(handler)

        def unsubscribe() -> None:
            with self._lock:
                handlers = self._handlers.get(event_type, [])
                if handler in handlers:
                    handlers.remove(handler)

        return unsubscribe

    def publish(self, event: Event) -> None:
        with self._lock:
            targets: list[Handler] = []
            for cls in type(event).__mro__:
                if cls in self._handlers:
                    targets.extend(self._handlers[cls])
                if cls is Event:
                    break
        for handler in targets:
            try:
                handler(event)
            except Exception:
                log.exception("event handler failed for %s", type(event).__name__)
