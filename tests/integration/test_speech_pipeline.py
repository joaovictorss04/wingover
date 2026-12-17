"""End-to-end speech pipeline without a human voice.

Portuguese speech is synthesised with the Windows OneCore voices, embedded in
silence and streamed through FileSource -> Silero VAD -> Segmenter ->
faster-whisper. Model-dependent tests are opt-in via the ``local_models``
marker (they download ~150-500 MB on first run); device tests use ``audio``.

Run (PowerShell):
    $env:WINGOVER_LOCAL_MODEL_TESTS=1; $env:WINGOVER_AUDIO_TESTS=1
    pytest tests/integration/test_speech_pipeline.py -s
Set WINGOVER_TEST_WHISPER=base for the faster, less accurate model.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import unicodedata

import numpy as np
import pytest

from wingover.audio.resample import resample
from wingover.audio.stream import FileSource
from wingover.core.config import AudioSettings, VadSettings
from wingover.core.events import BargeIn, EventBus, UserUtterance
from wingover.providers.base import AudioClip

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows speech stack")

RATE = 16000
PHRASE_1 = "Abra o bloco de notas e escreva olá mundo."
PHRASE_2 = "Depois salve o arquivo na pasta de documentos."
WHISPER_SIZE = os.environ.get("WINGOVER_TEST_WHISPER", "small")


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def speech_onset(pcm: np.ndarray, thresh: int = 500) -> int:
    idx = np.flatnonzero(np.abs(pcm.astype(np.int32)) > thresh)
    return int(idx[0]) if idx.size else 0


@pytest.fixture(scope="module")
def phrases() -> list[np.ndarray]:
    from wingover.providers.windows_tts import WindowsTTS

    async def make() -> list[np.ndarray]:
        tts = WindowsTTS(language="pt-BR")
        out = []
        for text in (PHRASE_1, PHRASE_2):
            t0 = time.perf_counter()
            clip = await tts.synthesize(text)
            print(
                f"\n[tts] {len(text)} chars -> {clip.duration_s:.2f}s audio "
                f"in {(time.perf_counter() - t0) * 1000:.0f} ms"
            )
            out.append(resample(clip.pcm, clip.sample_rate, RATE))
        return out

    return asyncio.run(make())


def with_noise(x: np.ndarray, seed: int = 1, level: float = 20.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.clip(x.astype(np.float32) + rng.normal(0, level, len(x)), -32768, 32767).astype(np.int16)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(RATE * seconds), np.int16)


@pytest.fixture(scope="module")
def silero():
    from wingover.audio.vad import SileroVad

    try:
        return SileroVad()
    except FileNotFoundError:
        pytest.skip("Silero model missing: run scripts/fetch_models.py")


def test_windows_tts_has_portuguese_voice() -> None:
    from wingover.providers.windows_tts import WindowsTTS

    voices = WindowsTTS().voices()
    assert voices, "Windows reported no speech voices"
    if not any("pt-BR" in v for v in voices):
        pytest.skip(f"no pt-BR voice installed (language pack missing): {voices}")


def test_silero_segments_two_phrases(phrases: list[np.ndarray], silero) -> None:
    from wingover.audio.vad import Segment, Segmenter

    audio = with_noise(np.concatenate([silence(0.6), phrases[0], silence(1.2), phrases[1], silence(1.0)]))
    seg = Segmenter(VadSettings(), RATE, 512)
    silero.reset()
    events = []
    times = []
    for f in FileSource(audio, RATE).frames_sync():
        t0 = time.perf_counter()
        p = silero(f.pcm)
        times.append((time.perf_counter() - t0) * 1000)
        events += seg.process(f.pcm, p, f.t)
    segments = [e for e in events if isinstance(e, Segment)]
    print(f"\n[vad] silero per-frame: mean {np.mean(times):.3f} ms, p95 {np.percentile(times, 95):.3f} ms")
    print(f"[vad] segments: {[(round(s.start_t, 2), round(s.end_t, 2)) for s in segments]}")
    assert len(segments) == 2
    p1_on = 0.6 + speech_onset(phrases[0]) / RATE
    assert abs(segments[0].start_t - p1_on) < 0.35  # pre-roll pad is 200 ms


@pytest.mark.local_models
def test_full_pipeline_transcribes_portuguese(phrases: list[np.ndarray], silero) -> None:
    from wingover.audio.frontend import VoiceFrontend
    from wingover.providers.local_stt import FasterWhisperSTT

    stt = FasterWhisperSTT(WHISPER_SIZE)
    t0 = time.perf_counter()
    asyncio.run(stt.warmup())
    print(
        f"\n[stt] faster-whisper {WHISPER_SIZE} on {stt.device}/{stt.compute_type}: "
        f"load {(time.perf_counter() - t0) * 1000:.0f} ms"
    )

    audio = with_noise(np.concatenate([silence(0.6), phrases[0], silence(1.2), phrases[1], silence(1.0)]))
    bus = EventBus()
    utterances: list[UserUtterance] = []
    bus.subscribe(UserUtterance, utterances.append)
    silero.reset()
    fe = VoiceFrontend(bus, silero, stt, AudioSettings())

    async def go() -> None:
        await fe.run(FileSource(audio, RATE))

    asyncio.run(go())
    for tr in fe.transcripts:
        print(
            f"[stt] {tr.text!r} audio {tr.duration_s:.2f}s latency {tr.latency_ms:.0f} ms "
            f"RTF {tr.latency_ms / 1000 / tr.duration_s:.3f}"
        )
    print(f"[vad] mean per-frame inside frontend: {fe.vad_ms_per_frame:.3f} ms")
    assert len(utterances) == 2
    first, second = norm(utterances[0].text), norm(utterances[1].text)
    for word in ("abra", "bloco", "notas", "ola", "mundo"):
        assert word in first, (word, first)
    for word in ("salve", "arquivo", "documentos"):
        assert word in second, (word, second)


def test_barge_in_latency(phrases: list[np.ndarray], silero) -> None:
    """While the assistant 'speaks', user speech must trigger a barge-in quickly."""
    from wingover.audio.frontend import VoiceFrontend

    results = {}
    for label, vad in (
        ("speakers (default strict)", VadSettings()),
        ("headset (relaxed)", VadSettings(barge_in_threshold=0.6, barge_in_min_speech_ms=96)),
    ):
        bus = EventBus()
        barge: list[BargeIn] = []
        bus.subscribe(BargeIn, barge.append)
        interrupted: list[float] = []
        silero.reset()
        fe = VoiceFrontend(
            bus,
            silero,
            None,
            AudioSettings(vad=vad),
            speaking=lambda: True,
            on_barge_in=lambda sink=interrupted: sink.append(time.perf_counter()),
        )
        lead = 0.8
        audio = with_noise(np.concatenate([silence(lead), phrases[0], silence(0.5)]))
        asyncio.run(fe.run(FileSource(audio, RATE)))
        assert barge, label
        true_onset = lead + speech_onset(phrases[0]) / RATE
        detect_t = fe.starts[0].detect_t
        from_true_onset = (detect_t - true_onset) * 1000
        results[label] = (barge[0].latency_ms, from_true_onset)
        print(
            f"\n[barge-in] {label}: {barge[0].latency_ms:.0f} ms after VAD onset; "
            f"{from_true_onset:.0f} ms of audio after true speech onset; "
            f"min-speech window {vad.barge_in_min_speech_ms} ms"
        )
        assert interrupted
    # relaxed (headset) profile meets the <= 150 ms target from true onset
    assert results["headset (relaxed)"][1] <= 150 + 64  # allow up to two frames of model lag


@pytest.mark.audio
def test_player_interrupt_latency(phrases: list[np.ndarray]) -> None:
    from wingover.audio.playback import Player

    player = Player(volume=0.15)
    try:
        player.play(AudioClip(phrases[0], RATE))
        time.sleep(0.5)
        assert player.is_playing
        t0 = time.perf_counter()
        player.interrupt()
        call_ms = (time.perf_counter() - t0) * 1000
        time.sleep(0.15)
        assert not player.is_playing
        assert player.last_interrupt_ms is not None
        print(
            f"\n[player] {player.device_name} @ {player.sample_rate} Hz; interrupt() call {call_ms:.2f} ms; "
            f"silence reaches device in ~{player.last_interrupt_ms:.1f} ms "
            f"(incl. {player.output_latency_ms:.1f} ms reported output latency); played {player.played_ms} ms"
        )
        assert player.last_interrupt_ms < 200
    finally:
        player.close()


@pytest.mark.audio
def test_microphone_stream_opens() -> None:
    """Opens the default mic for ~0.6 s; data stays in memory and is discarded."""
    from wingover.audio.stream import MicStream

    bus = EventBus()
    mic = MicStream(AudioSettings(), bus)

    async def grab() -> int:
        n = 0
        async for _ in mic.frames():
            n += 1
            if n >= 18:  # 18 x 32 ms
                mic.stop()
        return n

    try:
        n = asyncio.run(asyncio.wait_for(grab(), timeout=5))
    finally:
        mic.stop()
    print(
        f"\n[mic] {mic.device_name}: {n} frames of {mic.frame_samples} samples at {mic.sample_rate} Hz "
        f"(native {mic.native_rate} Hz, dropped {mic.dropped})"
    )
    assert n >= 18
