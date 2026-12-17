"""Session orchestrator: wires voice, agent, state machine, approvals,
interruptions and the emergency stop. Implements the UI's ``UiController``.

Threads: the orchestrator owns one asyncio loop running in a background thread.
UI and hotkey callbacks call the public methods from any thread; they hop onto
the loop with ``run_coroutine_threadsafe``. The emergency stop does its critical
work synchronously in the caller's thread so it never waits behind the loop.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import threading
import time
from collections.abc import Callable, Coroutine
from typing import Any

from wingover.agents.computer_agent import ComputerAgent, TurnResult
from wingover.automation.executor import ActionExecutor
from wingover.automation.tools import build_registry
from wingover.core.cancellation import Cancelled, CancelToken
from wingover.core.config import AppConfig, data_dir
from wingover.core.events import (
    BargeIn,
    EmergencyStop,
    ErrorRaised,
    EventBus,
    Notice,
    TranscriptDelta,
    UserUtterance,
)
from wingover.core.state import AssistantState, StateMachine
from wingover.memory.conversation import ConversationMemory
from wingover.platform.base import DesktopBackend
from wingover.providers.base import ChatProvider, SpeechToText, TextToSpeech, Usage
from wingover.security.approvals import ApprovalBroker
from wingover.security.policy import BudgetTracker, PermissionPolicy

log = logging.getLogger(__name__)

STOP_WORDS = re.compile(
    r"^\s*(pare|para|parar|stop|cancela|cancelar|chega|interrompe|interromper)\b[\s.!,]*$", re.IGNORECASE
)
YES = re.compile(
    r"^\s*(sim|pode|pode sim|aprovado|aprovo|confirmo|confirma|ok|yes|go ahead)\b", re.IGNORECASE
)
SILENT_ON = re.compile(
    r"^\s*(fica|fique|modo|entra no modo|ativa o modo)?\s*(em\s+)?"
    r"(sil[eê]ncio|silencioso|quieto|calado|mudo)"
    r"|^\s*(para|pare) de falar|^\s*n[aã]o (precisa )?fal(e|a) mais"
    r"|^\s*sem voz|^\s*silent mode|^\s*stop talking",
    re.IGNORECASE,
)
SILENT_OFF = re.compile(
    r"^\s*(pode falar|volta a falar|volte a falar|fala comigo|responde falando|responda falando"
    r"|modo voz|com voz|talk to me|speak again)\b[\s.!]*$",
    re.IGNORECASE,
)
# A new utterance that arrives this soon after the previous one, while the assistant has not
# answered or acted yet, continues the same request (the user only paused mid-sentence).
MERGE_WINDOW_S = 5.0
NO = re.compile(r"^\s*(n[aã]o|negado|nega|n[aã]o pode|cancela|no)\b", re.IGNORECASE)


class _TrackingSink:
    def __init__(self, speaker: Any) -> None:
        self.speaker = speaker
        self.fed = False

    def feed(self, text: str) -> None:
        if text:
            self.fed = True
            self.speaker.feed(text)

    def flush(self) -> None:
        self.speaker.flush()


class Session:
    def __init__(
        self,
        config: AppConfig,
        *,
        bus: EventBus | None = None,
        desktop: DesktopBackend | None = None,
        chat: ChatProvider | None = None,
        stt: SpeechToText | None = None,
        tts: TextToSpeech | None = None,
        voice: bool = True,
        hotkeys: bool = True,
        on_show_hide: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self.config = config
        self.bus = bus or EventBus()
        self.state = StateMachine(self.bus)
        self._desktop = desktop
        self._chat = chat
        self._stt = stt
        self._tts = tts
        self.voice_enabled = voice
        self.hotkeys_enabled = hotkeys
        self.on_show_hide = on_show_hide
        self.on_quit = on_quit

        self.policy = PermissionPolicy(config.security)
        self.approvals = ApprovalBroker(self.bus)
        self.budget = BudgetTracker(config.security.daily_budget_usd)
        persist = data_dir() / "history.db" if config.security.keep_history else None
        self.memory = ConversationMemory(
            persist_path=persist, retention_days=config.security.history_retention_days
        )

        self.root = CancelToken()  # tasks (turns, actions, speech); replaced on emergency stop
        self._voice_token = CancelToken()  # microphone pipeline; lives until shutdown
        self._turn_token: CancelToken | None = None
        self._turn_task: asyncio.Task[TurnResult | None] | None = None
        self._last_request = ""
        self._last_source = ""
        self._last_request_t = 0.0
        self._turn_sink: _TrackingSink | None = None
        self._turn_actions0 = 0
        self.live: Any = None
        self._live_task: asyncio.Task[None] | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self.agent: ComputerAgent | None = None
        self.executor: ActionExecutor | None = None
        self.speaker: Any = None
        self.player: Any = None
        self.mic: Any = None
        self.frontend: Any = None
        self.hotkey_manager: Any = None
        self.muted = False
        self.last_stop_ms: float | None = None
        self.turns: list[TurnResult] = []

    # ------------------------------------------------------------------ lifecycle
    def start(self, timeout: float = 30.0) -> None:
        self._thread = threading.Thread(target=self._run_loop, name="wingover-orchestrator", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise RuntimeError("orchestrator did not start in time")
        if self.hotkeys_enabled:
            self._start_hotkeys()

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        self.loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._setup())
        except Exception as exc:
            log.exception("setup failed")
            self.bus.publish(ErrorRaised(message=f"setup failed: {exc}", recoverable=False, source="session"))
        finally:
            self._ready.set()
        loop.run_forever()

    async def _setup(self) -> None:
        cfg = self.config
        if self._desktop is None:
            from wingover.platform.windows.backend import WindowsDesktop

            self._desktop = WindowsDesktop()
        if self._chat is None:
            from wingover.providers.factory import build_chat

            try:
                self._chat = build_chat(cfg, "tools")
            except Exception as exc:
                self.bus.publish(Notice(text=f"No AI model configured: {exc}", level="warning"))
        from wingover.vision.observation import Observer

        is_local = False
        if self._chat is not None:
            ref = cfg.roles.tools
            with contextlib.suppress(Exception):
                is_local = bool(ref and cfg.profile(ref.profile).is_local)
        observer = Observer(
            self._desktop,
            cfg.vision,
            self.bus,
            vision_model=getattr(self._chat, "supports_vision", True),
            redact_text_for_model=not is_local,
            language=cfg.language,
        )
        registry = build_registry()
        self.executor = ActionExecutor(
            registry,
            self._desktop,
            observer,
            self.policy,
            self.approvals,
            self.bus,
            self.state,
            cfg.security,
            cfg.language,
        )
        if self._chat is not None:
            from wingover.providers.pricing import cost

            ref = cfg.roles.tools
            self.agent = ComputerAgent(
                self._chat,
                self.executor,
                registry,
                self.bus,
                self.state,
                self.memory,
                language=cfg.language,
                assistant_name=cfg.assistant_name,
                mode=cfg.mode.value,
                max_steps=cfg.security.max_steps_per_task,
                max_tokens=ref.max_output_tokens if ref else 1024,
                temperature=ref.temperature if ref and ref.temperature is not None else 0.2,
                budget=self.budget,
                is_local_model=is_local,
                cost_fn=lambda u, m: cost(u, m, getattr(self._chat, "provider_name", "")).usd,
            )
            if cfg.vision.capture != "on_demand":
                from wingover.vision.live import LiveScreen

                self.live = LiveScreen(observer, self.executor.on_automation_thread, busy=self._live_busy)
                self.agent.live = self.live
                self._live_task = asyncio.get_running_loop().create_task(self.live.run(self._voice_token))
            asyncio.get_running_loop().create_task(self.agent.warmup())
        warm_apps = getattr(self._desktop, "warm_app_index", None)
        if warm_apps is not None:
            asyncio.get_running_loop().run_in_executor(None, warm_apps)
        if self.voice_enabled:
            await self._setup_voice()

    async def _setup_voice(self) -> None:
        cfg = self.config
        try:
            from wingover.audio.playback import Player
            from wingover.audio.speaker import Speaker

            if self._tts is None:
                from wingover.providers.factory import build_tts

                self._tts = build_tts(cfg)
            self.player = Player(device=cfg.audio.output_device, bus=self.bus)
            self.player.start()
            self.speaker = Speaker(self._tts, self.player, self.bus, language=cfg.language)
            await self.speaker.start()
        except Exception as exc:
            log.exception("speech output unavailable")
            self.bus.publish(Notice(text=f"Speech output unavailable: {exc}", level="warning"))
            self.speaker = None
        try:
            from wingover.audio.frontend import VoiceFrontend
            from wingover.audio.stream import MicStream
            from wingover.audio.vad import create_vad

            if self._stt is None:
                from wingover.providers.factory import build_stt

                self._stt = build_stt(cfg)
            vad = create_vad(cfg.audio.vad, cfg.audio.sample_rate)
            self.frontend = VoiceFrontend(
                self.bus,
                vad,
                self._stt,
                cfg.audio,
                cfg.language,
                speaking=lambda: bool(self.speaker and self.speaker.is_speaking),
                echo_text=lambda: self.speaker.recent_text() if self.speaker is not None else "",
                on_speech_start=self._on_speech_start,
                on_partial=self._on_partial,
                early_end=self._is_instant,
                on_barge_in=self._on_barge_in,
                on_utterance=self._on_utterance,
                vad_in_thread=True,
            )
            self.mic = MicStream(cfg.audio, self.bus)
            self.mic.start()
            asyncio.get_running_loop().create_task(self.frontend.run(self.mic, self._voice_token))
            with contextlib.suppress(Exception):
                await self._stt.warmup()
            self.state.set(AssistantState.LISTENING, "ready")
        except Exception as exc:
            log.exception("microphone pipeline unavailable")
            self.bus.publish(Notice(text=f"Voice input unavailable (type instead): {exc}", level="warning"))
            self.frontend = None

    def _start_hotkeys(self) -> None:
        try:
            from wingover.platform.windows.hotkeys import HotkeyManager

            hk = self.config.hotkeys
            self.hotkey_manager = HotkeyManager()
            self.hotkey_manager.start()
            for combo, cb in (
                (hk.emergency_stop, lambda: self.emergency_stop("hotkey")),
                (hk.toggle_listen, self.toggle_listening),
                (hk.pause, self._toggle_pause),
                (hk.show_hide, lambda: self.on_show_hide() if self.on_show_hide else None),
            ):
                try:
                    self.hotkey_manager.register(combo, cb)
                except Exception as exc:
                    self.bus.publish(Notice(text=f"Hotkey {combo} unavailable: {exc}", level="warning"))
        except Exception as exc:
            self.bus.publish(Notice(text=f"Global hotkeys unavailable: {exc}", level="warning"))

    def stop(self) -> None:
        self.emergency_stop("shutdown")
        self._voice_token.cancel("shutdown")
        if self.hotkey_manager is not None:
            with contextlib.suppress(Exception):
                self.hotkey_manager.stop()
        if self.mic is not None:
            with contextlib.suppress(Exception):
                self.mic.stop()
        if self.loop is not None:

            async def _close() -> None:
                if self._live_task is not None:
                    self._live_task.cancel()
                    with contextlib.suppress(BaseException):
                        await self._live_task
                if self.speaker is not None:
                    with contextlib.suppress(Exception):
                        await self.speaker.close()

            with contextlib.suppress(Exception):
                asyncio.run_coroutine_threadsafe(_close(), self.loop).result(3)
            self.loop.call_soon_threadsafe(self.loop.stop)
        if self.player is not None:
            with contextlib.suppress(Exception):
                self.player.close()
        if self.executor is not None:
            self.executor.shutdown()
        self.memory.close()

    def _submit(self, coro: Coroutine[Any, Any, Any]) -> Any:
        if self.loop is None:
            raise RuntimeError("session not started")
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    # ------------------------------------------------------------------ voice events
    def _live_busy(self) -> bool:
        return (
            self.turn_running
            or self.muted
            or self.state.state in (AssistantState.PAUSED, AssistantState.ERROR)
        )

    @property
    def turn_running(self) -> bool:
        return self._turn_task is not None and not self._turn_task.done()

    def _is_instant(self, text: str) -> bool:
        """True when ``text`` is a complete instant command (lets the mic end the utterance early)."""
        if not self.config.instant_commands or self.approvals.pending_ids or self.turn_running:
            return False
        from wingover.agents.fast_path import is_complete, match

        cmd = match(text)
        return cmd is not None and is_complete(cmd, getattr(self._desktop, "knows_app", None))

    def _on_partial(self, text: str) -> None:
        """Live transcript while the user talks; also prepares the target of an instant command."""
        self.bus.publish(TranscriptDelta(role="user", text=text, final=False))
        if not self.config.instant_commands or self._desktop is None or self.executor is None:
            return
        from wingover.agents.fast_path import prefix_candidate

        cmd = prefix_candidate(text)
        prepare = getattr(self._desktop, "prepare_launch", None)
        if cmd is not None and cmd.kind == "open" and prepare is not None and self.loop is not None:
            # Resolve the app now (start menu / store lookup) so the launch is instant later.
            self.loop.run_in_executor(None, prepare, cmd.target)

    def _on_speech_start(self) -> None:
        # Read the screen while the user is still talking.
        if self.live is not None:
            self.live.prefetch()

    def _on_barge_in(self) -> None:
        if self.speaker is not None:
            self.speaker.interrupt()

    async def _on_utterance(self, text: str, _segment: Any = None) -> None:
        await self.handle_request(text, source="voice")

    # ------------------------------------------------------------------ requests
    async def handle_request(self, text: str, source: str = "text") -> TurnResult | None:
        text = (text or "").strip()
        if not text:
            return None
        if source == "text":
            self.bus.publish(TranscriptDelta(role="user", text=text, final=True))
        self.bus.publish(UserUtterance(text=text, source=source))
        if self.approvals.pending_ids:
            if YES.match(text):
                self.approvals.resolve_latest(True, by="voice")
                return None
            if NO.match(text):
                self.approvals.resolve_latest(False, by="voice")
                return None
        if STOP_WORDS.match(text):
            self.stop_current("voice")
            return None
        if SILENT_ON.match(text) or SILENT_OFF.match(text):
            self.set_speak_replies(bool(SILENT_OFF.match(text)))
            return None
        if self.state.state == AssistantState.PAUSED:
            self.bus.publish(Notice(text="Paused — resume to continue."))
            return None
        previous = ""
        merge = False
        if self.turn_running:
            previous = self._last_request
            merge = self._is_continuation(source)
            await self._cancel_turn("superseded")
        if self.agent is None:
            self.bus.publish(Notice(text="Configure an AI model in Settings > Models.", level="warning"))
            return None
        if merge:
            # The user paused mid-sentence: the two pieces are one request.
            text = f"{previous} {text}"
            request = text
        elif previous:
            # The user talked over the assistant: the new message is now the request.
            request = (
                f"{text}\n\n(The user interrupted you; everything you were doing was stopped. "
                f'Their previous request was "{previous[:200]}". Fulfil the message above as the '
                "current request; use the previous one only if the message clearly refers to it, "
                "e.g. a correction.)"
            )
        else:
            request = text
        self._last_request = text
        self._last_source = source
        self._last_request_t = time.monotonic()
        self._turn_actions0 = len(self.executor.history) if self.executor is not None else 0
        token = self.root.child()
        self._turn_token = token
        fast = None
        if self.config.instant_commands and not merge and not previous and self.executor is not None:
            from wingover.agents.fast_path import match

            fast = match(text)
        coro = self._run_fast(fast, text, token) if fast is not None else self._run_turn(request, token)
        self._turn_task = asyncio.get_running_loop().create_task(coro)
        return await self._turn_task

    def _is_continuation(self, source: str) -> bool:
        """True when the running turn has not answered or acted yet and the previous voice
        utterance was moments ago, i.e. the new one most likely finishes the same sentence."""
        if source != "voice" or self._last_source != "voice":
            return False
        if time.monotonic() - self._last_request_t > MERGE_WINDOW_S:
            return False
        if self._turn_sink is not None and self._turn_sink.fed:
            return False
        acted = self.executor is not None and len(self.executor.history) > self._turn_actions0
        return not acted

    @property
    def speaks(self) -> bool:
        return self.speaker is not None and self.config.speak_replies

    def set_speak_replies(self, on: bool) -> None:
        """Turn spoken replies on/off (silent mode) and remember it."""
        self.config.speak_replies = on
        with contextlib.suppress(Exception):
            self.config.save()
        if not on and self.speaker is not None:
            self.speaker.interrupt()
        pt = self.config.language.lower().startswith("pt")
        msg = (
            ("Respostas por voz ligadas." if pt else "Spoken replies on.")
            if on
            else (
                "Modo silencioso: vou só agir e mostrar o texto."
                if pt
                else "Silent mode: I'll act and show text."
            )
        )
        self.bus.publish(Notice(text=msg))
        self.bus.publish(TranscriptDelta(role="assistant", text=msg, final=True))

    async def _run_fast(self, cmd: Any, text: str, token: CancelToken) -> TurnResult | None:
        """Carry out an instant command with the agent's tools; fall back to the model if it fails."""
        from wingover.agents.fast_path import plan
        from wingover.providers.base import ToolCall

        assert self.executor is not None
        t0 = time.monotonic()
        fg = ""
        with contextlib.suppress(Exception):
            win = await self.executor.on_automation_thread(self.executor.observer.pick_window)
            fg = win.process_name if win is not None else ""
        if cmd.target == "@foreground":
            with contextlib.suppress(Exception):
                win = await self.executor.on_automation_thread(self.executor.observer.pick_window)
                if win is not None:
                    cmd = type(cmd)(cmd.kind, f"#{win.hwnd:#x}", win.title)
        said = cmd.describe(self.config.language)
        self.state.set(AssistantState.EXECUTING, said)
        ok = True
        actions = 0
        for i, (tool, args) in enumerate(plan(cmd, fg)):
            res = await self.executor.execute(ToolCall(id=f"fast{i}", name=tool, arguments=args), token)
            actions += 1
            if not res.ok:
                ok = False
                break
        if not ok:
            log.info("instant command failed; asking the model")
            self._turn_actions0 = len(self.executor.history)  # the failed try does not count as "acted"
            return await self._run_turn(text, token)
        result = TurnResult(said, 0, actions)
        result.duration_s = time.monotonic() - t0
        self.turns.append(result)
        self.memory.add(text, said, actions)
        self.bus.publish(TranscriptDelta(role="assistant", text=said, final=True))
        if self.speaks:
            self.speaker.feed(said)
            self.speaker.flush()
        log.info("instant command done in %.0f ms", result.duration_s * 1000)
        if self.state.state not in (AssistantState.PAUSED, AssistantState.ERROR):
            self.state.set(self._resting_state())
        return result

    async def _run_turn(self, request: str, token: CancelToken) -> TurnResult | None:
        assert self.agent is not None
        sink = _TrackingSink(self.speaker) if self.speaks else None
        self._turn_sink = sink
        try:
            result = await self.agent.run_turn(request, token, sink)
        except Cancelled:
            return None
        except Exception as exc:
            log.exception("turn failed")
            self.bus.publish(ErrorRaised(message=str(exc), source="agent"))
            self.state.set(AssistantState.ERROR, str(exc)[:120])
            return None
        self.turns.append(result)
        if result.cancelled:
            return result
        if result.text:
            if self.speaks:
                if not sink or not sink.fed:
                    await self.speaker.say(result.text)
            else:
                self.bus.publish(TranscriptDelta(role="assistant", text=result.text, final=True))
        if self.speaks and self.speaker.is_speaking:
            self.state.set(AssistantState.SPEAKING)
            with contextlib.suppress(Exception):
                await token.run(self.speaker.wait_done())
        if self.state.state not in (AssistantState.PAUSED, AssistantState.ERROR):
            self.state.set(self._resting_state())
        return result

    def _resting_state(self) -> AssistantState:
        return (
            AssistantState.LISTENING
            if (self.frontend is not None and not self.muted)
            else AssistantState.IDLE
        )

    async def _cancel_turn(self, reason: str) -> None:
        if self._turn_token is not None:
            self._turn_token.cancel(reason)
        if self.speaker is not None:
            self.speaker.interrupt()
        if self._turn_task is not None and not self._turn_task.done():
            with contextlib.suppress(asyncio.TimeoutError, Exception):
                await asyncio.wait_for(asyncio.shield(self._turn_task), timeout=2.0)

    def stop_current(self, reason: str = "user") -> float:
        """Stop the running turn (speech + actions) but keep listening. Returns latency in ms."""
        t0 = time.perf_counter()
        if self._turn_token is not None:
            self._turn_token.cancel(reason)
        if self.speaker is not None:
            self.speaker.interrupt()
        self.approvals.deny_all("stop")
        if self._desktop is not None:
            with contextlib.suppress(Exception):
                self._desktop.release_all()
        if self.state.state != AssistantState.PAUSED:
            self.state.set(self._resting_state(), "stopped")
        return (time.perf_counter() - t0) * 1000

    # ------------------------------------------------------------------ UiController
    def emergency_stop(self, reason: str = "user") -> None:
        t0 = time.perf_counter()
        old_root, self.root = self.root, CancelToken()
        old_root.cancel(f"emergency stop ({reason})")
        if self.speaker is not None:
            self.speaker.interrupt()
        self.approvals.deny_all("stop")
        if self._desktop is not None:
            with contextlib.suppress(Exception):
                self._desktop.release_all()
        self.last_stop_ms = (time.perf_counter() - t0) * 1000
        self.bus.publish(EmergencyStop(reason=reason))
        if self.state.state != AssistantState.PAUSED:
            self.state.set(AssistantState.IDLE, "emergency stop")
        if self.frontend is not None and self.loop is not None and reason != "shutdown":
            # drop a half-heard utterance but keep listening
            with contextlib.suppress(RuntimeError):
                asyncio.run_coroutine_threadsafe(self.frontend.cancel_pending(), self.loop)

    def toggle_listening(self) -> None:
        self.set_muted(not self.muted)

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        if self.frontend is not None:
            (self.frontend.mute if muted else self.frontend.unmute)()
        if not self.state.is_busy and self.state.state != AssistantState.PAUSED:
            self.state.set(self._resting_state())

    def pause(self) -> None:
        self.stop_current("pause")
        if self.frontend is not None:
            self.frontend.mute()
        self.state.pause()

    def resume(self) -> None:
        self.state.resume()
        if self.frontend is not None and not self.muted:
            self.frontend.unmute()
        self.state.set(self._resting_state())

    def _toggle_pause(self) -> None:
        (self.resume if self.state.state == AssistantState.PAUSED else self.pause)()

    def submit_text(self, text: str) -> None:
        self._submit(self.handle_request(text, source="text"))

    def approve(self, request_id: str, approved: bool) -> None:
        self.approvals.resolve(request_id, approved, by="ui")

    def save_config(self, config: AppConfig) -> None:
        config.save()
        self.config = config
        self.policy.s = config.security
        self.budget.daily_budget_usd = config.security.daily_budget_usd
        self.bus.publish(Notice(text="Settings saved. Model and audio changes apply after restart."))

    def quit(self) -> None:
        self.stop()
        if self.on_quit is not None:
            self.on_quit()

    # ------------------------------------------------------------------ helpers
    def run_text(self, text: str, timeout: float = 600.0) -> TurnResult | None:
        """Blocking helper for the CLI and tests."""
        return self._submit(self.handle_request(text, source="text")).result(timeout)

    def usage_total(self) -> Usage:
        total = Usage()
        for t in self.turns:
            total = total + t.usage
        return total


__all__ = ["BargeIn", "Session"]
