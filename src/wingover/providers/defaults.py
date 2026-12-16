"""Recommended default model roles per operating mode.

Model names were checked against the official model/pricing pages on
2026-12-16 (see ``docs/protocols/chat-providers.md``). They are defaults,
not requirements: every role can point to any profile/model in Settings.

* CLOUD  — OpenAI realtime speech-to-speech for the conversation, a mid-tier
  OpenAI model for tools/vision and a stronger one for planning.
* HYBRID — everything audio stays local (Silero VAD, faster-whisper, Windows
  OneCore TTS); a cloud model reasons and reads screenshots only per turn.
* LOCAL  — a vision+tool-calling model served by llama.cpp ``llama-server``
  (OpenAI-compatible) on this machine; zero API cost.
"""

from __future__ import annotations

from wingover.core.config import Mode, ModelRef, Roles

# Model name the local server is expected to expose. llama.cpp's server accepts
# any name for its loaded model; for Ollama set it to the pulled tag.
LOCAL_VLM_MODEL = "qwen3-vl-8b-instruct"


def default_roles(mode: Mode) -> Roles:
    if mode == Mode.CLOUD:
        tools = ModelRef(profile="openai", model="gpt-6.1-terra", max_output_tokens=1024)
        return Roles(
            conversation=tools,
            reasoning=ModelRef(
                profile="openai", model="gpt-6.2-sol", max_output_tokens=2048, reasoning_effort="low"
            ),
            vision=tools,
            tools=tools,
            realtime=ModelRef(profile="openai", model="gpt-realtime-2.1-mini"),
            transcription="openai:gpt-transcribe",
            tts="windows:auto",  # realtime speaks by itself; Windows TTS is the fallback
        )
    if mode == Mode.HYBRID:
        tools = ModelRef(profile="openai", model="gpt-6.1-terra", max_output_tokens=1024)
        return Roles(
            conversation=ModelRef(profile="openai", model="gpt-6-luna", max_output_tokens=512),
            reasoning=tools,
            vision=tools,
            tools=tools,
            realtime=None,
            transcription="local:faster-whisper:small",
            tts="windows:auto",
        )
    local = ModelRef(profile="llamacpp", model=LOCAL_VLM_MODEL, max_output_tokens=1024, temperature=0.2)
    return Roles(
        conversation=local,
        reasoning=local,
        vision=local,
        tools=local,
        realtime=None,
        transcription="local:faster-whisper:small",
        tts="windows:auto",
    )
