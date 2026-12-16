"""OpenAI Realtime API (GA) speech-to-speech session over WebSocket.

Protocol reference: https://platform.openai.com/docs/api-reference/realtime-server-events
and https://platform.openai.com/docs/guides/realtime-conversations (accessed 2026-12-16).
See ``docs/protocols/openai-realtime.md`` for the event subset used here.

Audio: PCM16 mono at 24 kHz both ways (the only PCM rate the API accepts).
Barge-in: the server emits ``input_audio_buffer.speech_started`` (and, with
``interrupt_response`` on, cancels the in-flight response itself). The client
must stop local playback immediately and call :meth:`cancel_response` with the
number of milliseconds actually played so the server truncates the assistant
item to what the user heard (``conversation.item.truncate``).

Both GA event names (``response.output_audio.delta`` …) and the older beta
names (``response.audio.delta`` …) are accepted on receive.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import uuid
from typing import Any

import websockets
from websockets.asyncio.client import ClientConnection, connect

from wingover.providers.base import (
    ImagePart,
    ProviderError,
    RealtimeHandlers,
    RealtimeSession,
    ToolCall,
    ToolSpec,
    Usage,
)
from wingover.providers.http import backoff_delay
from wingover.providers.openai_compat import parse_arguments

log = logging.getLogger(__name__)

DEFAULT_URL = "wss://api.openai.com/v1/realtime"
SAMPLE_RATE = 24000
BYTES_PER_MS = SAMPLE_RATE * 2 // 1000  # pcm16 mono

_AUDIO_DELTA = {"response.output_audio.delta", "response.audio.delta"}
_AUDIO_TRANSCRIPT_DELTA = {"response.output_audio_transcript.delta", "response.audio_transcript.delta"}
_AUDIO_TRANSCRIPT_DONE = {"response.output_audio_transcript.done", "response.audio_transcript.done"}
_TEXT_DELTA = {"response.output_text.delta", "response.text.delta"}
_TEXT_DONE = {"response.output_text.done", "response.text.done"}


def to_realtime_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    """Realtime uses a flat function-tool shape (no nested ``function`` object)."""
    return [
        {"type": "function", "name": t.name, "description": t.description, "parameters": t.parameters}
        for t in tools
    ]


class OpenAIRealtimeSession(RealtimeSession):
    input_sample_rate = SAMPLE_RATE
    output_sample_rate = SAMPLE_RATE

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-realtime-2.1-mini",
        *,
        url: str = DEFAULT_URL,
        voice: str = "marin",
        language: str = "pt",
        transcription_model: str | None = "gpt-transcribe",
        turn_detection: str | None = "semantic_vad",
        eagerness: str = "auto",
        vad_threshold: float = 0.5,
        prefix_padding_ms: int = 300,
        silence_duration_ms: int = 500,
        noise_reduction: str | None = "near_field",
        speed: float = 1.0,
        max_reconnects: int = 3,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        if not api_key:
            raise ProviderError("OpenAI API key is missing for the realtime session")
        self.api_key = api_key
        self.model = model
        self.url = url
        self.voice = voice
        self.language = language
        self.transcription_model = transcription_model
        self.turn_detection = turn_detection
        self.eagerness = eagerness
        self.vad_threshold = vad_threshold
        self.prefix_padding_ms = prefix_padding_ms
        self.silence_duration_ms = silence_duration_ms
        self.noise_reduction = noise_reduction
        self.speed = speed
        self.max_reconnects = max_reconnects
        self.extra_headers = extra_headers or {}

        self._ws: ClientConnection | None = None
        self._reader: asyncio.Task[None] | None = None
        self._handlers = RealtimeHandlers()
        self._instructions = ""
        self._tools: list[ToolSpec] = []
        self._closing = False
        self._ready = asyncio.Event()
        self._send_lock = asyncio.Lock()
        # response tracking
        self.response_active = False
        self.current_response_id: str | None = None
        self.current_audio_item_id: str | None = None
        self.current_audio_ms = 0.0
        self._tool_tasks: dict[str, list[asyncio.Task[None]]] = {}
        self._background: set[asyncio.Task[None]] = set()
        self.total_usage = Usage()

    # -- session config --------------------------------------------------------
    def session_config(self) -> dict[str, Any]:
        audio_in: dict[str, Any] = {"format": {"type": "audio/pcm", "rate": SAMPLE_RATE}}
        audio_in["noise_reduction"] = {"type": self.noise_reduction} if self.noise_reduction else None
        if self.transcription_model:
            audio_in["transcription"] = {"model": self.transcription_model, "language": self.language}
        if self.turn_detection == "semantic_vad":
            audio_in["turn_detection"] = {
                "type": "semantic_vad",
                "eagerness": self.eagerness,
                "create_response": True,
                "interrupt_response": True,
            }
        elif self.turn_detection == "server_vad":
            audio_in["turn_detection"] = {
                "type": "server_vad",
                "threshold": self.vad_threshold,
                "prefix_padding_ms": self.prefix_padding_ms,
                "silence_duration_ms": self.silence_duration_ms,
                "create_response": True,
                "interrupt_response": True,
            }
        else:
            audio_in["turn_detection"] = None
        session: dict[str, Any] = {
            "type": "realtime",
            "model": self.model,
            "instructions": self._instructions,
            "output_modalities": ["audio"],
            "audio": {
                "input": audio_in,
                "output": {
                    "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                    "voice": self.voice,
                    "speed": self.speed,
                },
            },
        }
        if self._tools:
            session["tools"] = to_realtime_tools(self._tools)
            session["tool_choice"] = "auto"
        return session

    # -- lifecycle ---------------------------------------------------------------
    async def connect(self, instructions: str, tools: list[ToolSpec], handlers: RealtimeHandlers) -> None:
        self._instructions, self._tools, self._handlers = instructions, list(tools), handlers
        self._closing = False
        await self._open()
        self._reader = asyncio.create_task(self._read_loop(), name="realtime-reader")

    async def _open(self) -> None:
        sep = "&" if "?" in self.url else "?"
        uri = f"{self.url}{sep}model={self.model}"
        headers = {"Authorization": f"Bearer {self.api_key}", **self.extra_headers}
        self._ready.clear()
        try:
            self._ws = await connect(
                uri, additional_headers=headers, max_size=16 * 1024 * 1024, open_timeout=15
            )
        except (OSError, websockets.exceptions.WebSocketException) as exc:
            raise ProviderError(f"realtime connection failed: {exc}", retryable=True) from exc
        await self._send({"type": "session.update", "session": self.session_config()})

    async def close(self) -> None:
        self._closing = True
        for tasks in self._tool_tasks.values():
            for t in tasks:
                t.cancel()
        if self._ws is not None:
            with contextlib.suppress(Exception):
                await self._ws.close()
        if self._reader is not None:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader
        self._ws = None

    async def wait_ready(self, timeout: float = 10.0) -> bool:
        try:
            await asyncio.wait_for(self._ready.wait(), timeout)
            return True
        except TimeoutError:
            return False

    # -- client events -------------------------------------------------------------
    async def _send(self, event: dict[str, Any]) -> None:
        if self._ws is None:
            raise ProviderError("realtime session is not connected")
        async with self._send_lock:
            await self._ws.send(json.dumps(event, ensure_ascii=False))

    async def send_audio(self, pcm16: bytes) -> None:
        if not pcm16:
            return
        await self._send(
            {"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm16).decode("ascii")}
        )

    async def send_image(self, image: ImagePart, note: str = "") -> None:
        content: list[dict[str, Any]] = []
        if note:
            content.append({"type": "input_text", "text": note})
        content.append({"type": "input_image", "image_url": image.data_url, "detail": image.detail})
        await self._send(
            {
                "type": "conversation.item.create",
                "item": {"type": "message", "role": "user", "content": content},
            }
        )

    async def send_text(self, text: str) -> None:
        await self._send(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": text}],
                },
            }
        )
        await self._send({"type": "response.create"})

    async def cancel_response(self, played_ms: int | None = None) -> None:
        """Stop the current response and truncate its audio to what was played."""
        if self.response_active:
            await self._send({"type": "response.cancel"})
        if self.current_audio_item_id and played_ms is not None:
            end = max(0, min(int(played_ms), int(self.current_audio_ms)))
            await self._send(
                {
                    "type": "conversation.item.truncate",
                    "item_id": self.current_audio_item_id,
                    "content_index": 0,
                    "audio_end_ms": end,
                }
            )
            self.current_audio_item_id = None

    # -- server events -----------------------------------------------------------------
    async def _read_loop(self) -> None:
        attempts = 0
        while not self._closing:
            ws = self._ws
            try:
                assert ws is not None
                async for raw in ws:
                    attempts = 0
                    try:
                        event = json.loads(raw)
                    except (TypeError, json.JSONDecodeError):
                        continue
                    await self._dispatch(event)
            except asyncio.CancelledError:
                raise
            except websockets.exceptions.ConnectionClosed:
                pass
            except Exception as exc:  # keep the session alive on handler errors
                log.exception("realtime reader error")
                self._error(f"realtime reader error: {exc}")
            if self._closing:
                return
            # unexpected disconnect: reconnect with backoff (server-side context is lost)
            if attempts >= self.max_reconnects:
                self._error("realtime connection lost; reconnect attempts exhausted")
                return
            await asyncio.sleep(backoff_delay(attempts))
            attempts += 1
            try:
                await self._open()
                self._error("realtime connection was lost and re-established; conversation context was reset")
            except ProviderError as exc:
                self._error(str(exc))

    def _error(self, message: str) -> None:
        if self._handlers.on_error:
            self._handlers.on_error(message)

    async def _dispatch(self, ev: dict[str, Any]) -> None:
        t = ev.get("type", "")
        h = self._handlers
        if t in ("session.created", "session.updated"):
            self._ready.set()
        elif t == "input_audio_buffer.speech_started":
            if h.on_speech_started:
                h.on_speech_started()
        elif t == "input_audio_buffer.speech_stopped":
            if h.on_speech_stopped:
                h.on_speech_stopped()
        elif t == "conversation.item.input_audio_transcription.delta":
            if h.on_transcript and ev.get("delta"):
                h.on_transcript("user", ev["delta"], False)
        elif t == "conversation.item.input_audio_transcription.completed":
            if h.on_transcript:
                h.on_transcript("user", ev.get("transcript", ""), True)
        elif t == "response.created":
            self.response_active = True
            self.current_response_id = (ev.get("response") or {}).get("id")
        elif t in _AUDIO_DELTA:
            data = base64.b64decode(ev.get("delta") or "")
            item = ev.get("item_id")
            if item != self.current_audio_item_id:
                self.current_audio_item_id, self.current_audio_ms = item, 0.0
            self.current_audio_ms += len(data) / BYTES_PER_MS
            if h.on_audio and data:
                h.on_audio(data)
        elif t in _AUDIO_TRANSCRIPT_DELTA or t in _TEXT_DELTA:
            if h.on_transcript and ev.get("delta"):
                h.on_transcript("assistant", ev["delta"], False)
        elif t in _AUDIO_TRANSCRIPT_DONE or t in _TEXT_DONE:
            if h.on_transcript:
                h.on_transcript("assistant", ev.get("transcript") or ev.get("text") or "", True)
        elif t == "response.function_call_arguments.done":
            rid = ev.get("response_id") or self.current_response_id or "_"
            call = ToolCall(
                id=ev.get("call_id") or uuid.uuid4().hex,
                name=ev.get("name", ""),
                arguments=parse_arguments(ev.get("arguments", "")),
                raw_arguments=ev.get("arguments", ""),
            )
            task = asyncio.create_task(self._run_tool(call))
            self._tool_tasks.setdefault(rid, []).append(task)
        elif t == "response.done":
            resp = ev.get("response") or {}
            self.response_active = False
            usage = self._usage(resp.get("usage"))
            self.total_usage = self.total_usage + usage
            if h.on_response_done:
                h.on_response_done(usage)
            rid = resp.get("id") or self.current_response_id or "_"
            tasks = self._tool_tasks.pop(rid, []) + self._tool_tasks.pop("_", [])
            if tasks and resp.get("status") != "cancelled":
                bg = asyncio.create_task(self._continue_after_tools(tasks))
                self._background.add(bg)
                bg.add_done_callback(self._background.discard)
        elif t == "error":
            err = ev.get("error") or {}
            msg = err.get("message") or str(err)
            # Cancelling when nothing is in flight is harmless.
            if "no active response" not in msg.lower():
                self._error(f"realtime error: {msg}")

    async def _run_tool(self, call: ToolCall) -> None:
        output = ""
        if self._handlers.on_tool_call is None:
            output = json.dumps({"ok": False, "error": "tools are not available"})
        else:
            try:
                output = await self._handlers.on_tool_call(call)
            except asyncio.CancelledError:
                output = json.dumps({"ok": False, "error": "cancelled by the user"})
            except Exception as exc:
                output = json.dumps({"ok": False, "error": f"tool failed: {exc}"})
        with contextlib.suppress(ProviderError, websockets.exceptions.ConnectionClosed):
            await self._send(
                {
                    "type": "conversation.item.create",
                    "item": {"type": "function_call_output", "call_id": call.id, "output": output},
                }
            )

    async def _continue_after_tools(self, tasks: list[asyncio.Task[None]]) -> None:
        await asyncio.gather(*tasks, return_exceptions=True)
        if not self._closing:
            with contextlib.suppress(ProviderError, websockets.exceptions.ConnectionClosed):
                await self._send({"type": "response.create"})

    @staticmethod
    def _usage(u: dict[str, Any] | None) -> Usage:
        if not u:
            return Usage()
        ind = u.get("input_token_details") or {}
        outd = u.get("output_token_details") or {}
        return Usage(
            input_tokens=int(u.get("input_tokens") or 0),
            output_tokens=int(u.get("output_tokens") or 0),
            cached_input_tokens=int(ind.get("cached_tokens") or 0),
            audio_input_tokens=int(ind.get("audio_tokens") or 0),
            audio_output_tokens=int(outd.get("audio_tokens") or 0),
            image_count=0,
        )
