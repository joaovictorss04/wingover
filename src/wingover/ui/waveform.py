"""Live waveform bars driven by AudioLevel events (no timer of its own)."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from wingover.ui.orb import level_to_unit


class WaveformWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, bars: int = 28) -> None:
        super().__init__(parent)
        self._n = bars
        self._targets: deque[float] = deque([0.0] * bars, maxlen=bars)
        self._shown = [0.0] * bars
        self.color = QColor("#22D3EE")
        self.setMinimumHeight(16)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(120, 18)

    def push(self, rms: float) -> None:
        self._targets.append(level_to_unit(rms))

    def clear(self) -> None:
        self._targets.extend([0.0] * self._n)
        self._shown = [0.0] * self._n
        self.update()

    @property
    def settled(self) -> bool:
        return max(self._shown) < 0.01 and max(self._targets) < 0.01

    def tick(self) -> None:
        for i, target in enumerate(self._targets):
            self._shown[i] += (target - self._shown[i]) * 0.45
        self.update()

    def paintEvent(self, _event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        w, h = self.width(), self.height()
        gap = 2.0
        bw = max(1.5, (w - gap * (self._n - 1)) / self._n)
        for i, v in enumerate(self._shown):
            # fade the oldest bars on the left for a sense of motion
            col = QColor(self.color)
            col.setAlphaF(0.35 + 0.65 * (i + 1) / self._n)
            bh = max(2.0, v * h)
            x = i * (bw + gap)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(x, (h - bh) / 2, bw, bh), bw / 2, bw / 2)
        p.end()
