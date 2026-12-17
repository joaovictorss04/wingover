"""Executes tool calls safely: validate → limits → assess risk in context →
allow / ask / deny → run on the automation thread → verify → report.
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import logging
import os
import re
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar
from urllib.parse import urlparse

from pydantic import ValidationError

from wingover.automation.tools import ToolContext, ToolRegistry, ToolResult, find_window, validation_message
from wingover.core.cancellation import Cancelled, CancelToken
from wingover.core.config import SecuritySettings
from wingover.core.events import ActionFinished, ActionStarted, EventBus
from wingover.core.state import AssistantState, StateMachine
from wingover.platform.base import DesktopBackend
from wingover.providers.base import ToolCall
from wingover.security.approvals import ApprovalBroker
from wingover.security.policy import Decision, PermissionPolicy, PolicyError
from wingover.security.redact import redact, redact_text
from wingover.security.risk import ActionContext, Risk, assess
from wingover.vision.observation import Observer

log = logging.getLogger(__name__)
T = TypeVar("T")


def _com_init() -> None:
    if os.name == "nt":
        ctypes.windll.ole32.CoInitializeEx(None, 0x0)  # type: ignore[attr-defined]  # COINIT_MULTITHREADED


class ActionExecutor:
    def __init__(
        self,
        registry: ToolRegistry,
        desktop: DesktopBackend,
        observer: Observer,
        policy: PermissionPolicy,
        approvals: ApprovalBroker,
        bus: EventBus,
        state: StateMachine | None,
        settings: SecuritySettings,
        language: str = "pt-BR",
    ) -> None:
        self.registry = registry
        self.desktop = desktop
        self.observer = observer
        self.policy = policy
        self.approvals = approvals
        self.bus = bus
        self.state = state
        self.settings = settings
        self.language = language
        self._pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="wingover-automation", initializer=_com_init
        )
        self.history: list[dict[str, Any]] = []

    async def on_automation_thread(self, fn: Callable[..., T], *args: Any) -> T:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, lambda: fn(*args))

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # -- context ---------------------------------------------------------------
    def _context(self, tool: str = "", raw: dict[str, Any] | None = None) -> ActionContext:
        ctx = ActionContext()
        raw = raw or {}
        try:
            win = self.observer.pick_window()
            if tool in {"window_action", "focus_window"} and raw.get("window"):
                # Judge the window the action targets, not whatever happens to be in front.
                with contextlib.suppress(Exception):
                    win = find_window(self.desktop, os.getpid(), str(raw["window"]))
            if tool in {"click_element", "element_action", "set_value"} and raw.get("element_id") is not None:
                el = self.observer.element(int(raw["element_id"]))
                if el is not None:
                    ctx.target_name = el.name
            if win is not None:
                ctx.process_name, ctx.window_title, ctx.elevated_target = (
                    win.process_name,
                    win.title,
                    win.elevated,
                )
            focused = self.desktop.focused_element()
            if focused is not None:
                ctx.focused_is_password = focused.is_password
                ctx.focused_control = focused.control_type
        except Exception as exc:
            log.debug("context probe failed: %s", exc)
        return ctx

    # -- main --------------------------------------------------------------------
    async def execute(self, call: ToolCall, cancel: CancelToken) -> ToolResult:
        tool = self.registry.get(call.name)
        if tool is None:
            return ToolResult(
                False, f"unknown tool {call.name!r}; available: {', '.join(self.registry.names())}"
            )
        try:
            args = tool.parse(call.arguments)
        except ValidationError as exc:
            return ToolResult(False, validation_message(exc))
        raw = args.model_dump()
        try:
            self.policy.check_limits(tool.name, raw)
        except PolicyError as exc:
            return ToolResult(False, f"policy: {exc}")

        ctx = (
            await self.on_automation_thread(self._context, tool.name, raw)
            if tool.targets_window
            else ActionContext()
        )
        assessment = assess(tool.name, tool.risk, raw, ctx)
        if tool.name == "web_fetch" and _looks_like_exfiltration(str(raw.get("url", ""))):
            assessment.raise_to(Risk.HIGH, "URL carries long or sensitive-looking data")
        if tool.targets_window and ctx.process_name:
            try:
                self.policy.check_app(ctx.process_name)
            except PolicyError as exc:
                return ToolResult(False, f"policy: {exc}")
        verdict = self.policy.decide(assessment)
        summary = redact_text(tool.summary(args))
        where = (
            f' in "{redact_text(ctx.window_title)[:60]}"' if tool.targets_window and ctx.window_title else ""
        )

        if verdict.decision == Decision.DENY:
            self._record(tool.name, summary, assessment.risk, "denied", verdict.message)
            return ToolResult(False, verdict.message)
        if verdict.decision == Decision.ASK:
            if self.state:
                self.state.set(AssistantState.WAITING, summary)
            loop = asyncio.get_running_loop()
            approved = await loop.run_in_executor(
                None,
                lambda: self.approvals.request(
                    tool.name,
                    summary + where,
                    assessment.risk.label,
                    assessment.reasons[1:],
                    self.settings.approval_timeout_s,
                    cancel,
                ),
            )
            if not approved:
                self._record(tool.name, summary, assessment.risk, "declined", "")
                return ToolResult(
                    False, "the user did NOT approve this action. Do not retry it; ask what to do."
                )

        action_id = uuid.uuid4().hex[:8]
        if self.state and tool.name not in {"observe_screen", "list_windows"}:
            self.state.set(AssistantState.EXECUTING, summary)
        elif self.state:
            self.state.set(AssistantState.OBSERVING, summary)
        self.bus.publish(
            ActionStarted(
                action_id=action_id, tool=tool.name, summary=summary + where, risk=assessment.risk.label
            )
        )
        t0 = time.perf_counter()
        tctx = ToolContext(self.desktop, self.policy, self.observer, cancel, self.language)
        try:
            cancel.raise_if_cancelled()
            result = await cancel.run(self.on_automation_thread(tool.handler, args, tctx))
        except Cancelled:
            self.bus.publish(
                ActionFinished(
                    action_id=action_id,
                    tool=tool.name,
                    ok=False,
                    verified=None,
                    message="cancelled",
                    duration_ms=(time.perf_counter() - t0) * 1000,
                )
            )
            raise
        except PolicyError as exc:
            result = ToolResult(False, f"policy: {exc}")
        except Exception as exc:
            log.exception("tool %s failed", tool.name)
            result = ToolResult(False, f"{type(exc).__name__}: {redact_text(str(exc))[:300]}")
        assert isinstance(result, ToolResult)
        ms = (time.perf_counter() - t0) * 1000
        msg = redact(result.output.splitlines()[0] if result.output else "").text[:160]
        self.bus.publish(
            ActionFinished(
                action_id=action_id,
                tool=tool.name,
                ok=result.ok,
                verified=result.verified,
                message=msg,
                duration_ms=ms,
            )
        )
        self._record(tool.name, summary, assessment.risk, "ok" if result.ok else "failed", msg, ms)
        return result

    def _record(self, tool: str, summary: str, risk: Risk, outcome: str, msg: str, ms: float = 0.0) -> None:
        self.history.append(
            {
                "t": time.time(),
                "tool": tool,
                "summary": summary,
                "risk": risk.label,
                "outcome": outcome,
                "message": msg,
                "ms": round(ms, 1),
            }
        )
        del self.history[:-500]


_LONG_TOKEN = re.compile(r"[A-Za-z0-9_\-+/=%]{80,}")


def _looks_like_exfiltration(url: str) -> bool:
    u = urlparse(url)
    payload = f"{u.path}?{u.query}#{u.fragment}"
    return bool(_LONG_TOKEN.search(payload)) or redact(payload).changed
