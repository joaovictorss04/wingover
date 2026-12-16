"""Assistant state machine (the ten visual states shown by the overlay)."""

from __future__ import annotations

import threading
import time
from collections import deque
from enum import StrEnum

from wingover.core.events import EventBus, StateChanged


class AssistantState(StrEnum):
    IDLE = "idle"  # waiting for interaction
    LISTENING = "listening"  # hearing the user
    THINKING = "thinking"  # interpreting the request
    OBSERVING = "observing"  # analysing the screen
    PLANNING = "planning"  # deciding the next actions
    EXECUTING = "executing"  # acting on the computer
    SPEAKING = "speaking"  # answering by voice
    WAITING = "waiting"  # waiting for the user's approval
    PAUSED = "paused"  # activity suspended by the user
    ERROR = "error"  # showing a recoverable failure


# States that mean "the agent is doing something the user may want to stop".
BUSY_STATES = frozenset(
    {
        AssistantState.THINKING,
        AssistantState.OBSERVING,
        AssistantState.PLANNING,
        AssistantState.EXECUTING,
        AssistantState.SPEAKING,
        AssistantState.WAITING,
    }
)


class StateMachine:
    """Holds the current state, publishes changes and keeps a short history.

    Transitions are deliberately permissive (the agent loop can move between
    any two states), but PAUSED is sticky: while paused only ``resume()``,
    ``set(ERROR)`` or ``set(IDLE)`` leave it.
    """

    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._lock = threading.Lock()
        self._state = AssistantState.IDLE
        self._before_pause = AssistantState.IDLE
        self.history: deque[tuple[float, AssistantState, str]] = deque(maxlen=200)

    @property
    def state(self) -> AssistantState:
        return self._state

    @property
    def is_busy(self) -> bool:
        return self._state in BUSY_STATES

    def set(self, new: AssistantState, detail: str = "") -> bool:
        with self._lock:
            old = self._state
            if old == AssistantState.PAUSED and new not in (AssistantState.IDLE, AssistantState.ERROR):
                self._before_pause = new
                return False
            if old == new:
                return False
            self._state = new
            self.history.append((time.monotonic(), new, detail))
        self._bus.publish(StateChanged(old=old.value, new=new.value, detail=detail))
        return True

    def pause(self) -> None:
        with self._lock:
            if self._state == AssistantState.PAUSED:
                return
            self._before_pause = self._state if self._state != AssistantState.ERROR else AssistantState.IDLE
            old, self._state = self._state, AssistantState.PAUSED
            self.history.append((time.monotonic(), AssistantState.PAUSED, "pause"))
        self._bus.publish(StateChanged(old=old.value, new=AssistantState.PAUSED.value, detail="pause"))

    def resume(self) -> None:
        with self._lock:
            if self._state != AssistantState.PAUSED:
                return
            target = self._before_pause
            if target in BUSY_STATES:
                target = AssistantState.IDLE  # work was cancelled when paused
            self._state = target
            self.history.append((time.monotonic(), target, "resume"))
        self._bus.publish(StateChanged(old=AssistantState.PAUSED.value, new=target.value, detail="resume"))
