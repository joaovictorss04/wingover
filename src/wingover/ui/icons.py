"""Icons drawn with QPainterPath (no external icon packs)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

Draw = Callable[[QPainter, QColor], None]


def _pen(color: QColor, w: float = 1.7) -> QPen:
    p = QPen(color, w)
    p.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return p


# All drawers use a 24x24 design grid.
def _mic(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawRoundedRect(QRectF(9, 3.5, 6, 11), 3, 3)
    path = QPainterPath()
    path.moveTo(5.5, 11)
    path.cubicTo(5.5, 19, 18.5, 19, 18.5, 11)
    p.drawPath(path)
    p.drawLine(QPointF(12, 17.5), QPointF(12, 20.5))


def _mic_off(p: QPainter, c: QColor) -> None:
    _mic(p, c)
    p.setPen(_pen(c, 1.9))
    p.drawLine(QPointF(4.5, 4), QPointF(19.5, 20))


def _pause(p: QPainter, c: QColor) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(7, 5.5, 3.4, 13), 1.4, 1.4)
    p.drawRoundedRect(QRectF(13.6, 5.5, 3.4, 13), 1.4, 1.4)


def _play(p: QPainter, c: QColor) -> None:
    path = QPainterPath()
    path.moveTo(8.5, 5.5)
    path.lineTo(18.5, 12)
    path.lineTo(8.5, 18.5)
    path.closeSubpath()
    p.setPen(_pen(c, 1.4))
    p.setBrush(c)
    p.drawPath(path)


def _stop(p: QPainter, c: QColor) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(6.5, 6.5, 11, 11), 2.6, 2.6)


def _chevron_down(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.9))
    path = QPainterPath()
    path.moveTo(7, 10)
    path.lineTo(12, 15)
    path.lineTo(17, 10)
    p.drawPath(path)


def _chevron_up(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.9))
    path = QPainterPath()
    path.moveTo(7, 14)
    path.lineTo(12, 9)
    path.lineTo(17, 14)
    p.drawPath(path)


def _settings(p: QPainter, c: QColor) -> None:
    # Three slider lines: calmer than a gear at small sizes.
    p.setPen(_pen(c))
    for y, x in ((7, 15), (12, 8.5), (17, 13)):
        p.drawLine(QPointF(4.5, y), QPointF(19.5, y))
        p.setBrush(QBrush(c))
        p.drawEllipse(QPointF(x, y), 2.1, 2.1)
        p.setBrush(Qt.BrushStyle.NoBrush)


def _send(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.8))
    path = QPainterPath()
    path.moveTo(12, 19)
    path.lineTo(12, 5.5)
    path.moveTo(6.5, 11)
    path.lineTo(12, 5.5)
    path.lineTo(17.5, 11)
    p.drawPath(path)


def logo_path(size: float = 24.0) -> QPainterPath:
    """The Wingover mark: a rising arc that rolls over (a 'wingover') plus a focus dot."""
    s = size / 64.0
    path = QPainterPath()
    path.moveTo(8 * s, 46 * s)
    path.cubicTo(18 * s, 18 * s, 44 * s, 8 * s, 56 * s, 22 * s)
    path.cubicTo(46 * s, 16 * s, 28 * s, 22 * s, 18 * s, 48 * s)
    path.closeSubpath()
    return path


def _logo(p: QPainter, c: QColor) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(logo_path(24))
    p.drawEllipse(QPointF(44 * 24 / 64, 42 * 24 / 64), 4.2 * 24 / 64, 4.2 * 24 / 64)


DRAWERS: dict[str, Draw] = {
    "mic": _mic,
    "mic_off": _mic_off,
    "pause": _pause,
    "play": _play,
    "stop": _stop,
    "expand": _chevron_down,
    "collapse": _chevron_up,
    "settings": _settings,
    "send": _send,
    "logo": _logo,
}


def pixmap(name: str, color: QColor, size: int = 16, dpr: float = 2.0) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24.0, size / 24.0)
    DRAWERS[name](p, color)
    p.end()
    return pm


def icon(name: str, color: QColor, size: int = 16) -> QIcon:
    return QIcon(pixmap(name, color, size))


def app_icon(color: QColor, background: QColor | None = None, size: int = 32) -> QIcon:
    """Tray/window icon: the logo on a rounded tile tinted with ``color``."""
    ic = QIcon()
    for px in (16, 20, 24, 32, 48, 64):
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(background or QColor("#12141B"))
        p.drawRoundedRect(QRectF(0, 0, px, px), px * 0.24, px * 0.24)
        p.scale(px / 24.0, px / 24.0)
        p.translate(1.2, 0.6)
        p.scale(0.9, 0.9)
        _logo(p, color)
        p.end()
        ic.addPixmap(pm)
    return ic
