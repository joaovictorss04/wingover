"""The state glyph ("orb") — one distinct motion pattern per assistant state.

The orb has no timer of its own: the overlay's frame clock calls
:meth:`tick` only while an animated state is active, so an idle orb costs
nothing.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from wingover.ui.theme import DARK, Palette

STATIC_STATES = frozenset({"idle", "paused"})
ERROR_SHAKE_S = 0.6


def level_to_unit(rms: float) -> float:
    """Map raw RMS (speech is ~0.02–0.25) to a perceptual 0..1."""
    return max(0.0, min(1.0, (max(rms, 0.0) * 4.0) ** 0.6))


class OrbWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, size: int = 44) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.palette_ = DARK
        self.state = "idle"
        self._t = 0.0
        self._entered = 0.0
        self._level = 0.0  # smoothed 0..1
        self._target_level = 0.0

    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    # -- control ---------------------------------------------------------------
    def set_palette(self, palette: Palette) -> None:
        self.palette_ = palette
        self.update()

    def set_state(self, state: str, now: float) -> None:
        if state != self.state:
            self.state = state
            self._entered = now
            if state not in ("listening", "speaking"):
                self._target_level = 0.0
            self.update()

    def set_level(self, rms: float) -> None:
        self._target_level = level_to_unit(rms)

    def needs_animation(self, now: float) -> bool:
        if self.state in STATIC_STATES:
            return self._level > 0.01
        if self.state == "error":
            return now - self._entered < ERROR_SHAKE_S
        return True

    def tick(self, now: float) -> None:
        self._t = now
        self._level += (self._target_level - self._level) * 0.35
        self._target_level *= 0.92  # decay between audio events
        self.update()

    # -- painting -----------------------------------------------------------------
    def paintEvent(self, _event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        c = QPointF(w / 2, self.height() / 2)
        r = w * 0.30
        col = self.palette_.state(self.state)
        t = self._t - self._entered
        draw = getattr(self, f"_draw_{self.state}", self._draw_idle)
        if self.state == "error" and t < ERROR_SHAKE_S:
            c += QPointF(math.sin(t * 55) * 3.0 * (1 - t / ERROR_SHAKE_S), 0)
        self._halo(p, c, r, col, 0.18)
        draw(p, c, r, col, t)
        p.end()

    @staticmethod
    def _alpha(col: QColor, a: float) -> QColor:
        out = QColor(col)
        out.setAlphaF(max(0.0, min(1.0, a)))
        return out

    def _halo(self, p: QPainter, c: QPointF, r: float, col: QColor, strength: float) -> None:
        g = QRadialGradient(c, r * 1.65)
        g.setColorAt(0.0, self._alpha(col, strength))
        g.setColorAt(1.0, self._alpha(col, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r * 1.65, r * 1.65)

    def _core(self, p: QPainter, c: QPointF, r: float, col: QColor, alpha: float = 1.0) -> None:
        g = QRadialGradient(c - QPointF(r * 0.35, r * 0.4), r * 1.4)
        g.setColorAt(0.0, self._alpha(col.lighter(135), alpha))
        g.setColorAt(1.0, self._alpha(col.darker(115), alpha))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r, r)

    def _ring(self, p: QPainter, c: QPointF, r: float, col: QColor, width: float = 1.6) -> None:
        p.setPen(QPen(col, width))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, r, r)

    # one method per state ------------------------------------------------------
    def _draw_idle(self, p: QPainter, c: QPointF, r: float, col: QColor, _t: float) -> None:
        self._core(p, c, r * 0.82, col, 0.35)
        self._ring(p, c, r, self._alpha(col, 0.9), 1.5)

    def _draw_listening(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        for k in range(2):
            ph = ((t * 0.9) + k * 0.5) % 1.0
            self._ring(p, c, r * (1.0 + ph * 0.55), self._alpha(col, 0.55 * (1 - ph)), 1.3)
        self._core(p, c, r * (0.72 + 0.30 * self._level + 0.03 * math.sin(t * 4)), col)

    def _draw_speaking(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        self._core(p, c, r * (0.70 + 0.32 * self._level), col)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(3):
            ph = (t * 1.4 + k / 3) % 1.0
            rr = r * (0.95 + ph * 0.6)
            p.setPen(QPen(self._alpha(col, 0.7 * (1 - ph)), 1.4))
            p.drawArc(QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2), -35 * 16, 70 * 16)
            p.drawArc(QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2), 145 * 16, 70 * 16)

    def _draw_thinking(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        self._core(p, c, r * 0.55, col, 0.45)
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(3):
            a = t * 3.2 + k * (2 * math.pi / 3)
            pos = c + QPointF(math.cos(a) * r * 0.95, math.sin(a) * r * 0.95)
            size = r * (0.20 + 0.06 * math.sin(t * 5 + k))
            p.setBrush(self._alpha(col, 0.95))
            p.drawEllipse(pos, size, size)

    def _draw_observing(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        self._ring(p, c, r, self._alpha(col, 0.55), 1.3)
        g = QConicalGradient(c, -t * 220)
        g.setColorAt(0.0, self._alpha(col, 0.85))
        g.setColorAt(0.22, self._alpha(col, 0.0))
        g.setColorAt(1.0, self._alpha(col, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r * 0.98, r * 0.98)
        self._core(p, c, r * 0.32, col)

    def _draw_planning(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        pts = [
            c + QPointF(math.cos(a) * r * 0.9, math.sin(a) * r * 0.9)
            for a in (-math.pi / 2, math.pi / 6, 5 * math.pi / 6)
        ]
        active = int(t * 2.5) % 3
        p.setPen(QPen(self._alpha(col, 0.55), 1.4))
        path = QPainterPath(pts[0])
        for q in pts[1:] + pts[:1]:
            path.lineTo(q)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        for i, q in enumerate(pts):
            p.setBrush(self._alpha(col, 1.0 if i == active else 0.55))
            p.drawEllipse(q, r * (0.30 if i == active else 0.20), r * (0.30 if i == active else 0.20))

    def _draw_executing(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        pen = QPen(self._alpha(col, 0.9), 2.0)
        pen.setDashPattern([2.2, 2.6])
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.save()
        p.translate(c)
        p.rotate(t * 140)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0, 0), r, r)
        p.restore()
        s = r * (0.62 + 0.08 * math.sin(t * 6))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(c.x() - s / 2, c.y() - s / 2, s, s), s * 0.28, s * 0.28)

    def _draw_waiting(self, p: QPainter, c: QPointF, r: float, col: QColor, t: float) -> None:
        breath = 0.5 + 0.5 * math.sin(t * 2 * math.pi / 1.6)
        self._ring(p, c, r * (1.0 + 0.12 * breath), self._alpha(col, 0.5 + 0.5 * breath), 1.8)
        self._core(p, c, r * 0.6, col, 0.9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.palette_.surface)
        d = r * 0.12
        for dx in (-r * 0.25, 0, r * 0.25):
            p.drawEllipse(c + QPointF(dx, 0), d, d)

    def _draw_paused(self, p: QPainter, c: QPointF, r: float, col: QColor, _t: float) -> None:
        self._ring(p, c, r, self._alpha(col, 0.8), 1.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        bw, bh = r * 0.26, r * 0.9
        p.drawRoundedRect(QRectF(c.x() - r * 0.36, c.y() - bh / 2, bw, bh), 1.5, 1.5)
        p.drawRoundedRect(QRectF(c.x() + r * 0.10, c.y() - bh / 2, bw, bh), 1.5, 1.5)

    def _draw_error(self, p: QPainter, c: QPointF, r: float, col: QColor, _t: float) -> None:
        self._core(p, c, r * 0.9, col, 0.9)
        p.setPen(QPen(self.palette_.surface, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(c + QPointF(0, -r * 0.42), c + QPointF(0, r * 0.12))
        p.drawPoint(c + QPointF(0, r * 0.42))
