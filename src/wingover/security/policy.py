"""Permission policy: turns a risk assessment into ALLOW / ASK / DENY.

Also enforces the app allow/block lists, the folder sandbox for file tools,
the shell-command allowlist, rate limits, loop detection and the daily budget.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from wingover.core.config import SecuritySettings
from wingover.security.risk import Assessment, Risk


class Decision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass
class Verdict:
    decision: Decision
    assessment: Assessment
    message: str = ""


class PolicyError(Exception):
    """Raised when an action violates the policy (the message is shown to the model)."""


class PermissionPolicy:
    def __init__(self, settings: SecuritySettings) -> None:
        self.s = settings
        self._lock = threading.Lock()
        self._action_times: deque[float] = deque()
        self._recent: deque[str] = deque(maxlen=max(2, settings.repeat_limit))
        self._steps = 0
        self._task_started = time.monotonic()

    # -- per-task counters ------------------------------------------------
    def start_task(self) -> None:
        with self._lock:
            self._steps = 0
            self._recent.clear()
            self._task_started = time.monotonic()

    def check_limits(self, tool: str, args: dict[str, Any]) -> None:
        """Rate limit, step budget, wall-clock budget and loop detection."""
        now = time.monotonic()
        with self._lock:
            self._steps += 1
            if self._steps > self.s.max_steps_per_task:
                raise PolicyError(f"step limit reached ({self.s.max_steps_per_task}); stopping this task")
            if now - self._task_started > self.s.max_task_seconds:
                raise PolicyError(f"time limit reached ({self.s.max_task_seconds}s); stopping this task")
            while self._action_times and now - self._action_times[0] > 60:
                self._action_times.popleft()
            if len(self._action_times) >= self.s.max_actions_per_minute:
                raise PolicyError("too many actions per minute; slow down")
            self._action_times.append(now)
            if tool not in {"observe_screen", "wait", "list_windows", "system_info"}:
                key = tool + json.dumps(args, sort_keys=True, default=str)
                self._recent.append(key)
                if len(self._recent) >= self.s.repeat_limit and len(set(self._recent)) == 1:
                    self._recent.clear()
                    raise PolicyError(
                        f"the same action was repeated {self.s.repeat_limit} times without progress; "
                        "stop and re-plan or ask the user"
                    )

    # -- decisions ----------------------------------------------------------
    def decide(self, assessment: Assessment) -> Verdict:
        block_at = Risk.parse(self.s.block_at)
        confirm_at = Risk.parse(self.s.confirm_at)
        r = assessment.risk
        if r >= block_at:
            return Verdict(
                Decision.DENY,
                assessment,
                f"blocked: {r.label} risk ({'; '.join(assessment.reasons[1:]) or 'policy'}). "
                "Ask the user to do this step themselves.",
            )
        if r >= confirm_at:
            return Verdict(Decision.ASK, assessment, f"{r.label} risk: needs the user's explicit approval")
        return Verdict(Decision.ALLOW, assessment)

    # -- targets -------------------------------------------------------------
    def check_app(self, process_name: str) -> None:
        name = (process_name or "").lower()
        if not name:
            return
        if name in {b.lower() for b in self.s.blocked_apps}:
            raise PolicyError(f"{process_name} is on the blocked-apps list")
        if self.s.allowed_apps and name not in {a.lower() for a in self.s.allowed_apps}:
            raise PolicyError(f"{process_name} is not on the allowed-apps list")

    def resolve_path(self, raw: str, *, must_exist: bool = False) -> Path:
        """Resolve ``raw`` and make sure it is inside an allowed folder."""
        if not self.s.allowed_dirs:
            raise PolicyError("file access is disabled: no allowed folders are configured")
        expanded = os.path.expandvars(os.path.expanduser(raw.strip().strip('"')))
        p = Path(expanded)
        if not p.is_absolute():
            p = Path(self.s.allowed_dirs[0]) / p
        resolved = p.resolve(strict=False)
        for base in self.s.allowed_dirs:
            b = Path(os.path.expandvars(os.path.expanduser(base))).resolve(strict=False)
            if resolved == b or b in resolved.parents:
                if must_exist and not resolved.exists():
                    raise PolicyError(f"path does not exist: {resolved.name}")
                return resolved
        raise PolicyError("path is outside the allowed folders")

    def check_command(self, command: str) -> None:
        cmd = " ".join(command.split())
        if not self.s.allowed_commands:
            raise PolicyError("running commands is disabled (no allowed commands configured)")
        for allowed in self.s.allowed_commands:
            a = " ".join(allowed.split())
            if cmd == a or cmd.startswith(a + " "):
                if any(ch in cmd[len(a) :] for ch in "&|;><`$\n"):
                    raise PolicyError("command chaining/redirection is not allowed")
                return
        raise PolicyError("command is not on the allowlist")


class BudgetTracker:
    """Tracks estimated API spend per local day; blocks calls past the cap."""

    def __init__(self, daily_budget_usd: float) -> None:
        self.daily_budget_usd = daily_budget_usd
        self._lock = threading.Lock()
        self._day = time.strftime("%Y-%m-%d")
        self.spent_usd = 0.0

    def _roll(self) -> None:
        today = time.strftime("%Y-%m-%d")
        if today != self._day:
            self._day, self.spent_usd = today, 0.0

    def add(self, usd: float) -> None:
        with self._lock:
            self._roll()
            self.spent_usd += max(0.0, usd)

    def check(self) -> None:
        with self._lock:
            self._roll()
            if self.daily_budget_usd > 0 and self.spent_usd >= self.daily_budget_usd:
                raise PolicyError(
                    f"daily budget of US$ {self.daily_budget_usd:.2f} reached; "
                    "raise it in Settings > Security or switch to local mode"
                )
