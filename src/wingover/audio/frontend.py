"""Voice front-end: audio frames -> VAD -> segments -> speech-to-text -> events.

Publishes ``SpeechStarted``, ``SpeechEnded``, ``BargeIn``,
``TranscriptDelta(role="user", final=True)`` and ``UserUtterance``. Barge-in is
reported as soon as the segmenter confirms speech while the assistant is
speaking; ``on_barge_in`` is called synchronously so the speaker can be
silenced before any transcription happens.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
import unicodedata
import uuid
from collections.abc import Awaitable, Callable

import numpy as np

from wingover.audio.stream import AudioSource, Frame
from wingover.audio.vad import Segment, Segmenter, SpeechStart, Vad
from wingover.core.cancellation import CancelToken
from wingover.core.config import AudioSettings
from wingover.core.events import (
    BargeIn,
    EventBus,
    SpeechEnded,
    SpeechStarted,
    TranscriptDelta,
    UserUtterance,
)
from wingover.providers.base import AudioClip, SpeechToText, Transcript

log = logging.getLogger(__name__)

# Speculative transcription (GPU speech recognition only, unless forced):
PARTIAL_EVERY_MS = 700  # live partial transcript while the user talks
PREFINAL_SILENCE_MS = 150  # transcribe what was said as soon as the user pauses this long
EARLY_END_SILENCE_MS = 220  # a complete instant command ends the utterance after this much silence

# Phrases Whisper-family models commonly hallucinate on noise/silence.
_HALLUCINATIONS = {
    "legendas pela comunidade amara.org",
    "legenda adriana zanotto",
    "obrigado.",
    "obrigada.",
    "thank you.",
    "thanks for watching!",
    "you",
    "...",
    "tchau.",
}


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def is_probable_hallucination(text: str, duration_ms: int) -> bool:
    n = _norm(text)
    if not n or not re.search(r"\w", n):
        return True
    if n in {_norm(h) for h in _HALLUCINATIONS} and duration_ms < 1500:
        return True
    return "amara.org" in n


def is_probable_echo(text: str, spoken: str) -> bool:
    """True when ``text`` looks like the mic hearing the assistant's own speech.

    Without echo cancellation, speakers leak into the mic. A transcript of three
    or more words, most of which the assistant just said, is treated as echo.
    Short replies ("sim", "não", "para") always pass, so voice approvals and
    stop words keep working.
    """
    words = _norm(text).split()
    if len(words) < 3 or not spoken:
        return False
    said = set(_norm(spoken).split())
    hits = sum(1 for w in words if w in said)
    return hits / len(words) >= 0.75


class VoiceFrontend:
    def __init__(
        self,
        bus: EventBus,
        vad: Vad,
        stt: SpeechToText | None,
        settings: AudioSettings | None = None,
        language: str = "pt-BR",
        speaking: Callable[[], bool] | None = None,
        echo_text: Callable[[], str] | None = None,
        on_speech_start: Callable[[], None] | None = None,
        on_partial: Callable[[str], None] | None = None,
        early_end: Callable[[str], bool] | None = None,
        speculative: bool | None = None,
        on_barge_in: Callable[[], None] | None = None,
        on_utterance: Callable[[str, Segment], Awaitable[None] | None] | None = None,
        min_utterance_ms: int = 250,
        vad_in_thread: bool = False,
    ) -> None:
        self.bus = bus
        self.vad = vad
        self.stt = stt
        self.settings = settings or AudioSettings()
        self.language = language
        self._speaking = speaking or (lambda: False)
        self.echo_text = echo_text
        self.on_speech_start = on_speech_start
        self.on_partial = on_partial
        self.early_end = early_end
        self.speculative = speculative  # None = only when speech recognition runs on the GPU
        self._spec_task: asyncio.Task[None] | None = None
        self._spec: tuple[int, int, float, str] | None = None  # (segment id, frames, silence ms, text)
        self._early_ok = False
        self._last_partial_frames = 0
        self.early_ends = 0
        self.reused_transcripts = 0
        self.on_barge_in = on_barge_in
        self.on_utterance = on_utterance
        self.min_utterance_ms = min_utterance_ms
        self.vad_in_thread = vad_in_thread
        self.segmenter = Segmenter(self.settings.vad, vad.sample_rate, vad.frame_samples)
        self.muted = False
        self.barge_in_enabled = self.settings.barge_in
        self.starts: list[SpeechStart] = []
        self.segments: list[Segment] = []
        self.transcripts: list[Transcript] = []
        self.vad_ms_total = 0.0
        self.frames_seen = 0
        self._tasks: set[asyncio.Task[None]] = set()

    # -- control -------------------------------------------------------------------
    @property
    def assistant_speaking(self) -> bool:
        return bool(self._speaking())

    def set_speaking_source(self, fn: Callable[[], bool]) -> None:
        self._speaking = fn

    def mute(self) -> None:
        self.muted = True
        self.segmenter.reset()
        self.vad.reset()

    def unmute(self) -> None:
        self.muted = False

    @property
    def vad_ms_per_frame(self) -> float:
        return self.vad_ms_total / self.frames_seen if self.frames_seen else 0.0

    # -- processing ------------------------------------------------------------------
    async def run(self, source: AudioSource, cancel: CancelToken | None = None) -> None:
        async for frame in source.frames():
            if cancel is not None and cancel.cancelled:
                break
            await self.process_frame(frame)
        await self.drain()

    async def process_frame(self, frame: Frame) -> None:
        if self.muted:
            return
        t0 = time.perf_counter()
        if self.vad_in_thread:
            prob = await asyncio.to_thread(self.vad, frame.pcm)
        else:
            prob = self.vad(frame.pcm)
        self.vad_ms_total += (time.perf_counter() - t0) * 1000.0
        self.frames_seen += 1
        speaking = self.assistant_speaking
        self.segmenter.barge_in_mode = speaking and self.barge_in_enabled
        if speaking and not self.barge_in_enabled:
            return  # half-duplex: ignore the mic while the assistant talks
        run_before = self.segmenter.current
        for ev in self.segmenter.process(frame.pcm, prob, frame.t):
            if isinstance(ev, SpeechStart):
                self.starts.append(ev)
                self.bus.publish(SpeechStarted(during_playback=ev.barge_in))
                if self.on_speech_start is not None:
                    try:
                        self.on_speech_start()
                    except Exception:
                        log.exception("speech-start handler failed")
                if ev.barge_in:
                    self.bus.publish(BargeIn(latency_ms=ev.latency_ms))
                    if self.on_barge_in is not None:
                        try:
                            self.on_barge_in()
                        except Exception:
                            log.exception("barge-in handler failed")
            else:
                self._on_segment(ev, run_before)
        if self._speculating():
            self._speculate()

    def _on_segment(self, seg: Segment, run: object | None) -> None:
        self.segments.append(seg)
        self.bus.publish(SpeechEnded(duration_ms=seg.duration_ms))
        cached = self._cached_text(run)
        self._spec, self._early_ok, self._last_partial_frames = None, False, 0
        if seg.duration_ms >= self.min_utterance_ms:
            if cached is not None:
                self.reused_transcripts += 1
            task = asyncio.create_task(self._transcribe(seg, cached))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    # -- speculation: prepare while the user is still talking ----------------------------
    def _speculating(self) -> bool:
        if self.stt is None:
            return False
        if self.speculative is not None:
            return self.speculative
        return getattr(self.stt, "device", "") == "cuda"

    def _cached_text(self, run: object | None) -> str | None:
        """The pre-final transcript of ``run`` if nothing but silence was recorded after it."""
        spec = self._spec
        if run is None or spec is None or spec[0] != id(run):
            return None
        _, n_at, silence_at, text = spec
        frames = len(run.frames)  # type: ignore[attr-defined]
        gained = (frames - n_at) * self.segmenter.frame_ms
        return text if run.silence_ms + 1e-6 >= silence_at + gained else None  # type: ignore[attr-defined]

    def _speculate(self) -> None:
        run = self.segmenter.current
        if run is None:
            return
        if self._early_ok and run.silence_ms >= EARLY_END_SILENCE_MS and self._cached_text(run) is not None:
            seg = self.segmenter.end_now()
            if seg is not None:
                self.early_ends += 1
                self._on_segment(seg, run)
            return
        if self._spec_task is not None and not self._spec_task.done():
            return
        n = len(run.frames)
        fm = self.segmenter.frame_ms
        if run.silence_ms >= PREFINAL_SILENCE_MS:
            if self._cached_text(run) is None:
                self._spec_task = asyncio.create_task(self._prefinal(run, n, run.silence_ms))
        elif (
            self.on_partial is not None
            and run.silence_ms == 0
            and n * fm >= 600
            and (n - self._last_partial_frames) * fm >= PARTIAL_EVERY_MS
        ):
            self._last_partial_frames = n
            self._spec_task = asyncio.create_task(self._partial(run, n))

    async def _stt_text(self, frames: list[np.ndarray]) -> str:
        assert self.stt is not None
        pcm = np.concatenate(frames).astype(np.int16)
        tr = await self.stt.transcribe(AudioClip(pcm, self.segmenter.sample_rate), self.language)
        return tr.text.strip()

    async def _prefinal(self, run: object, n: int, silence_ms: float) -> None:
        try:
            text = await self._stt_text(run.frames[:n])  # type: ignore[attr-defined]
        except Exception as exc:
            log.debug("pre-final transcription failed: %s", exc)
            return
        if self.segmenter.current is not run:
            return  # the utterance already ended; the normal path transcribes it
        self._spec = (id(run), n, silence_ms, text)
        self._early_ok = bool(text) and self.early_end is not None and bool(self.early_end(text))

    async def _partial(self, run: object, n: int) -> None:
        try:
            text = await self._stt_text(run.frames[:n])  # type: ignore[attr-defined]
        except Exception as exc:
            log.debug("partial transcription failed: %s", exc)
            return
        if text and self.segmenter.current is run and self.on_partial is not None:
            try:
                self.on_partial(text)
            except Exception:
                log.exception("partial handler failed")

    async def drain(self) -> None:
        """Wait for pending transcriptions."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def cancel_pending(self) -> None:
        for t in list(self._tasks):
            t.cancel()
        for t in list(self._tasks):
            with contextlib.suppress(BaseException):
                await t

    async def _transcribe(self, seg: Segment, cached: str | None = None) -> None:
        if self.stt is None:
            return
        if cached is not None:
            tr = Transcript(cached, self.language, seg.duration_ms / 1000.0, 0.0)
        else:
            try:
                tr = await self.stt.transcribe(
                    AudioClip(seg.pcm.astype(np.int16), seg.sample_rate), self.language
                )
            except Exception as exc:
                log.warning("transcription failed: %s", exc)
                return
        text = tr.text.strip()
        if is_probable_hallucination(text, seg.duration_ms):
            log.debug("dropped probable hallucination: %r", text)
            return
        if self.echo_text is not None and is_probable_echo(text, self.echo_text()):
            log.debug("dropped probable echo of the assistant's speech")
            return
        self.transcripts.append(tr)
        turn = uuid.uuid4().hex[:8]
        self.bus.publish(TranscriptDelta(role="user", text=text, final=True, turn_id=turn))
        self.bus.publish(UserUtterance(text=text, source="voice", turn_id=turn))
        if self.on_utterance is not None:
            res = self.on_utterance(text, seg)
            if asyncio.iscoroutine(res):
                await res
