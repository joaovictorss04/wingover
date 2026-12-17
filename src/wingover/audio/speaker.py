"""Streaming speech output: text deltas -> sentences -> TTS -> player.

The model's streamed text is cut into sentences as soon as a boundary is
seen, so speech starts after the first sentence instead of the whole answer.
Synthesis of sentence N+1 overlaps playback of sentence N. ``interrupt()``
stops playback and drops pending sentences immediately (barge-in, stop).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import threading
import time
from collections import deque

from wingover.audio.playback import Player
from wingover.core.events import EventBus, TranscriptDelta
from wingover.providers.base import TextToSpeech

log = logging.getLogger(__name__)

_ABBREVIATIONS = {
    "sr",
    "sra",
    "srta",
    "dr",
    "dra",
    "prof",
    "profa",
    "etc",
    "ex",
    "obs",
    "pág",
    "pag",
    "nº",
    "no",
    "av",
    "tel",
    "aprox",
    "vs",
    "mr",
    "mrs",
    "ms",
    "e.g",
    "i.e",
    "fig",
    "cap",
    "vol",
}
_BOUNDARY = re.compile(r"([.!?…;:]+)(\s+|$)|\n+")
_MARKDOWN = re.compile(r"(\*\*|__|`{1,3}|^#{1,6}\s*|^\s*[-*+]\s+|\[(.*?)\]\((.*?)\))", re.MULTILINE)


def clean_for_speech(text: str) -> str:
    """Strip markdown/code symbols that TTS engines would read aloud."""

    def repl(m: re.Match[str]) -> str:
        return m.group(2) if m.group(2) is not None else ""

    t = _MARKDOWN.sub(repl, text)
    t = re.sub(r"https?://\S+", "link", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def split_sentences(buffer: str, min_chars: int = 12, final: bool = False) -> tuple[list[str], str]:
    """Split complete sentences off ``buffer``; return (sentences, remainder).

    A boundary is punctuation followed by whitespace (or end of input when
    ``final``), or a line break. Decimal numbers ("3.5"), abbreviations
    ("Sr.", "etc.") and very short fragments do not end a sentence.
    """
    sentences: list[str] = []
    start = 0
    pending = ""
    for m in _BOUNDARY.finditer(buffer):
        end = m.end()
        if m.group(1) is not None:
            if m.group(2) == "" and not final:
                continue  # punctuation at the very end: wait for more text
            word = re.findall(r"([\wºª.]+)$", buffer[start : m.start()])
            if m.group(1) == "." and word and word[-1].lower().rstrip(".") in _ABBREVIATIONS:
                continue
        piece = (pending + buffer[start:end]).strip()
        start = end
        if len(piece) < min_chars:
            pending = piece + " " if piece else ""
            continue
        pending = ""
        sentences.append(piece)
    remainder = (pending + buffer[start:]).lstrip() if (pending or start < len(buffer)) else ""
    if final:
        if remainder.strip():
            if sentences and len(remainder.strip()) < min_chars:
                sentences[-1] = f"{sentences[-1]} {remainder.strip()}"
            else:
                sentences.append(remainder.strip())
        remainder = ""
    return sentences, remainder


class Speaker:
    def __init__(
        self,
        tts: TextToSpeech,
        player: Player,
        bus: EventBus | None = None,
        voice: str | None = None,
        language: str = "pt-BR",
        min_chars: int = 12,
    ) -> None:
        self.tts = tts
        self.player = player
        self.bus = bus
        self.voice = voice
        self.language = language
        self.min_chars = min_chars
        self._buffer = ""
        self._queue: asyncio.Queue[tuple[int, str] | None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._worker: asyncio.Task[None] | None = None
        self._generation = 0
        self._pending = 0
        self._spoken: list[str] = []
        self._lock = threading.Lock()
        self.turn_id = ""
        self.first_audio_ms: float | None = None
        self._t_first_text: float | None = None
        self._recent: deque[tuple[float, str]] = deque(maxlen=24)
        self.synth_ms: list[float] = []

    # -- lifecycle ---------------------------------------------------------------------
    async def start(self) -> None:
        if self._worker is None:
            self._loop = asyncio.get_running_loop()
            self._queue = asyncio.Queue()
            self._worker = asyncio.create_task(self._run(), name="speaker")

    async def close(self) -> None:
        self.interrupt()
        if self._worker is not None:
            self._worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker
            self._worker = None

    @property
    def is_speaking(self) -> bool:
        return self._pending > 0 or self.player.is_playing

    # -- feeding (thread-safe) ------------------------------------------------------------
    def _off_loop(self) -> bool:
        if self._loop is None:
            return False
        try:
            return asyncio.get_running_loop() is not self._loop
        except RuntimeError:
            return True

    def feed(self, delta: str, turn_id: str = "") -> None:
        """Add streamed text. Safe to call from any thread."""
        if self._off_loop():
            self._loop.call_soon_threadsafe(self._feed, delta, turn_id)  # type: ignore[union-attr]
        else:
            self._feed(delta, turn_id)

    def flush(self) -> None:
        """Speak whatever is buffered (end of the model's response)."""
        if self._off_loop():
            self._loop.call_soon_threadsafe(self._flush)  # type: ignore[union-attr]
        else:
            self._flush()

    async def say(self, text: str, turn_id: str = "") -> None:
        await self.start()
        self._feed(text, turn_id)
        self._flush()
        await self.wait_done()

    async def wait_done(self, poll: float = 0.02) -> None:
        while self.is_speaking:
            await asyncio.sleep(poll)

    def recent_text(self, within_s: float = 15.0) -> str:
        """What the assistant queued for speech in the last ``within_s`` seconds (for echo filtering)."""
        cutoff = time.monotonic() - within_s
        with self._lock:
            return " ".join(t for ts, t in self._recent if ts >= cutoff)

    def interrupt(self) -> None:
        """Stop speaking now: drop queued sentences and flush the player."""
        with self._lock:
            self._generation += 1
            self._buffer = ""
            self._pending = 0
        if self._queue is not None:
            while not self._queue.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._queue.get_nowait()
        self.player.interrupt()

    # -- internals ---------------------------------------------------------------------
    def _feed(self, delta: str, turn_id: str) -> None:
        if turn_id:
            self.turn_id = turn_id
        if self._t_first_text is None and delta.strip():
            self._t_first_text = time.perf_counter()
            self.first_audio_ms = None
        self._buffer += delta
        sentences, self._buffer = split_sentences(self._buffer, self.min_chars)
        for s in sentences:
            self._enqueue(s)

    def _flush(self) -> None:
        sentences, self._buffer = split_sentences(self._buffer, self.min_chars, final=True)
        for s in sentences:
            self._enqueue(s)
        if self._queue is not None:
            self._queue.put_nowait((self._generation, ""))  # end-of-response marker

    def _enqueue(self, sentence: str) -> None:
        text = clean_for_speech(sentence)
        if not text or self._queue is None:
            return
        with self._lock:
            self._pending += 1
            self._recent.append((time.monotonic(), text))
        self._queue.put_nowait((self._generation, text))

    async def _run(self) -> None:
        assert self._queue is not None
        while True:
            item = await self._queue.get()
            if item is None:
                return
            gen, text = item
            if gen != self._generation:
                continue
            if not text:  # end of response
                if self.bus is not None and self._spoken:
                    self.bus.publish(
                        TranscriptDelta(role="assistant", text="", final=True, turn_id=self.turn_id)
                    )
                self._spoken.clear()
                self._t_first_text = None
                continue
            try:
                t0 = time.perf_counter()
                clip = await self.tts.synthesize(text, voice=self.voice, language=self.language)
                self.synth_ms.append((time.perf_counter() - t0) * 1000.0)
            except Exception as exc:
                log.warning("TTS failed: %s", exc)
                with self._lock:
                    self._pending = max(0, self._pending - 1)
                continue
            if gen != self._generation:
                continue
            self.player.play(clip)
            if self.first_audio_ms is None and self._t_first_text is not None:
                self.first_audio_ms = (time.perf_counter() - self._t_first_text) * 1000.0
            with self._lock:
                self._pending = max(0, self._pending - 1)
            self._spoken.append(text)
            if self.bus is not None:
                self.bus.publish(TranscriptDelta(role="assistant", text=text + " ", turn_id=self.turn_id))
