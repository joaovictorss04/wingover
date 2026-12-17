"""Voice activity detection and speech segmentation.

* :class:`SileroVad` runs the Silero VAD v6 ONNX model (MIT) with
  onnxruntime, mirroring the official ``OnnxWrapper``: 512-sample windows at
  16 kHz, a 64-sample context prepended to every window, and a ``(2, 1, 128)``
  recurrent state.
* :class:`EnergyVad` is a dependency-free fallback with an adaptive noise floor.
* :class:`Segmenter` turns per-frame probabilities into speech segments with
  hysteresis, pre-roll padding and a stricter *barge-in* mode used while the
  assistant itself is talking.
"""

from __future__ import annotations

import logging
import math
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from wingover.audio.resample import int16_to_float32
from wingover.core.config import VadSettings, data_dir

log = logging.getLogger(__name__)

SILERO_FILENAME = "silero_vad.onnx"


def default_model_dir() -> Path:
    return data_dir() / "models"


class Vad(ABC):
    sample_rate: int = 16000
    frame_samples: int = 512

    @abstractmethod
    def __call__(self, frame: np.ndarray) -> float:
        """Speech probability (0..1) of one int16 frame of ``frame_samples``."""

    def reset(self) -> None:
        return None


class EnergyVad(Vad):
    """Log-energy detector with a slowly adapting noise floor."""

    def __init__(self, sample_rate: int = 16000, frame_samples: int = 512, margin_db: float = 12.0) -> None:
        self.sample_rate, self.frame_samples = sample_rate, frame_samples
        self.margin_db = margin_db
        self.floor_db = -60.0

    def __call__(self, frame: np.ndarray) -> float:
        x = int16_to_float32(frame)
        db = 10.0 * math.log10(float(np.mean(x * x)) + 1e-10)
        prob = 1.0 / (1.0 + math.exp(-(db - self.floor_db - self.margin_db) / 2.0))
        # adapt quickly downwards, slowly upwards and only on non-speech
        if db < self.floor_db:
            self.floor_db = 0.7 * self.floor_db + 0.3 * db
        elif prob < 0.5:
            self.floor_db = 0.995 * self.floor_db + 0.005 * db
        return prob

    def reset(self) -> None:
        self.floor_db = -60.0


class SileroVad(Vad):
    def __init__(
        self, model_path: str | Path | None = None, sample_rate: int = 16000, threads: int = 1
    ) -> None:
        import onnxruntime as ort

        if sample_rate not in (8000, 16000):
            raise ValueError("Silero VAD supports 8000 or 16000 Hz")
        path = Path(model_path) if model_path else default_model_dir() / SILERO_FILENAME
        if not path.exists():
            raise FileNotFoundError(
                f"Silero VAD model not found ({path.name}); run `python scripts/fetch_models.py`"
            )
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = threads
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.sample_rate = sample_rate
        self.frame_samples = 512 if sample_rate == 16000 else 256
        self.context_size = 64 if sample_rate == 16000 else 32
        self._sr = np.array(sample_rate, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, self.context_size), dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        x = int16_to_float32(frame) if frame.dtype == np.int16 else frame.astype(np.float32)
        if x.shape[-1] != self.frame_samples:
            raise ValueError(f"Silero VAD needs {self.frame_samples} samples per frame, got {x.shape[-1]}")
        x = np.concatenate([self._context, x.reshape(1, -1)], axis=1)
        out, state = self.session.run(None, {"input": x, "state": self._state, "sr": self._sr})
        self._state = state
        self._context = x[:, -self.context_size :]
        return float(out[0][0])


def create_vad(settings: VadSettings, sample_rate: int = 16000, model_path: str | Path | None = None) -> Vad:
    if settings.engine == "silero":
        try:
            return SileroVad(model_path, sample_rate)
        except (FileNotFoundError, ImportError) as exc:
            log.warning("Silero VAD unavailable (%s); falling back to the energy VAD", exc)
    return EnergyVad(sample_rate, 512 if sample_rate == 16000 else 256)


# --- segmentation -------------------------------------------------------------


@dataclass
class SpeechStart:
    onset_t: float  # stream time of the first speech frame
    detect_t: float  # stream time at which the start was confirmed (end of that frame)
    barge_in: bool

    @property
    def latency_ms(self) -> float:
        return (self.detect_t - self.onset_t) * 1000.0


@dataclass
class Segment:
    pcm: np.ndarray
    start_t: float
    end_t: float
    sample_rate: int
    barge_in: bool = False
    forced: bool = False  # ended by the max-length guard

    @property
    def duration_ms(self) -> int:
        return int(len(self.pcm) * 1000 / self.sample_rate)


@dataclass
class _Run:
    frames: list[np.ndarray] = field(default_factory=list)
    start_t: float = 0.0
    silence_ms: float = 0.0


class Segmenter:
    """Hysteresis segmenter.

    A segment starts after ``min_speech_ms`` of frames above ``threshold``
    (brief dips below the negative threshold reset the count) and ends after
    ``min_silence_ms`` below ``threshold - 0.15``. ``speech_pad_ms`` of audio
    is kept before the onset and after the last speech frame.
    """

    def __init__(
        self,
        settings: VadSettings,
        sample_rate: int = 16000,
        frame_samples: int = 512,
        max_segment_s: float = 30.0,
    ) -> None:
        self.s = settings
        self.sample_rate = sample_rate
        self.frame_samples = frame_samples
        self.frame_ms = frame_samples * 1000.0 / sample_rate
        self.max_segment_s = max_segment_s
        self.barge_in_mode = False
        pad_frames = max(1, math.ceil(settings.speech_pad_ms / self.frame_ms))
        self._preroll: deque[tuple[np.ndarray, float]] = deque(maxlen=pad_frames)
        self._candidate: list[tuple[np.ndarray, float]] = []
        self._run: _Run | None = None
        self._run_barge = False

    @property
    def in_speech(self) -> bool:
        return self._run is not None

    def _thresholds(self) -> tuple[float, float]:
        if self.barge_in_mode:
            return self.s.barge_in_threshold, float(self.s.barge_in_min_speech_ms)
        return self.s.threshold, float(self.s.min_speech_ms)

    def reset(self) -> None:
        self._preroll.clear()
        self._candidate.clear()
        self._run = None

    def process(self, frame: np.ndarray, prob: float, t: float) -> list[SpeechStart | Segment]:
        events: list[SpeechStart | Segment] = []
        threshold, min_speech_ms = self._thresholds()
        neg = max(0.01, threshold - 0.15)
        frame_end = t + self.frame_ms / 1000.0

        if self._run is None:
            if prob >= threshold:
                self._candidate.append((frame, t))
                if len(self._candidate) * self.frame_ms >= min_speech_ms:
                    onset = self._candidate[0][1]
                    pre = [f for f, _ in self._preroll]
                    pre_t = self._preroll[0][1] if self._preroll else onset
                    self._run = _Run(frames=pre + [f for f, _ in self._candidate], start_t=pre_t)
                    self._run_barge = self.barge_in_mode
                    self._candidate.clear()
                    self._preroll.clear()
                    events.append(SpeechStart(onset_t=onset, detect_t=frame_end, barge_in=self.barge_in_mode))
            elif prob < neg or not self._candidate:
                # not speech: candidate frames fall back into the pre-roll
                for item in self._candidate:
                    self._preroll.append(item)
                self._candidate.clear()
                self._preroll.append((frame, t))
            else:  # between neg and threshold: keep the candidate alive
                self._candidate.append((frame, t))
            return events

        run = self._run
        run.frames.append(frame)
        if prob < neg:
            run.silence_ms += self.frame_ms
        elif prob >= threshold:
            run.silence_ms = 0.0
        forced = (len(run.frames) * self.frame_samples) / self.sample_rate >= self.max_segment_s
        if run.silence_ms >= self.s.min_silence_ms or forced:
            events.append(self._close(run, forced))
        return events

    def _close(self, run: _Run, forced: bool = False) -> Segment:
        keep_tail = run.silence_ms - self.s.speech_pad_ms
        drop = int(max(0.0, keep_tail) // self.frame_ms) if not forced else 0
        frames = run.frames[: len(run.frames) - drop] if drop else run.frames
        pcm = np.concatenate(frames) if frames else np.zeros(0, np.int16)
        self._run = None
        return Segment(
            pcm=pcm,
            start_t=run.start_t,
            end_t=run.start_t + len(pcm) / self.sample_rate,
            sample_rate=self.sample_rate,
            barge_in=self._run_barge,
            forced=forced,
        )

    def end_now(self) -> Segment | None:
        """Close the current segment early (the caller already knows the sentence is complete)."""
        return self._close(self._run) if self._run is not None else None

    @property
    def current(self) -> _Run | None:
        """The segment being recorded, if any (frames so far and trailing silence)."""
        return self._run
