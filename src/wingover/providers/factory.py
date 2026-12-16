"""Builds concrete providers from the configuration.

Speech modules (``local_stt``, ``windows_tts``, ``openai_audio``) are imported
lazily so optional dependencies are only needed when a role uses them.
"""

from __future__ import annotations

from typing import Literal

from wingover.core.config import AppConfig, ModelRef, ProviderKind, ProviderProfile
from wingover.providers.base import ChatProvider, ProviderError, RealtimeSession, SpeechToText, TextToSpeech
from wingover.security.secrets import get_api_key

ChatRole = Literal["conversation", "reasoning", "vision", "tools"]

_OPENAI_COMPATIBLE = {
    ProviderKind.OPENAI,
    ProviderKind.OPENROUTER,
    ProviderKind.OLLAMA,
    ProviderKind.LMSTUDIO,
    ProviderKind.LLAMACPP,
    ProviderKind.OPENAI_COMPATIBLE,
}


def _require_key(profile: ProviderProfile) -> str:
    key = get_api_key(profile)
    if not key:
        raise ProviderError(
            f"no API key for provider profile '{profile.name}' ({profile.kind.value}). "
            "Add it in Settings > Models (stored in Windows Credential Manager) "
            "or set the environment variable."
        )
    return key


def build_chat_for(config: AppConfig, ref: ModelRef) -> ChatProvider:
    profile = config.profile(ref.profile)
    kind = profile.kind
    if kind == ProviderKind.ANTHROPIC:
        from wingover.providers.anthropic import AnthropicChat

        return AnthropicChat(
            ref.model,
            _require_key(profile),
            base_url=profile.resolved_base_url,
            timeout_s=profile.timeout_s,
            extra_headers=profile.extra_headers,
        )
    if kind == ProviderKind.GEMINI:
        from wingover.providers.gemini import GeminiChat

        return GeminiChat(
            ref.model,
            _require_key(profile),
            base_url=profile.resolved_base_url,
            timeout_s=profile.timeout_s,
            reasoning_effort=ref.reasoning_effort,
        )
    if kind in _OPENAI_COMPATIBLE:
        from wingover.providers.openai_compat import OpenAICompatibleChat

        key = get_api_key(profile) if profile.is_local else _require_key(profile)
        if kind == ProviderKind.OPENAI_COMPATIBLE and not key:
            key = None  # self-hosted servers often need no key
        return OpenAICompatibleChat(
            ref.model,
            profile.resolved_base_url,
            key,
            provider_name=kind.value,
            extra_headers=profile.extra_headers,
            timeout_s=profile.timeout_s,
            reasoning_effort=ref.reasoning_effort,
        )
    raise ProviderError(f"unsupported provider kind: {kind}")  # pragma: no cover


def build_chat(config: AppConfig, role: ChatRole) -> ChatProvider:
    ref: ModelRef | None = getattr(config.roles, role)
    if ref is None:
        # fall back to the tools model, which every mode configures
        ref = config.roles.tools
    if ref is None:
        raise ProviderError(f"no model configured for role '{role}'")
    return build_chat_for(config, ref)


def build_stt(config: AppConfig) -> SpeechToText:
    spec = config.roles.transcription.strip()
    parts = spec.split(":")
    if parts[0] == "local":
        engine = parts[1] if len(parts) > 1 else "faster-whisper"
        if engine != "faster-whisper":
            raise ProviderError(f"unknown local speech-to-text engine: {engine}")
        size = parts[2] if len(parts) > 2 else "small"
        from wingover.providers.local_stt import FasterWhisperSTT

        return FasterWhisperSTT(model_size=size)
    if len(parts) < 2:
        raise ProviderError(
            f"invalid transcription spec: {spec!r} (use 'local:faster-whisper:small' or 'openai:<model>')"
        )
    profile = config.profile(parts[0])
    if profile.kind not in _OPENAI_COMPATIBLE:
        raise ProviderError(
            f"cloud transcription needs an OpenAI-compatible profile, got {profile.kind.value}"
        )
    from wingover.providers.openai_audio import OpenAITranscription

    key = get_api_key(profile) if profile.is_local else _require_key(profile)
    return OpenAITranscription(key, ":".join(parts[1:]), profile.resolved_base_url)


def build_tts(config: AppConfig) -> TextToSpeech:
    spec = config.roles.tts.strip()
    parts = spec.split(":")
    if parts[0] == "windows":
        voice = parts[1] if len(parts) > 1 and parts[1] not in ("", "auto") else None
        from wingover.providers.windows_tts import WindowsTTS

        return WindowsTTS(voice=voice, language=config.language)
    if len(parts) < 3:
        raise ProviderError(f"invalid tts spec: {spec!r} (use 'windows:auto' or '<profile>:<model>:<voice>')")
    profile = config.profile(parts[0])
    if profile.kind not in _OPENAI_COMPATIBLE:
        raise ProviderError(f"cloud TTS needs an OpenAI-compatible profile, got {profile.kind.value}")
    from wingover.providers.openai_audio import OpenAITTS

    key = get_api_key(profile) if profile.is_local else _require_key(profile)
    return OpenAITTS(key, parts[1], parts[2], profile.resolved_base_url)


def build_realtime(config: AppConfig) -> RealtimeSession | None:
    ref = config.roles.realtime
    if ref is None:
        return None
    profile = config.profile(ref.profile)
    if profile.kind != ProviderKind.OPENAI:
        raise ProviderError("realtime speech-to-speech is currently implemented for OpenAI profiles only")
    from wingover.providers.openai_realtime import DEFAULT_URL, OpenAIRealtimeSession

    base = profile.base_url
    url = DEFAULT_URL
    if base:  # derive wss URL from a custom https base, e.g. a proxy
        url = base.rstrip("/").replace("https://", "wss://").replace("http://", "ws://") + "/realtime"
    lang = config.language.split("-")[0].lower()
    return OpenAIRealtimeSession(_require_key(profile), ref.model, url=url, language=lang)
