"""Audio sources: the live microphone and a file/array source for tests.

Both yield :class:`Frame` objects of ``frame_samples`` int16 mono samples at
``sample_rate``. Frame timestamps come from the sample count (not the wall
clock) so latency measurements are reproducible.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import queue
import threading
import time
import wave
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import sounddevice as sd

from wingover.audio.devices import resolve_device
from wingover.audio.resample import StreamResampler, resample, rms_peak
from wingover.core.config import AudioSettings
from wingover.core.events import AudioLevel, EventBus

log = logging.getLogger(__name__)


@dataclass
class Frame:
    pcm: np.ndarray  # int16 mono, frame_samples long
    t: float  # stream time (s) of the first sample
    index: int
    wall: float = 0.0  # time.monotonic() when the frame became available


class AudioSource(Protocol):
    sample_rate: int
    frame_samples: int

    def frames(self) -> AsyncIterator[Frame]: ...


class _Framer:
    """Re-chunks arbitrary blocks into fixed-size frames."""

    def __init__(self, frame_samples: int) -> None:
        self.n = frame_samples
        self._pending = np.zeros(0, dtype=np.int16)

    def push(self, block: np.ndarray) -> list[np.ndarray]:
        self._pending = np.concatenate([self._pending, block.astype(np.int16, copy=False)])
        out = []
        while len(self._pending) >= self.n:
            out.append(self._pending[: self.n].copy())
            self._pending = self._pending[self.n :]
        return out


class MicStream:
    """Live microphone via PortAudio (WASAPI shared mode when available).

    Tries to open the device directly at ``sample_rate`` (WASAPI auto-convert);
    if the driver refuses, opens it at its native rate and resamples here.
    """

    def __init__(
        self,
        settings: AudioSettings | None = None,
        bus: EventBus | None = None,
        device: str | int | None = None,
        max_queue: int = 400,
        level_hz: float = 20.0,
    ) -> None:
        self.settings = settings or AudioSettings()
        self.sample_rate = self.settings.sample_rate
        self.frame_samples = int(self.sample_rate * self.settings.frame_ms / 1000)
        self.bus = bus
        self.device_spec = device if device is not None else self.settings.input_device
        self._q: queue.Queue[Frame] = queue.Queue(maxsize=max_queue)
        self._stream: sd.InputStream | None = None
        self._framer = _Framer(self.frame_samples)
        self._resampler: StreamResampler | None = None
        self._count = 0
        self._level_every = max(1, int(self.sample_rate / self.frame_samples / level_hz))
        self._loop: asyncio.AbstractEventLoop | None = None
        self._aq: asyncio.Queue[Frame | None] | None = None
        self.dropped = 0
        self.device_name = ""
        self.native_rate = self.sample_rate
        self._lock = threading.Lock()

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        if self._stream is not None:
            return
        dev = resolve_device(self.device_spec, "input")
        self.device_name = dev.label
        extra = sd.WasapiSettings(auto_convert=True) if dev.is_wasapi else None
        try:
            self._stream = sd.InputStream(
                device=dev.index,
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
                blocksize=self.frame_samples,
                latency="low",
                extra_settings=extra,
                callback=self._callback,
            )
            self.native_rate = self.sample_rate
        except sd.PortAudioError as exc:
            log.info("mic does not accept %d Hz (%s); resampling from native rate", self.sample_rate, exc)
            self.native_rate = int(dev.default_samplerate)
            self._resampler = StreamResampler(self.native_rate, self.sample_rate)
            self._stream = sd.InputStream(
                device=dev.index,
                samplerate=self.native_rate,
                channels=1,
                dtype="int16",
                blocksize=int(self.native_rate * self.settings.frame_ms / 1000),
                latency="low",
                callback=self._callback,
            )
        self._stream.start()

    def stop(self) -> None:
        s, self._stream = self._stream, None
        if s is not None:
            with contextlib.suppress(Exception):
                s.stop()
                s.close()
        if self._loop is not None and self._aq is not None:
            with contextlib.suppress(RuntimeError):
                self._loop.call_soon_threadsafe(self._aq.put_nowait, None)

    def __enter__(self) -> MicStream:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    @property
    def active(self) -> bool:
        return self._stream is not None

    # -- PortAudio thread ------------------------------------------------------
    def _callback(self, indata: np.ndarray, frames: int, time_info: object, status: sd.CallbackFlags) -> None:
        block = indata[:, 0].copy()
        if self._resampler is not None:
            block = self._resampler.process(block)
        now = time.monotonic()
        for pcm in self._framer.push(block):
            f = Frame(
                pcm=pcm, t=self._count / self.sample_rate, index=self._count // self.frame_samples, wall=now
            )
            self._count += len(pcm)
            self._deliver(f)
            if self.bus is not None and f.index % self._level_every == 0:
                rms, peak = rms_peak(pcm)
                self.bus.publish(AudioLevel(source="mic", rms=min(1.0, rms * 4), peak=peak))

    def _deliver(self, f: Frame) -> None:
        loop, aq = self._loop, self._aq
        if loop is not None and aq is not None:
            with contextlib.suppress(RuntimeError):  # loop already closed
                loop.call_soon_threadsafe(self._put_async, f)
            return
        try:
            self._q.put_nowait(f)
        except queue.Full:
            self.dropped += 1
            with contextlib.suppress(queue.Empty):
                self._q.get_nowait()
            self._q.put_nowait(f)

    def _put_async(self, f: Frame) -> None:
        aq = self._aq
        if aq is None:
            return
        if aq.full():
            self.dropped += 1
            with contextlib.suppress(asyncio.QueueEmpty):
                aq.get_nowait()
        aq.put_nowait(f)

    # -- consumers ---------------------------------------------------------------
    def read(self, timeout: float | None = None) -> Frame | None:
        """Blocking read for worker threads."""
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return None

    async def frames(self) -> AsyncIterator[Frame]:
        self._loop = asyncio.get_running_loop()
        self._aq = asyncio.Queue(maxsize=400)
        self.start()
        try:
            while True:
                f = await self._aq.get()
                if f is None:
                    return
                yield f
        finally:
            self._loop, self._aq = None, None


def load_wav(path_or_bytes: str | Path | bytes) -> tuple[np.ndarray, int]:
    """Read a PCM16 WAV (mono or stereo) into int16 mono."""
    src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes | bytearray) else str(path_or_bytes)
    with wave.open(src, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("only 16-bit PCM WAV is supported")
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        ch = w.getnchannels()
        rate = w.getframerate()
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1).astype(np.int16)
    return data.copy(), rate


class FileSource:
    """Frames from a WAV file or an int16 array (tests, offline evaluation)."""

    def __init__(
        self,
        audio: np.ndarray | str | Path | bytes,
        sample_rate: int = 16000,
        frame_ms: int = 32,
        source_rate: int | None = None,
        realtime: bool = False,
    ) -> None:
        if isinstance(audio, np.ndarray):
            pcm, rate = audio.astype(np.int16, copy=False), source_rate or sample_rate
        else:
            pcm, rate = load_wav(audio)
        self.sample_rate = sample_rate
        self.frame_samples = int(sample_rate * frame_ms / 1000)
        self.pcm = resample(pcm, rate, sample_rate) if rate != sample_rate else pcm
        self.realtime = realtime

    def frames_sync(self) -> Iterator[Frame]:
        n = self.frame_samples
        total = len(self.pcm) - len(self.pcm) % n
        for i, start in enumerate(range(0, total, n)):
            yield Frame(
                pcm=self.pcm[start : start + n], t=start / self.sample_rate, index=i, wall=time.monotonic()
            )

    async def frames(self) -> AsyncIterator[Frame]:
        period = self.frame_samples / self.sample_rate
        t0 = time.monotonic()
        for f in self.frames_sync():
            if self.realtime:
                delay = t0 + f.t + period - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
            else:
                await asyncio.sleep(0)
            f.wall = time.monotonic()
            yield f
