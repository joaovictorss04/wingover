"""Conversation memory.

Short-term memory is the recent turns kept in RAM (text only — tool traces and
screenshots are never carried across turns, which bounds tokens and limits the
spread of observed content). Persistence is OFF by default; when enabled, turns
are redacted before being written to a local SQLite file and pruned after the
configured retention period.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from wingover.providers.base import Message
from wingover.security.redact import redact_text


@dataclass
class Turn:
    user: str
    assistant: str
    ts: float
    actions: int = 0


class ConversationMemory:
    def __init__(
        self, max_turns: int = 10, persist_path: Path | None = None, retention_days: int = 7
    ) -> None:
        self._turns: deque[Turn] = deque(maxlen=max_turns)
        self._lock = threading.Lock()
        self.retention_days = retention_days
        self._db: sqlite3.Connection | None = None
        if persist_path is not None:
            persist_path.parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(str(persist_path), check_same_thread=False)
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS turns (ts REAL, user TEXT, assistant TEXT, actions INTEGER)"
            )
            self.prune()

    def add(self, user: str, assistant: str, actions: int = 0) -> None:
        turn = Turn(user.strip(), assistant.strip(), time.time(), actions)
        with self._lock:
            self._turns.append(turn)
            if self._db is not None:
                self._db.execute(
                    "INSERT INTO turns VALUES (?,?,?,?)",
                    (turn.ts, redact_text(turn.user), redact_text(turn.assistant), actions),
                )
                self._db.commit()

    def messages(self, max_chars: int = 6000) -> list[Message]:
        """Recent turns as alternating user/assistant messages, newest last, within a char budget."""
        with self._lock:
            turns = list(self._turns)
        out: list[Message] = []
        used = 0
        for t in reversed(turns):
            cost = len(t.user) + len(t.assistant)
            if used + cost > max_chars and out:
                break
            used += cost
            out[:0] = [Message.text("user", t.user), Message.text("assistant", t.assistant or "(no reply)")]
        return out

    def clear(self) -> None:
        with self._lock:
            self._turns.clear()

    def prune(self) -> int:
        if self._db is None:
            return 0
        cutoff = time.time() - self.retention_days * 86400
        cur = self._db.execute("DELETE FROM turns WHERE ts < ?", (cutoff,))
        self._db.commit()
        return cur.rowcount

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def __len__(self) -> int:
        return len(self._turns)
