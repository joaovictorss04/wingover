"""Expanded-panel views: live conversation, action history and usage totals."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from wingover.core.events import UsageUpdate
from wingover.ui import theme
from wingover.ui.i18n import I18n


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class _ScrollList(QScrollArea):
    """Vertical list of widgets that sticks to the bottom as rows arrive."""

    def __init__(self, empty_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._inner = QWidget()
        self._inner.setObjectName("listInner")
        self.rows = QVBoxLayout(self._inner)
        self.rows.setContentsMargins(4, 4, 8, 4)
        self.rows.setSpacing(6)
        self.empty = QLabel(empty_text)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setFont(theme.font(9))
        self.rows.addWidget(self.empty)
        self.rows.addStretch(1)
        self.setWidget(self._inner)
        self.verticalScrollBar().rangeChanged.connect(lambda _a, b: self.verticalScrollBar().setValue(b))
        self.max_rows = 200

    def add_row(self, w: QWidget) -> None:
        self.empty.hide()
        self.rows.insertWidget(self.rows.count() - 1, w)
        while self.rows.count() - 2 > self.max_rows:
            item = self.rows.takeAt(1)
            if item and item.widget():
                item.widget().deleteLater()

    def row_count(self) -> int:
        return self.rows.count() - 2


class TranscriptView(_ScrollList):
    def __init__(self, i18n: I18n, parent: QWidget | None = None) -> None:
        super().__init__(i18n("conversation.empty"), parent)
        self._palette = theme.DARK
        self._open: dict[tuple[str, str], QLabel] = {}
        self._text: dict[tuple[str, str], str] = {}

    def set_palette(self, palette: theme.Palette) -> None:
        self._palette = palette
        self.empty.setStyleSheet(f"color:{theme.rgba(palette.text_dim)}")
        for (role, _), lbl in list(self._open.items()):
            self._style(lbl, role)

    def _style(self, lbl: QLabel, role: str) -> None:
        p = self._palette
        if role == "user":
            bg = p.state("listening")
            bg = QColor(bg)
            bg.setAlphaF(0.16)
            lbl.setStyleSheet(
                f"color:{theme.rgba(p.text)};background:{theme.rgba(bg)};border-radius:12px;padding:7px 11px;"
            )
        else:
            lbl.setStyleSheet(
                f"color:{theme.rgba(p.text)};background:{theme.rgba(p.surface_alt)};"
                "border-radius:12px;padding:7px 11px;"
            )

    def add_delta(self, role: str, text: str, final: bool, turn_id: str) -> str:
        """Deltas are appended; a final event may repeat the whole utterance (then it replaces)."""
        key = (role, turn_id or "_")
        lbl = self._open.get(key)
        if lbl is None:
            if final and not text.strip():
                return ""
            lbl = QLabel()
            lbl.setWordWrap(True)
            lbl.setFont(theme.font(9.5))
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
            self._style(lbl, role)
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            if role == "user":
                h.addStretch(1)
                h.addWidget(lbl)
            else:
                h.addWidget(lbl)
                h.addStretch(1)
            self.add_row(row)
            self._open[key] = lbl
            self._text[key] = ""
        current = self._text[key]
        if final and text and len(text) >= len(current) and text.strip().startswith(current.strip()[:24]):
            current = text
        else:
            current += text
        self._text[key] = current
        lbl.setText(_esc(current.strip()))
        fm = lbl.fontMetrics()
        lbl.setFixedWidth(min(290, fm.horizontalAdvance(current.strip()) + 26))
        if final:
            self._open.pop(key, None)
            self._text.pop(key, None)
        return current


@dataclass
class _ActionRow:
    widget: QWidget
    icon: QLabel
    title: QLabel
    meta: QLabel
    risk: str


class ActionHistory(_ScrollList):
    def __init__(self, i18n: I18n, parent: QWidget | None = None) -> None:
        super().__init__(i18n("history.empty"), parent)
        self._tr = i18n
        self._palette = theme.DARK
        self.actions: dict[str, _ActionRow] = {}

    def set_palette(self, palette: theme.Palette) -> None:
        self._palette = palette
        self.empty.setStyleSheet(f"color:{theme.rgba(palette.text_dim)}")
        for row in self.actions.values():
            row.title.setStyleSheet(f"color:{theme.rgba(palette.text)}")
            row.meta.setStyleSheet(f"color:{theme.rgba(palette.text_dim)}")

    def _make(self, icon: str, title: str, meta: str, color: QColor) -> _ActionRow:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(2, 2, 2, 2)
        h.setSpacing(8)
        ic = QLabel(icon)
        ic.setFixedWidth(16)
        ic.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        ic.setFont(theme.font(9.5, QFont.Weight.Bold))
        ic.setStyleSheet(f"color:{theme.rgba(color)}")
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(title)
        t.setWordWrap(True)
        t.setFont(theme.font(9))
        t.setStyleSheet(f"color:{theme.rgba(self._palette.text)}")
        m = QLabel(meta)
        m.setWordWrap(True)
        m.setFont(theme.font(8))
        m.setStyleSheet(f"color:{theme.rgba(self._palette.text_dim)}")
        col.addWidget(t)
        col.addWidget(m)
        h.addWidget(ic)
        h.addLayout(col, 1)
        return _ActionRow(w, ic, t, m, "")

    def started(self, action_id: str, tool: str, summary: str, risk: str) -> None:
        row = self._make(
            "•", f"<b>{_esc(tool)}</b> {_esc(summary)}", self._tr(f"risk.{risk}"), self._palette.risk(risk)
        )
        row.risk = risk
        self.actions[action_id] = row
        self.add_row(row.widget)

    def finished(
        self, action_id: str, tool: str, ok: bool, verified: object, message: str, ms: float
    ) -> None:
        row = self.actions.get(action_id)
        if row is None:
            self.started(action_id, tool, "", "low")
            row = self.actions[action_id]
        color = self._palette.risk("low") if ok else self._palette.state("error")
        row.icon.setText("✓" if ok else "✕")
        row.icon.setStyleSheet(f"color:{theme.rgba(color)}")
        ver = (
            ""
            if verified is None
            else " · " + self._tr("history.verified" if verified else "history.not_verified")
        )
        row.meta.setText(
            f"{self._tr('risk.' + row.risk)} · {ms:.0f} ms{ver}"
            + (f" — {_esc(message[:160])}" if message else "")
        )

    def note(self, text: str, color: QColor, icon: str = "!") -> None:
        row = self._make(icon, _esc(text), "", color)
        self.add_row(row.widget)


@dataclass
class _Totals:
    input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0
    images: int = 0
    cost_usd: float = 0.0
    by_model: dict[str, float] = field(default_factory=dict)


class UsagePanel(QWidget):
    def __init__(self, i18n: I18n, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tr = i18n
        self.totals = _Totals()
        self._palette = theme.DARK
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self._labels: dict[str, QLabel] = {}
        self._values: dict[str, QLabel] = {}
        for i, key in enumerate(("usage.input", "usage.output", "usage.audio", "usage.images", "usage.cost")):
            lab, val = QLabel(i18n(key)), QLabel("0")
            lab.setFont(theme.font(9))
            val.setFont(theme.font(9.5, QFont.Weight.DemiBold))
            val.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(lab, i, 0)
            grid.addWidget(val, i, 1)
            self._labels[key], self._values[key] = lab, val
        self.models = QLabel(i18n("usage.empty"))
        self.models.setWordWrap(True)
        self.models.setFont(theme.font(8.5))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.addLayout(grid)
        lay.addSpacing(8)
        lay.addWidget(self.models)
        lay.addStretch(1)
        self._render()

    def set_palette(self, palette: theme.Palette) -> None:
        self._palette = palette
        for lab in self._labels.values():
            lab.setStyleSheet(f"color:{theme.rgba(palette.text_dim)}")
        for val in self._values.values():
            val.setStyleSheet(f"color:{theme.rgba(palette.text)}")
        self.models.setStyleSheet(f"color:{theme.rgba(palette.text_dim)}")

    def add(self, u: UsageUpdate) -> None:
        t = self.totals
        t.input_tokens += u.input_tokens
        t.output_tokens += u.output_tokens
        t.audio_seconds += u.audio_seconds
        t.images += u.images
        t.cost_usd += u.cost_usd
        key = f"{u.provider}/{u.model}"
        t.by_model[key] = t.by_model.get(key, 0.0) + u.cost_usd
        self._render()

    def _render(self) -> None:
        t = self.totals
        self._values["usage.input"].setText(f"{t.input_tokens:,}")
        self._values["usage.output"].setText(f"{t.output_tokens:,}")
        self._values["usage.audio"].setText(f"{t.audio_seconds:.1f}")
        self._values["usage.images"].setText(str(t.images))
        self._values["usage.cost"].setText(f"US$ {t.cost_usd:.4f}")
        if t.by_model:
            self.models.setText(
                "<br>".join(
                    f"{_esc(k)}: US$ {v:.4f}" for k, v in sorted(t.by_model.items(), key=lambda kv: -kv[1])
                )
            )
