"""Application configuration (pydantic models persisted as TOML).

Secrets are NEVER stored here: API keys live in Windows Credential Manager
(see ``wingover.security.secrets``) or in environment variables.
"""

from __future__ import annotations

import os
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Literal

import tomli_w
from pydantic import BaseModel, Field, field_validator

APP_NAME = "Wingover"


def config_dir() -> Path:
    base = os.environ.get("WINGOVER_HOME") or os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_NAME if "WINGOVER_HOME" not in os.environ else Path(base)


def data_dir() -> Path:
    if "WINGOVER_HOME" in os.environ:
        return Path(os.environ["WINGOVER_HOME"]) / "data"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


class Mode(StrEnum):
    CLOUD = "cloud"  # speech-to-speech realtime API + cloud vision
    HYBRID = "hybrid"  # local VAD/STT/TTS + cloud reasoning/vision
    LOCAL = "local"  # everything on this machine


class ProviderKind(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"  # via Google's OpenAI-compatible endpoint
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"
    LMSTUDIO = "lmstudio"
    LLAMACPP = "llamacpp"
    OPENAI_COMPATIBLE = "openai_compatible"


DEFAULT_BASE_URLS: dict[ProviderKind, str] = {
    ProviderKind.OPENAI: "https://api.openai.com/v1",
    ProviderKind.ANTHROPIC: "https://api.anthropic.com/v1",
    ProviderKind.GEMINI: "https://generativelanguage.googleapis.com/v1beta/openai",
    ProviderKind.OPENROUTER: "https://openrouter.ai/api/v1",
    ProviderKind.OLLAMA: "http://127.0.0.1:11434/v1",
    ProviderKind.LMSTUDIO: "http://127.0.0.1:1234/v1",
    ProviderKind.LLAMACPP: "http://127.0.0.1:8080/v1",
}

API_KEY_ENV: dict[ProviderKind, str] = {
    ProviderKind.OPENAI: "OPENAI_API_KEY",
    ProviderKind.ANTHROPIC: "ANTHROPIC_API_KEY",
    ProviderKind.GEMINI: "GEMINI_API_KEY",
    ProviderKind.OPENROUTER: "OPENROUTER_API_KEY",
}

LOCAL_KINDS = frozenset({ProviderKind.OLLAMA, ProviderKind.LMSTUDIO, ProviderKind.LLAMACPP})


class ProviderProfile(BaseModel):
    """A connection to one model provider. ``name`` is referenced by roles."""

    name: str
    kind: ProviderKind
    base_url: str | None = None
    timeout_s: float = 60.0
    extra_headers: dict[str, str] = Field(default_factory=dict)

    @property
    def resolved_base_url(self) -> str:
        return (self.base_url or DEFAULT_BASE_URLS.get(self.kind, "")).rstrip("/")

    @property
    def is_local(self) -> bool:
        return self.kind in LOCAL_KINDS


class ModelRef(BaseModel):
    profile: str
    model: str
    temperature: float | None = None
    max_output_tokens: int = 1024
    reasoning_effort: str | None = None


class Roles(BaseModel):
    """Which model fills each role. Any role may point to any profile."""

    conversation: ModelRef | None = None  # speaks with the user (cascaded mode)
    reasoning: ModelRef | None = None  # plans multi-step tasks
    vision: ModelRef | None = None  # reads screenshots
    tools: ModelRef | None = None  # drives the computer-use loop
    realtime: ModelRef | None = None  # speech-to-speech session (cloud mode)
    transcription: str = "local:faster-whisper:small"  # "local:..." or "<profile>:<model>"
    tts: str = "windows:auto"  # "windows:<voice>" or "<profile>:<model>:<voice>"


class VadSettings(BaseModel):
    engine: Literal["silero", "energy"] = "silero"
    threshold: float = Field(0.5, ge=0.05, le=0.95)
    min_speech_ms: int = 160
    min_silence_ms: int = 550
    speech_pad_ms: int = 200
    # During playback the mic also hears the assistant: be stricter before barging in.
    barge_in_threshold: float = Field(0.75, ge=0.05, le=0.99)
    barge_in_min_speech_ms: int = 260


class AudioSettings(BaseModel):
    input_device: str | None = None  # None = system default
    output_device: str | None = None
    sample_rate: int = 16000
    frame_ms: int = 32  # 512 samples at 16 kHz (Silero VAD window)
    barge_in: bool = True
    noise_gate_dbfs: float = -60.0
    vad: VadSettings = Field(default_factory=VadSettings)


class VisionSettings(BaseModel):
    capture: Literal["on_demand", "adaptive", "continuous"] = "adaptive"
    min_fps: float = Field(0.2, ge=0.0, le=15.0)
    max_fps: float = Field(2.0, ge=0.1, le=15.0)
    monitor: int = 0  # 0 = monitor of the foreground window
    max_image_side: int = 1280
    jpeg_quality: int = Field(70, ge=30, le=95)
    prefer_accessibility_tree: bool = True
    ocr_fallback: bool = True
    max_elements: int = 160
    set_of_marks: bool = True  # draw numbered boxes over screenshots
    redact_sensitive_text: bool = True  # mask secrets/PII in screen text sent to cloud models


class SecuritySettings(BaseModel):
    allowed_apps: list[str] = Field(default_factory=list)  # empty = any app not blocked
    blocked_apps: list[str] = Field(
        default_factory=lambda: [
            "keepass.exe",
            "keepassxc.exe",
            "1password.exe",
            "bitwarden.exe",
            "securityhealthui.exe",
            "regedit.exe",
            "mmc.exe",
            "gpedit.msc",
            "consent.exe",
            "credentialuibroker.exe",
        ]
    )
    allowed_dirs: list[str] = Field(default_factory=list)  # file tools only work inside these
    allowed_commands: list[str] = Field(default_factory=list)  # exact command prefixes
    confirm_at: Literal["moderate", "high", "critical"] = "high"
    block_at: Literal["high", "critical"] = "critical"
    max_steps_per_task: int = Field(40, ge=1, le=500)
    max_actions_per_minute: int = Field(90, ge=1, le=1000)
    max_task_seconds: int = Field(600, ge=10)
    repeat_limit: int = Field(3, ge=2, le=20)  # identical consecutive actions before abort
    approval_timeout_s: int = 60
    daily_budget_usd: float = Field(2.0, ge=0.0)
    telemetry: bool = False  # there is no telemetry code; kept explicit for clarity
    keep_history: bool = False
    history_retention_days: int = Field(7, ge=0, le=365)
    log_retention_days: int = Field(7, ge=0, le=365)


class HotkeySettings(BaseModel):
    toggle_listen: str = "ctrl+alt+space"
    emergency_stop: str = "ctrl+alt+backspace"
    pause: str = "ctrl+alt+p"
    show_hide: str = "ctrl+alt+w"


class UiSettings(BaseModel):
    theme: Literal["dark", "light", "system"] = "system"
    opacity: float = Field(0.94, ge=0.3, le=1.0)
    position: tuple[int, int] | None = None
    show_transcript: bool = True
    start_with_windows: bool = False
    start_minimized: bool = False


class AppConfig(BaseModel):
    version: int = 1
    mode: Mode = Mode.HYBRID
    language: str = "pt-BR"
    assistant_name: str = "Wingover"
    speak_replies: bool = False  # silent mode by default: act and show text; True = also speak
    instant_commands: bool = True  # simple commands ("abre o explorador") skip the AI model
    profiles: list[ProviderProfile] = Field(
        default_factory=lambda: [
            ProviderProfile(name="openai", kind=ProviderKind.OPENAI),
            ProviderProfile(name="anthropic", kind=ProviderKind.ANTHROPIC),
            ProviderProfile(name="gemini", kind=ProviderKind.GEMINI),
            ProviderProfile(name="openrouter", kind=ProviderKind.OPENROUTER),
            ProviderProfile(name="ollama", kind=ProviderKind.OLLAMA),
            ProviderProfile(name="lmstudio", kind=ProviderKind.LMSTUDIO),
            ProviderProfile(name="llamacpp", kind=ProviderKind.LLAMACPP),
        ]
    )
    roles: Roles = Field(default_factory=Roles)
    audio: AudioSettings = Field(default_factory=AudioSettings)
    vision: VisionSettings = Field(default_factory=VisionSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    hotkeys: HotkeySettings = Field(default_factory=HotkeySettings)
    ui: UiSettings = Field(default_factory=UiSettings)

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        return v.strip() or "pt-BR"

    def profile(self, name: str) -> ProviderProfile:
        for p in self.profiles:
            if p.name == name:
                return p
        raise KeyError(f"unknown provider profile: {name!r}")

    # -- persistence -----------------------------------------------------
    @classmethod
    def path(cls) -> Path:
        return config_dir() / "config.toml"

    @classmethod
    def load(cls, path: Path | None = None) -> AppConfig:
        p = path or cls.path()
        if not p.exists():
            return cls()
        with p.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))

    def save(self, path: Path | None = None) -> Path:
        p = path or self.path()
        p.parent.mkdir(parents=True, exist_ok=True)
        data = self.model_dump(mode="json", exclude_none=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(tomli_w.dumps(data).encode("utf-8"))
        tmp.replace(p)
        return p
