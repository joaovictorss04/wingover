"""Provider-neutral contracts for chat/vision models, speech-to-text,
text-to-speech and realtime speech-to-speech sessions.

Every concrete provider (OpenAI, Anthropic, Gemini, OpenRouter, Ollama,
LM Studio, llama.cpp, local Whisper, Windows TTS, …) implements one of these
interfaces, so any role can be swapped without touching the agent.
"""

from __future__ import annotations

import base64
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from wingover.core.cancellation import CancelToken

Role = Literal["system", "user", "assistant", "tool"]


# --- messages ---------------------------------------------------------------


@dataclass
class TextPart:
    text: str


@dataclass
class ImagePart:
    data: bytes
    mime: str = "image/jpeg"
    detail: Literal["low", "high", "auto"] = "auto"
    width: int = 0
    height: int = 0

    @property
    def b64(self) -> str:
        return base64.b64encode(self.data).decode("ascii")

    @property
    def data_url(self) -> str:
        return f"data:{self.mime};base64,{self.b64}"


Part = TextPart | ImagePart


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str = ""


@dataclass
class Message:
    role: Role
    content: list[Part] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None  # set when role == "tool"
    name: str | None = None  # tool name when role == "tool"

    @classmethod
    def text(cls, role: Role, text: str) -> Message:
        return cls(role=role, content=[TextPart(text)])

    @property
    def plain_text(self) -> str:
        return "".join(p.text for p in self.content if isinstance(p, TextPart))

    @property
    def images(self) -> list[ImagePart]:
        return [p for p in self.content if isinstance(p, ImagePart)]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema (object)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    audio_input_tokens: int = 0
    audio_output_tokens: int = 0
    image_count: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cached_input_tokens + other.cached_input_tokens,
            self.audio_input_tokens + other.audio_input_tokens,
            self.audio_output_tokens + other.audio_output_tokens,
            self.image_count + other.image_count,
        )


@dataclass
class ChatResponse:
    text: str
    tool_calls: list[ToolCall]
    usage: Usage
    model: str
    stop_reason: str = ""
    latency_ms: float = 0.0
    first_token_ms: float | None = None


class ProviderError(Exception):
    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable


TextCallback = Callable[[str], None]


class ChatProvider(ABC):
    """A chat model with optional vision and tool calling."""

    provider_name: str = "base"

    def __init__(self, model: str) -> None:
        self.model = model

    @property
    def supports_vision(self) -> bool:
        return True

    @property
    def supports_tools(self) -> bool:
        return True

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        temperature: float | None = None,
        max_tokens: int = 1024,
        cancel: CancelToken | None = None,
        on_text: TextCallback | None = None,
    ) -> ChatResponse:
        """Run one model turn. ``on_text`` receives streamed text deltas."""

    async def aclose(self) -> None:  # pragma: no cover - optional
        return None


# --- speech -----------------------------------------------------------------


@dataclass
class AudioClip:
    pcm: np.ndarray  # int16 mono
    sample_rate: int

    @property
    def duration_s(self) -> float:
        return len(self.pcm) / float(self.sample_rate or 1)


@dataclass
class Transcript:
    text: str
    language: str = ""
    duration_s: float = 0.0
    latency_ms: float = 0.0


class SpeechToText(ABC):
    name: str = "stt"

    @abstractmethod
    async def transcribe(self, clip: AudioClip, language: str = "pt-BR") -> Transcript: ...

    async def warmup(self) -> None:
        return None


class TextToSpeech(ABC):
    name: str = "tts"

    @abstractmethod
    async def synthesize(
        self, text: str, *, voice: str | None = None, language: str = "pt-BR"
    ) -> AudioClip: ...

    def voices(self) -> list[str]:
        return []


# --- realtime speech-to-speech ------------------------------------------------


@dataclass
class RealtimeHandlers:
    on_audio: Callable[[bytes], None] | None = None  # pcm16 mono at session output rate
    on_transcript: Callable[[str, str, bool], None] | None = None  # (role, text, final)
    on_speech_started: Callable[[], None] | None = None
    on_speech_stopped: Callable[[], None] | None = None
    on_tool_call: Callable[[ToolCall], Awaitable[str]] | None = None  # returns tool output text
    on_response_done: Callable[[Usage], None] | None = None
    on_error: Callable[[str], None] | None = None


class RealtimeSession(ABC):
    input_sample_rate: int = 24000
    output_sample_rate: int = 24000

    @abstractmethod
    async def connect(self, instructions: str, tools: list[ToolSpec], handlers: RealtimeHandlers) -> None: ...

    @abstractmethod
    async def send_audio(self, pcm16: bytes) -> None: ...

    @abstractmethod
    async def send_image(self, image: ImagePart, note: str = "") -> None: ...

    @abstractmethod
    async def send_text(self, text: str) -> None: ...

    @abstractmethod
    async def cancel_response(self, played_ms: int | None = None) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...


# --- helpers ------------------------------------------------------------------


def to_openai_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
        }
        for t in tools
    ]


def to_anthropic_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]
