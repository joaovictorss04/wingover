"""Cloud speech via OpenAI's audio endpoints (optional, needs an API key).

* ``POST /audio/transcriptions`` (multipart) — models such as
  ``gpt-4o-mini-transcribe``, ``gpt-4o-transcribe``, ``gpt-transcribe``, ``whisper-1``.
* ``POST /audio/speech`` (JSON) with ``response_format="pcm"``: raw 24 kHz
  16-bit little-endian mono. Voices: alloy, ash, ballad, coral, echo, fable,
  onyx, nova, sage, shimmer, verse, marin, cedar.

Parameter names follow OpenAI's published OpenAPI spec (openai/openai-openapi,
checked 2026-12-16). Note: that spec announces a 2027-01-06 shutdown for the
``tts-1``/``gpt-4o-mini-tts`` family, so the model is configurable.
"""

from __future__ import annotations

import io
import time
import wave

import httpx
import numpy as np

from wingover.audio.resample import resample
from wingover.providers.base import AudioClip, ProviderError, SpeechToText, TextToSpeech, Transcript

DEFAULT_BASE_URL = "https://api.openai.com/v1"
PCM_RATE = 24000


def _wav_bytes(clip: AudioClip, rate: int = 16000) -> bytes:
    pcm = clip.pcm if clip.sample_rate == rate else resample(clip.pcm, clip.sample_rate, rate)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.astype(np.int16).tobytes())
    return bio.getvalue()


def _raise_for(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        try:
            msg = resp.json().get("error", {}).get("message", resp.text[:200])
        except Exception:
            msg = resp.text[:200]
        raise ProviderError(
            f"OpenAI audio API error {resp.status_code}: {msg}",
            status=resp.status_code,
            retryable=resp.status_code in (408, 409, 429, 500, 502, 503, 504),
        )


class _Base:
    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ProviderError("missing OpenAI API key")
        self._client = client or httpx.AsyncClient(timeout=timeout_s)
        self._own_client = client is None
        self.base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"}

    async def aclose(self) -> None:
        if self._own_client:
            await self._client.aclose()


class OpenAITranscription(_Base, SpeechToText):
    name = "openai-transcribe"

    def __init__(
        self, api_key: str, model: str = "gpt-4o-mini-transcribe", prompt: str = "", **kw: object
    ) -> None:
        super().__init__(api_key, **kw)  # type: ignore[arg-type]
        self.model = model
        self.prompt = prompt

    async def transcribe(self, clip: AudioClip, language: str = "pt-BR") -> Transcript:
        data = {"model": self.model, "response_format": "json"}
        lang = language.split("-")[0].lower() if language and language != "auto" else ""
        if lang:
            data["language"] = lang
        if self.prompt:
            data["prompt"] = self.prompt
        files = {"file": ("speech.wav", _wav_bytes(clip), "audio/wav")}
        t0 = time.perf_counter()
        resp = await self._client.post(
            f"{self.base_url}/audio/transcriptions", headers=self._headers, data=data, files=files
        )
        _raise_for(resp)
        text = str(resp.json().get("text", "")).strip()
        return Transcript(
            text=text,
            language=lang,
            duration_s=clip.duration_s,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )


class OpenAITTS(_Base, TextToSpeech):
    name = "openai-tts"
    VOICES = (
        "alloy",
        "ash",
        "ballad",
        "coral",
        "echo",
        "fable",
        "onyx",
        "nova",
        "sage",
        "shimmer",
        "verse",
        "marin",
        "cedar",
    )

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini-tts",
        voice: str = "marin",
        instructions: str = "",
        speed: float = 1.0,
        **kw: object,
    ) -> None:
        super().__init__(api_key, **kw)  # type: ignore[arg-type]
        self.model, self.voice, self.instructions, self.speed = model, voice, instructions, speed

    def voices(self) -> list[str]:
        return list(self.VOICES)

    async def synthesize(self, text: str, *, voice: str | None = None, language: str = "pt-BR") -> AudioClip:
        body: dict[str, object] = {
            "model": self.model,
            "input": text[:4096],
            "voice": voice or self.voice,
            "response_format": "pcm",
        }
        if self.instructions and not self.model.startswith("tts-1"):
            body["instructions"] = self.instructions
        if self.speed != 1.0:
            body["speed"] = self.speed
        resp = await self._client.post(f"{self.base_url}/audio/speech", headers=self._headers, json=body)
        _raise_for(resp)
        raw = resp.content
        pcm = np.frombuffer(raw[: len(raw) - len(raw) % 2], dtype="<i2").astype(np.int16)
        return AudioClip(pcm=pcm, sample_rate=PCM_RATE)
