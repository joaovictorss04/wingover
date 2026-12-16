"""Interruptible audio playback.

The PortAudio callback pulls from an in-memory queue. :meth:`Player.interrupt`
empties the queue under a lock, so the very next callback (one block, 10 ms by
default) outputs silence. The measured interrupt latency is the time until that
callback plus the stream's reported output latency.
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections import deque

import numpy as np
import sounddevice as sd

from wingover.audio.devices import resolve_device
from wingover.audio.resample import int16_to_float32, resample
from wingover.core.cancellation import Cancelled, CancelToken
from wingover.core.events import AudioLevel, EventBus
from wingover.providers.base import AudioClip

log = logging.getLogger(__name__)


class Player:
    def __init__(
        self,
        device: str | int | None = None,
        bus: EventBus | None = None,
        volume: float = 1.0,
        block_ms: int = 10,
        level_hz: float = 20.0,
    ) -> None:
        self.device_spec = device
        self.bus = bus
        self.volume = float(volume)
        self.block_ms = block_ms
        self.level_hz = level_hz
        self.sample_rate = 0
        self.channels = 1
        self.device_name = ""
        self._stream: sd.OutputStream | None = None
        self._lock = threading.Lock()
        self._chunks: deque[np.ndarray] = deque()
        self._pos = 0
        self._idle = threading.Event()
        self._idle.set()
        self._played = 0
        self._interrupt_t: float | None = None
        self.last_interrupt_ms: float | None = None
        self._last_level = 0.0

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        if self._stream is not None:
            return
        dev = resolve_device(self.device_spec, "output")
        self.device_name = dev.label
        self.sample_rate = int(dev.default_samplerate)
        extra = sd.WasapiSettings(auto_convert=True) if dev.is_wasapi else None
        blocksize = max(64, int(self.sample_rate * self.block_ms / 1000))
        for channels in (1, 2):
            try:
                self._stream = sd.OutputStream(
                    device=dev.index,
                    samplerate=self.sample_rate,
                    channels=channels,
                    dtype="float32",
                    blocksize=blocksize,
                    latency="low",
                    extra_settings=extra,
                    callback=self._callback,
                )
                self.channels = channels
                break
            except sd.PortAudioError as exc:
                log.info("output open failed with %d channel(s): %s", channels, exc)
        if self._stream is None:
            raise RuntimeError(f"cannot open output device {dev.label}")
        self._stream.start()

    def close(self) -> None:
        s, self._stream = self._stream, None
        if s is not None:
            with contextlib.suppress(Exception):
                s.stop()
                s.close()
        with self._lock:
            self._chunks.clear()
            self._pos = 0
        self._idle.set()

    @property
    def output_latency_ms(self) -> float:
        if self._stream is None:
            return 0.0
        lat = self._stream.latency
        return float(lat if isinstance(lat, float) else lat[1]) * 1000.0

    # -- control -------------------------------------------------------------
    def play(self, clip: AudioClip) -> None:
        """Queue a clip (non-blocking). Starts the stream on first use."""
        self.start()
        data = clip.pcm
        if clip.sample_rate != self.sample_rate:
            data = resample(data, clip.sample_rate, self.sample_rate)
        f = int16_to_float32(data) if data.dtype == np.int16 else data.astype(np.float32)
        if f.size == 0:
            return
        with self._lock:
            if not self._chunks:
                self._played = 0 if self._idle.is_set() else self._played
            self._chunks.append(f)
            self._idle.clear()

    def interrupt(self) -> None:
        """Drop everything queued; silence starts at the next callback."""
        with self._lock:
            had_audio = bool(self._chunks)
            self._chunks.clear()
            self._pos = 0
            if had_audio:
                self._interrupt_t = time.perf_counter()
        self._idle.set()

    @property
    def is_playing(self) -> bool:
        return not self._idle.is_set()

    @property
    def played_ms(self) -> int:
        """Milliseconds played since the current playback run started."""
        return int(self._played * 1000 / self.sample_rate) if self.sample_rate else 0

    def reset_played(self) -> None:
        self._played = 0

    def wait_done(self, cancel: CancelToken | None = None, timeout: float | None = None) -> bool:
        """Block until the queue drains. Returns False on timeout."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while not self._idle.wait(0.02):
            if cancel is not None and cancel.cancelled:
                self.interrupt()
                raise Cancelled(cancel.reason)
            if deadline is not None and time.monotonic() > deadline:
                return False
        return True

    # -- PortAudio thread -------------------------------------------------------
    def _callback(
        self, outdata: np.ndarray, frames: int, time_info: object, status: sd.CallbackFlags
    ) -> None:
        buf = np.zeros(frames, dtype=np.float32)
        filled = 0
        with self._lock:
            while filled < frames and self._chunks:
                chunk = self._chunks[0]
                take = min(frames - filled, len(chunk) - self._pos)
                buf[filled : filled + take] = chunk[self._pos : self._pos + take]
                filled += take
                self._pos += take
                if self._pos >= len(chunk):
                    self._chunks.popleft()
                    self._pos = 0
            empty = not self._chunks
            it = self._interrupt_t
            if it is not None:
                self._interrupt_t = None
        if it is not None:
            self.last_interrupt_ms = (time.perf_counter() - it) * 1000.0 + self.output_latency_ms
        self._played += filled
        if self.volume != 1.0:
            buf *= self.volume
        outdata[:] = buf[:, None] if self.channels == 1 else np.repeat(buf[:, None], self.channels, axis=1)
        if empty and filled < frames:
            self._idle.set()
        if self.bus is not None:
            now = time.monotonic()
            if now - self._last_level >= 1.0 / self.level_hz:
                self._last_level = now
                rms = float(np.sqrt(np.mean(buf * buf))) if filled else 0.0
                self.bus.publish(
                    AudioLevel(source="speaker", rms=min(1.0, rms * 4), peak=float(np.abs(buf).max()))
                )
