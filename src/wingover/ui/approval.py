"""Approval card shown while an action waits for the user's decision."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from wingover.ui import theme
from wingover.ui.i18n import I18n


@dataclass
class PendingApproval:
    request_id: str
    tool: str
    summary: str
    risk: str
    reasons: list[str]


class RiskBadge(QLabel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFont(theme.font(7.5, QFont.Weight.DemiBold))
        self.setContentsMargins(8, 2, 8, 2)

    def set_risk(self, color: QColor, label: str) -> None:
        self.setText(label.upper())
        bg = QColor(color)
        bg.setAlphaF(0.18)
        self.setStyleSheet(f"color:{theme.rgba(color)}; background:{theme.rgba(bg)}; border-radius:8px;")


class ApprovalCard(QWidget):
    decided = Signal(str, bool)  # request_id, approved

    def __init__(self, i18n: I18n, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tr = i18n
        self._palette = theme.DARK
        self._queue: list[PendingApproval] = []
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.title = QLabel()
        self.title.setFont(theme.font(9.5, QFont.Weight.DemiBold))
        self.badge = RiskBadge()
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.badge)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setFont(theme.font(9.5))
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.reasons = QLabel()
        self.reasons.setWordWrap(True)
        self.reasons.setFont(theme.font(8.5))

        self.deny_btn = QPushButton()
        self.approve_btn = QPushButton()
        for b in (self.deny_btn, self.approve_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(theme.font(9, QFont.Weight.DemiBold))
            b.setMinimumHeight(30)
        self.deny_btn.clicked.connect(lambda: self._decide(False))
        self.approve_btn.clicked.connect(lambda: self._decide(True))
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addStretch(1)
        btns.addWidget(self.deny_btn)
        btns.addWidget(self.approve_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)
        lay.addLayout(head)
        lay.addWidget(self.summary)
        lay.addWidget(self.reasons)
        lay.addSpacing(2)
        lay.addLayout(btns)
        self.retranslate()
        self.hide()

    # -- public -------------------------------------------------------------------
    @property
    def current(self) -> PendingApproval | None:
        return self._queue[0] if self._queue else None

    def add(self, item: PendingApproval) -> None:
        self._queue.append(item)
        if len(self._queue) == 1:
            self._show_current()

    def remove(self, request_id: str) -> None:
        was_current = self.current is not None and self.current.request_id == request_id
        self._queue = [q for q in self._queue if q.request_id != request_id]
        if was_current:
            self._show_current()

    def clear(self) -> None:
        self._queue.clear()
        self._show_current()

    def set_palette(self, palette: theme.Palette) -> None:
        self._palette = palette
        p = palette
        self.title.setStyleSheet(f"color:{theme.rgba(p.text)}")
        self.summary.setStyleSheet(f"color:{theme.rgba(p.text)}")
        self.reasons.setStyleSheet(f"color:{theme.rgba(p.text_dim)}")
        self.deny_btn.setStyleSheet(
            f"QPushButton{{color:{theme.rgba(p.text)};background:{theme.rgba(p.hover)};border:1px solid "
            f"{theme.rgba(p.border)};border-radius:15px;padding:0 16px;}}"
            f"QPushButton:hover{{background:{theme.rgba(p.border)};}}"
        )
        acc = p.state("waiting")
        self.approve_btn.setStyleSheet(
            f"QPushButton{{color:#111;background:{theme.rgba(acc)};border:none;"
            "border-radius:15px;padding:0 18px;}"
            f"QPushButton:hover{{background:{theme.rgba(acc.lighter(112))};}}"
        )
        self._show_current()

    def retranslate(self) -> None:
        self.title.setText(self._tr("approval.title"))
        self.deny_btn.setText(self._tr("approval.deny"))
        self.approve_btn.setText(self._tr("approval.approve"))
        self._show_current()

    # -- internals ------------------------------------------------------------------
    def _show_current(self) -> None:
        cur = self.current
        if cur is None:
            self.hide()
            return
        self.badge.set_risk(self._palette.risk(cur.risk), self._tr(f"risk.{cur.risk}"))
        extra = f"  (+{len(self._queue) - 1})" if len(self._queue) > 1 else ""
        self.summary.setText(f"<b>{cur.tool}</b> — {_esc(cur.summary)}{extra}")
        self.reasons.setText("<br>".join(f"• {_esc(r)}" for r in cur.reasons[:4]))
        self.reasons.setVisible(bool(cur.reasons))
        self.show()

    def _decide(self, approved: bool) -> None:
        cur = self.current
        if cur is None:
            return
        self._queue.pop(0)
        self.decided.emit(cur.request_id, approved)
        self._show_current()

    def paintEvent(self, _e: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(self._palette.surface_alt)
        edge = QColor(self._palette.risk(self.current.risk if self.current else "moderate"))
        edge.setAlphaF(0.55)
        p.setPen(QPen(edge, 1.2))
        p.drawRoundedRect(r, 14, 14)
        p.end()


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
