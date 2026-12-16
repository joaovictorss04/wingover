"""OpenAI audio providers against httpx.MockTransport (no network, fake key)."""

import json

import httpx
import numpy as np
import pytest

from wingover.providers.base import AudioClip, ProviderError
from wingover.providers.openai_audio import OpenAITranscription, OpenAITTS

FAKE_KEY = "test-key-not-real"


def make_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_transcription_request_shape() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        body = request.read()
        seen["body"] = body
        return httpx.Response(200, json={"text": " Olá, mundo. "})

    stt = OpenAITranscription(FAKE_KEY, model="gpt-4o-mini-transcribe", client=make_client(handler))
    clip = AudioClip(np.zeros(24000, np.int16), 24000)
    tr = await stt.transcribe(clip, "pt-BR")
    assert tr.text == "Olá, mundo."
    assert seen["url"] == "https://api.openai.com/v1/audio/transcriptions"
    assert seen["auth"] == f"Bearer {FAKE_KEY}"
    assert b'name="model"' in seen["body"] and b"gpt-4o-mini-transcribe" in seen["body"]
    assert b'name="language"\r\n\r\npt' in seen["body"]
    assert b"RIFF" in seen["body"] and b"audio/wav" in seen["body"]


async def test_tts_pcm_decoding() -> None:
    pcm = (np.arange(480) - 240).astype("<i2")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.read())
        assert body["response_format"] == "pcm"
        assert body["voice"] == "marin" and body["model"] == "gpt-4o-mini-tts"
        assert body["input"] == "Oi"
        return httpx.Response(200, content=pcm.tobytes())

    tts = OpenAITTS(FAKE_KEY, client=make_client(handler))
    clip = await tts.synthesize("Oi")
    assert clip.sample_rate == 24000
    assert np.array_equal(clip.pcm, pcm.astype(np.int16))


async def test_errors_are_typed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "rate limited"}})

    tts = OpenAITTS(FAKE_KEY, client=make_client(handler))
    with pytest.raises(ProviderError) as exc:
        await tts.synthesize("Oi")
    assert exc.value.status == 429 and exc.value.retryable


def test_missing_key_is_rejected() -> None:
    with pytest.raises(ProviderError):
        OpenAITTS("")
