"""Cheap visual change detection (used for action verification and adaptive capture)."""

from __future__ import annotations

import numpy as np
from PIL import Image

THUMB_SIZE = (96, 60)


def thumb(image: Image.Image) -> bytes:
    """Tiny grayscale thumbnail used as a visual fingerprint."""
    return image.convert("L").resize(THUMB_SIZE, Image.Resampling.BILINEAR).tobytes()


def thumb_difference(a: bytes, b: bytes, level: int = 14) -> float:
    """Fraction of thumbnail pixels whose brightness changed by more than ``level``."""
    if not a or not b or len(a) != len(b):
        return 1.0
    x = np.frombuffer(a, dtype=np.uint8).astype(np.int16)
    y = np.frombuffer(b, dtype=np.uint8).astype(np.int16)
    return float(np.mean(np.abs(x - y) > level))


class ChangeGate:
    """Decides when a new frame is worth sending (adaptive capture).

    A frame passes when it differs from the last *sent* frame by more than
    ``threshold`` or when ``max_interval_s`` elapsed (keep-alive).
    """

    def __init__(self, threshold: float = 0.01, max_interval_s: float = 5.0) -> None:
        self.threshold = threshold
        self.max_interval_s = max_interval_s
        self._last: bytes = b""
        self._last_t = 0.0

    def should_send(self, fingerprint: bytes, now: float) -> bool:
        if not self._last:
            return True
        if now - self._last_t >= self.max_interval_s:
            return True
        return thumb_difference(self._last, fingerprint) > self.threshold

    def mark_sent(self, fingerprint: bytes, now: float) -> None:
        self._last, self._last_t = fingerprint, now
