"""Sample-format conversion and band-limited resampling in pure numpy.

The resampler is a windowed-sinc polyphase interpolator (Kaiser window,
8 zero crossings per side). It is accurate enough for speech (passband flat to
~0.9 of the lower Nyquist, stopband > 60 dB) and has no SciPy dependency.
:class:`StreamResampler` keeps history between blocks so streamed audio has no
seams at block boundaries.
"""

from __future__ import annotations

from math import gcd

import numpy as np

_HALF_ZEROS = 8
_KAISER_BETA = 8.0
_CHUNK = 32768


def int16_to_float32(x: np.ndarray) -> np.ndarray:
    return (np.asarray(x, dtype=np.int16).astype(np.float32)) / 32768.0


def float32_to_int16(x: np.ndarray) -> np.ndarray:
    y = np.clip(np.asarray(x, dtype=np.float32), -1.0, 32767.0 / 32768.0)
    return np.round(y * 32768.0).astype(np.int16)


def to_mono(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x)
    if x.ndim == 2:
        return x.mean(axis=1).astype(x.dtype) if x.dtype != np.int16 else x.mean(axis=1).astype(np.int16)
    return x


class _Kernel:
    def __init__(self, src: int, dst: int) -> None:
        if src <= 0 or dst <= 0:
            raise ValueError("sample rates must be positive")
        g = gcd(src, dst)
        self.L = dst // g  # upsampling factor
        self.M = src // g  # downsampling factor
        span = max(self.L, self.M)
        self.center = _HALF_ZEROS * span
        n = np.arange(-self.center, self.center + 1, dtype=np.float64)
        cutoff = 0.5 / span  # cycles per upsampled sample (~0.95 margin below)
        h = 2 * cutoff * 0.95 * np.sinc(2 * cutoff * 0.95 * n)
        h *= np.kaiser(len(n), _KAISER_BETA)
        h *= self.L  # compensate zero-stuffing gain
        self.h = h.astype(np.float32)
        self.taps = (2 * self.center) // self.L + 1

    def compute(self, x: np.ndarray, x_start: int, n_from: int, n_to: int) -> np.ndarray:
        """Output samples ``n_from..n_to-1``; ``x[0]`` has global index ``x_start``."""
        out = np.empty(max(0, n_to - n_from), dtype=np.float32)
        if out.size == 0:
            return out
        j = np.arange(self.taps)
        for c0 in range(n_from, n_to, _CHUNK):
            c1 = min(n_to, c0 + _CHUNK)
            ns = np.arange(c0, c1, dtype=np.int64)
            t = ns * self.M
            k0 = -((self.center - t) // self.L)  # ceil((t - center) / L)
            k = k0[:, None] + j[None, :]
            hi = t[:, None] - k * self.L + self.center
            local = k - x_start
            valid = (hi >= 0) & (hi <= 2 * self.center) & (local >= 0) & (local < len(x))
            hv = np.where(valid, self.h[np.clip(hi, 0, 2 * self.center)], 0.0)
            xv = np.where(valid, x[np.clip(local, 0, max(0, len(x) - 1))] if len(x) else 0.0, 0.0)
            out[c0 - n_from : c1 - n_from] = (hv * xv).sum(axis=1)
        return out


def resample(x: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Resample a whole mono clip. Keeps the dtype (int16 or float32)."""
    x = np.asarray(x)
    if src_rate == dst_rate or x.size == 0:
        return x.copy()
    is_int = x.dtype == np.int16
    xf = int16_to_float32(x) if is_int else x.astype(np.float32)
    k = _Kernel(src_rate, dst_rate)
    n_out = int(np.ceil(len(xf) * k.L / k.M))
    y = k.compute(xf, 0, 0, n_out)
    return float32_to_int16(y) if is_int else y


class StreamResampler:
    """Stateful resampler for live blocks (adds ~8 input samples of latency)."""

    def __init__(self, src_rate: int, dst_rate: int) -> None:
        self.src_rate, self.dst_rate = src_rate, dst_rate
        self._k = _Kernel(src_rate, dst_rate) if src_rate != dst_rate else None
        self._buf = np.zeros(0, dtype=np.float32)
        self._buf_start = 0
        self._n = 0

    def process(self, block: np.ndarray) -> np.ndarray:
        block = np.asarray(block)
        is_int = block.dtype == np.int16
        if self._k is None:
            return block.copy()
        xf = int16_to_float32(block) if is_int else block.astype(np.float32)
        self._buf = np.concatenate([self._buf, xf])
        k = self._k
        total = self._buf_start + len(self._buf)
        # largest n whose kernel support ends inside the buffered input
        n_max = ((total - 1) * k.L - k.center) // k.M
        y = (
            k.compute(self._buf, self._buf_start, self._n, n_max + 1)
            if n_max >= self._n
            else np.zeros(0, np.float32)
        )
        self._n = max(self._n, n_max + 1)
        keep_from = max(self._buf_start, -((k.center - self._n * k.M) // k.L))
        drop = keep_from - self._buf_start
        if drop > 0:
            self._buf = self._buf[drop:]
            self._buf_start = keep_from
        return float32_to_int16(y) if is_int else y

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float32)
        self._buf_start = 0
        self._n = 0


def rms_peak(x: np.ndarray) -> tuple[float, float]:
    """RMS and peak of a block, normalised to 0..1."""
    if x.size == 0:
        return 0.0, 0.0
    xf = int16_to_float32(x) if x.dtype == np.int16 else x.astype(np.float32)
    return float(np.sqrt(np.mean(xf * xf))), float(np.max(np.abs(xf)))
