"""The floating overlay: a compact pill that expands into a details panel.

Layout (top to bottom): pill → live caption (collapsed only) → approval card
→ expandable panel (conversation / actions / usage + text input).

One frame clock (``QTimer`` at ~60 FPS) drives the orb and waveform and is
stopped whenever nothing moves, so an idle overlay uses no CPU.
"""

from __future__ import annotations

import contextlib
import ctypes
import sys
import time

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from wingover.ui import icons, theme
from wingover.ui.approval import ApprovalCard, PendingApproval
from wingover.ui.history import ActionHistory, TranscriptView, UsagePanel
from wingover.ui.i18n import I18n
from wingover.ui.orb import OrbWidget
from wingover.ui.waveform import WaveformWidget

PILL_W, PILL_H = 392, 64
PANEL_H = 300
SHADOW = 16
FRAME_MS = 16
AUDIO_STATES = {"listening", "speaking"}
WDA_EXCLUDEFROMCAPTURE = 0x11


def exclude_from_capture(hwnd: int) -> bool:
    """Hide a window from screenshots/screen recording (Windows 10 2004+)."""
    try:
        from wingover.platform.windows.capture import exclude_from_capture as native  # type: ignore[attr-defined]

        return bool(native(hwnd))
    except Exception:  # noqa: S110 - native helper is optional; fall back below
        pass
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        user32.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        return bool(user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        return False


class IconButton(QAbstractButton):
    """Round, custom-painted icon button."""

    def __init__(
        self, icon_name: str, tooltip: str = "", parent: QWidget | None = None, size: int = 30
    ) -> None:
        super().__init__(parent)
        self.icon_name = icon_name
        self.setToolTip(tooltip)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color = QColor("#E7E9EE")
        self.hover_bg = QColor(255, 255, 255, 22)
        self.active_bg: QColor | None = None
        self._hover = False

    def set_icon_name(self, name: str) -> None:
        self.icon_name = name
        self.update()

    def sizeHint(self) -> QSize:
        return self.size()

    def enterEvent(self, e: QEvent) -> None:
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e: QEvent) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = self.active_bg if self.active_bg is not None else (self.hover_bg if self._hover else None)
        if bg is not None:
            if self._hover and self.active_bg is not None:
                bg = QColor(bg)
                bg.setAlphaF(min(1.0, bg.alphaF() * 1.6))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        s = 16
        p.drawPixmap(
            (self.width() - s) // 2, (self.height() - s) // 2, icons.pixmap(self.icon_name, self.color, s)
        )
        p.end()


class CaptureChip(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.text = "Screen"
        self.color = QColor("#EF4444")
        self.fg = QColor("#E7E9EE")
        self.setFont(theme.font(7.5, QFont.Weight.DemiBold))
        self.hide()

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().horizontalAdvance(self.text.upper()) + 24, 16)

    def set_text(self, text: str) -> None:
        self.text = text
        self.updateGeometry()
        self.update()

    def paintEvent(self, _e: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(self.color)
        bg.setAlphaF(0.16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        p.setBrush(self.color)
        p.drawEllipse(QRectF(7, self.height() / 2 - 3, 6, 6))
        p.setPen(self.color)
        p.drawText(
            QRect(17, 0, self.width() - 19, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text.upper()
        )
        p.end()


class OverlayWindow(QWidget):
    toggle_listen = Signal()
    mute_toggled = Signal(bool)
    pause_clicked = Signal()
    resume_clicked = Signal()
    stop_clicked = Signal()
    settings_clicked = Signal()
    text_submitted = Signal(str)
    approval_decided = Signal(str, bool)
    moved = Signal(QPoint)
    expanded_changed = Signal(bool)

    def __init__(self, i18n: I18n, palette: theme.Palette = theme.DARK, opacity: float = 0.94) -> None:
        super().__init__(None)
        self.tr_ = i18n
        self.palette_ = palette
        self.opacity = opacity
        self.state = "idle"
        self.muted = False
        self.expanded = False
        self.show_captions = True
        self.capture_active = False
        self._detail = ""
        self._notice_until = 0.0
        self._flash_until = 0.0
        self._drag_offset: QPoint | None = None
        self._excluded = False
        self._t0 = time.monotonic()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Wingover")

        self._build()
        self.anim_timer = QTimer(self)
        self.anim_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.anim_timer.setInterval(FRAME_MS)
        self.anim_timer.timeout.connect(self._on_frame)
        self.notice_timer = QTimer(self)
        self.notice_timer.setSingleShot(True)
        self.notice_timer.timeout.connect(self._refresh_detail)
        self.caption_timer = QTimer(self)
        self.caption_timer.setSingleShot(True)
        self.caption_timer.timeout.connect(self._hide_caption)
        self._panel_anim = QPropertyAnimation(self.panel, b"maximumHeight", self)
        self._panel_anim.setDuration(220)
        self._panel_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._panel_anim.finished.connect(self._panel_anim_done)
        self.apply_palette(palette)
        self.retranslate()
        self.set_state("idle")

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(SHADOW, SHADOW - 6, SHADOW, SHADOW + 4)
        root.setSpacing(8)
        root.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        # pill
        self.pill = QWidget()
        self.pill.setObjectName("pill")
        self.pill.setFixedSize(PILL_W, PILL_H)
        h = QHBoxLayout(self.pill)
        h.setContentsMargins(12, 10, 10, 10)
        h.setSpacing(10)
        self.orb = OrbWidget(size=44)
        self.orb.installEventFilter(self)
        h.addWidget(self.orb)

        mid = QVBoxLayout()
        mid.setContentsMargins(0, 1, 0, 1)
        mid.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.status = QLabel()
        self.status.setFont(theme.font(9.5, QFont.Weight.DemiBold))
        self.capture_chip = CaptureChip()
        top.addWidget(self.status)
        top.addStretch(1)
        top.addWidget(self.capture_chip)
        mid.addLayout(top)
        self.line2 = QStackedWidget()
        self.line2.setFixedHeight(18)
        self.detail = QLabel()
        self.detail.setFont(theme.font(8.5))
        self.waveform = WaveformWidget(bars=26)
        self.line2.addWidget(self.detail)
        self.line2.addWidget(self.waveform)
        mid.addWidget(self.line2)
        h.addLayout(mid, 1)

        btns = QHBoxLayout()
        btns.setSpacing(1)
        self.mic_btn = IconButton("mic")
        self.pause_btn = IconButton("pause")
        self.stop_btn = IconButton("stop")
        self.expand_btn = IconButton("expand")
        self.settings_btn = IconButton("settings")
        for b in (self.mic_btn, self.pause_btn, self.stop_btn, self.expand_btn, self.settings_btn):
            btns.addWidget(b)
        h.addLayout(btns)
        self.mic_btn.clicked.connect(self._on_mic)
        self.pause_btn.clicked.connect(self._on_pause)
        self.stop_btn.clicked.connect(self.stop_clicked.emit)
        self.expand_btn.clicked.connect(lambda: self.set_expanded(not self.expanded))
        self.settings_btn.clicked.connect(self.settings_clicked.emit)
        root.addWidget(self.pill)

        # live caption (collapsed only)
        self.caption = QLabel()
        self.caption.setObjectName("caption")
        self.caption.setWordWrap(True)
        self.caption.setFont(theme.font(9.5))
        self.caption.setFixedWidth(PILL_W)
        self.caption.setContentsMargins(14, 8, 14, 8)
        self.caption.setMaximumHeight(64)
        self.caption.hide()
        root.addWidget(self.caption)

        # approvals
        self.approval = ApprovalCard(self.tr_)
        self.approval.setFixedWidth(PILL_W)
        self.approval.decided.connect(self.approval_decided.emit)
        root.addWidget(self.approval)

        # expandable panel
        self.panel = QWidget()
        self.panel.setObjectName("panel")
        self.panel.setFixedWidth(PILL_W)
        self.panel.setMaximumHeight(0)
        self.panel.hide()
        pv = QVBoxLayout(self.panel)
        pv.setContentsMargins(10, 10, 10, 10)
        pv.setSpacing(8)
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self.tab_group = QButtonGroup(self)
        self.tab_buttons: list[QPushButton] = []
        for i in range(3):
            b = QPushButton()
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(theme.font(8.5, QFont.Weight.DemiBold))
            b.setFixedHeight(26)
            self.tab_group.addButton(b, i)
            self.tab_buttons.append(b)
            tabs.addWidget(b)
        tabs.addStretch(1)
        self.tab_buttons[0].setChecked(True)
        pv.addLayout(tabs)
        self.stack = QStackedWidget()
        self.transcript = TranscriptView(self.tr_)
        self.history = ActionHistory(self.tr_)
        self.usage = UsagePanel(self.tr_)
        for w in (self.transcript, self.history, self.usage):
            self.stack.addWidget(w)
        self.tab_group.idClicked.connect(self.stack.setCurrentIndex)
        pv.addWidget(self.stack, 1)
        inp = QHBoxLayout()
        inp.setSpacing(6)
        self.input = QLineEdit()
        self.input.setFont(theme.font(9.5))
        self.input.setFixedHeight(32)
        self.input.returnPressed.connect(self._submit)
        self.send_btn = IconButton("send", size=32)
        self.send_btn.clicked.connect(self._submit)
        inp.addWidget(self.input, 1)
        inp.addWidget(self.send_btn)
        pv.addLayout(inp)
        root.addWidget(self.panel)

    # --------------------------------------------------------------- theming
    def apply_palette(self, palette: theme.Palette, opacity: float | None = None) -> None:
        self.palette_ = palette
        if opacity is not None:
            self.opacity = opacity
        p = palette
        self.orb.set_palette(p)
        self.status.setStyleSheet(f"color:{theme.rgba(p.text)}")
        self.detail.setStyleSheet(f"color:{theme.rgba(p.text_dim)}")
        self.caption.setStyleSheet(f"color:{theme.rgba(p.text)}")
        for b in (self.mic_btn, self.pause_btn, self.expand_btn, self.settings_btn, self.send_btn):
            b.color = QColor(p.text)
            b.hover_bg = QColor(p.hover)
        self.stop_btn.color = p.state("error")
        hb = QColor(p.state("error"))
        hb.setAlphaF(0.16)
        self.stop_btn.hover_bg = hb
        self.capture_chip.color = p.risk("critical")
        sel = QColor(p.text)
        sel.setAlphaF(0.10)
        self.setStyleSheet(
            f"QPushButton{{color:{theme.rgba(p.text_dim)};background:transparent;border:none;border-radius:13px;"
            f"padding:0 12px;}}"
            f"QPushButton:checked{{color:{theme.rgba(p.text)};background:{theme.rgba(sel)};}}"
            f"QPushButton:hover:!checked{{color:{theme.rgba(p.text)};}}"
            f"QLineEdit{{color:{theme.rgba(p.text)};background:{theme.rgba(p.surface_alt)};"
            f"border:1px solid {theme.rgba(p.border)};border-radius:16px;padding:0 12px;}}"
            f"QLineEdit:focus{{border:1px solid {theme.rgba(p.accent)};}}"
            "QScrollArea, #listInner, QStackedWidget{background:transparent;}"
            f"QScrollBar:vertical{{background:transparent;width:6px;margin:0;}}"
            f"QScrollBar::handle:vertical{{background:{theme.rgba(p.border)};border-radius:3px;min-height:24px;}}"
            "QScrollBar::add-line, QScrollBar::sub-line{height:0;}"
            "QScrollBar::add-page, QScrollBar::sub-page{background:transparent;}"
        )
        self.approval.set_palette(p)
        self.transcript.set_palette(p)
        self.history.set_palette(p)
        self.usage.set_palette(p)
        self._update_mic_button()
        self.waveform.color = QColor(p.state(self.state))
        self.update()

    def retranslate(self) -> None:
        t = self.tr_
        self.capture_chip.set_text(t("capture"))
        self.stop_btn.setToolTip(t("btn.stop"))
        self.settings_btn.setToolTip(t("btn.settings"))
        self.send_btn.setToolTip(t("btn.send"))
        for b, key in zip(self.tab_buttons, ("tab.conversation", "tab.actions", "tab.usage"), strict=True):
            b.setText(t(key))
        self.input.setPlaceholderText(t("input.placeholder"))
        self.approval.retranslate()
        self._update_mic_button()
        self._update_pause_button()
        self._update_expand_button()
        self.status.setText(t(f"state.{self.state}"))
        self._refresh_detail()

    # ----------------------------------------------------------------- state
    def set_state(self, state: str, detail: str = "") -> None:
        now = time.monotonic()
        self.state = state
        self.orb.set_state(state, now)
        self.status.setText(self.tr_(f"state.{state}"))
        self._detail = detail
        self.waveform.color = QColor(self.palette_.state(state))
        if state in AUDIO_STATES:
            self.line2.setCurrentWidget(self.waveform)
        else:
            self.waveform.clear()
            self.line2.setCurrentWidget(self.detail)
        self._update_pause_button()
        self._refresh_detail()
        self._ensure_animating()

    def set_detail(self, text: str) -> None:
        self._detail = text
        self._refresh_detail()

    def show_notice(self, text: str, seconds: float = 4.0) -> None:
        self._notice_until = time.monotonic() + seconds
        self.detail.setText(self._elide(text))
        self.detail.setToolTip(text)
        if self.state in AUDIO_STATES:
            return
        self.notice_timer.start(int(seconds * 1000))

    def _refresh_detail(self) -> None:
        if time.monotonic() < self._notice_until:
            return
        if self._detail:
            text = self._detail
        elif self.state == "idle":
            text = self.tr_("hint.muted") if self.muted else self.tr_("hint.idle")
        elif self.state == "waiting" and self.approval.current is not None:
            text = self.tr_("hint.waiting")
        else:
            text = ""
        self.detail.setText(self._elide(text))
        self.detail.setToolTip(text)

    def _elide(self, text: str) -> str:
        width = max(80, self.line2.width() or 170)
        return self.detail.fontMetrics().elidedText(
            " ".join(text.split()), Qt.TextElideMode.ElideRight, width
        )

    def push_level(self, source: str, rms: float) -> None:
        listening = self.state == "listening" and source == "mic" and not self.muted
        speaking = self.state == "speaking" and source == "speaker"
        if not (listening or speaking):
            return
        self.waveform.push(rms)
        self.orb.set_level(rms)
        self._ensure_animating()

    def set_capture(self, active: bool, target: str = "") -> None:
        self.capture_active = active
        self.capture_chip.setVisible(active)
        self.capture_chip.setToolTip(target)

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        self._update_mic_button()
        self._refresh_detail()

    def flash_stop(self) -> None:
        self._flash_until = time.monotonic() + 0.8
        self.approval.clear()
        self.show_notice(self.tr_("hint.stopped"))
        self._ensure_animating()

    # --------------------------------------------------------------- captions
    def add_transcript(self, role: str, text: str, final: bool, turn_id: str) -> None:
        full = self.transcript.add_delta(role, text, final, turn_id)
        if not self.show_captions or self.expanded or not full.strip():
            return
        prefix = "› " if role == "user" else ""
        self.caption.setText(prefix + " ".join(full.split())[-220:])
        self.caption.show()
        self.caption_timer.start(5000 if final else 15000)

    def _hide_caption(self) -> None:
        self.caption.hide()

    # ------------------------------------------------------------- expanding
    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        if expanded == self.expanded:
            return
        self.expanded = expanded
        self._update_expand_button()
        if expanded:
            self.caption.hide()
            self.panel.show()
        self._panel_anim.stop()
        if animate and self.isVisible():
            self._panel_anim.setStartValue(self.panel.maximumHeight())
            self._panel_anim.setEndValue(PANEL_H if expanded else 0)
            self._panel_anim.start()
        else:
            self.panel.setMaximumHeight(PANEL_H if expanded else 0)
            self.panel.setMinimumHeight(PANEL_H if expanded else 0)
            self._panel_anim_done()
        self.expanded_changed.emit(expanded)

    def _panel_anim_done(self) -> None:
        if self.expanded:
            self.panel.setMinimumHeight(PANEL_H)
        else:
            self.panel.setMinimumHeight(0)
            self.panel.hide()

    # ------------------------------------------------------------ animation
    def _ensure_animating(self) -> None:
        if self._wants_frames(time.monotonic()) and not self.anim_timer.isActive():
            self.anim_timer.start()

    def _wants_frames(self, now: float) -> bool:
        return (
            self.orb.needs_animation(now)
            or (self.line2.currentWidget() is self.waveform and not self.waveform.settled)
            or now < self._flash_until
        )

    def _on_frame(self) -> None:
        now = time.monotonic()
        self.orb.tick(now)
        if self.line2.currentWidget() is self.waveform:
            self.waveform.tick()
        if now < self._flash_until + FRAME_MS / 1000:
            self.update(self.pill.geometry().adjusted(-4, -4, 4, 4))
        if not self._wants_frames(now):
            self.anim_timer.stop()
            self.orb.update()

    # --------------------------------------------------------------- buttons
    def _on_mic(self) -> None:
        self.set_muted(not self.muted)
        self.mute_toggled.emit(self.muted)

    def _on_pause(self) -> None:
        if self.state == "paused":
            self.resume_clicked.emit()
        else:
            self.pause_clicked.emit()

    def _submit(self) -> None:
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.text_submitted.emit(text)

    def _update_mic_button(self) -> None:
        self.mic_btn.set_icon_name("mic_off" if self.muted else "mic")
        self.mic_btn.setToolTip(self.tr_("btn.unmute" if self.muted else "btn.mic"))
        if self.muted:
            bg = QColor(self.palette_.state("error"))
            bg.setAlphaF(0.16)
            self.mic_btn.active_bg = bg
            self.mic_btn.color = self.palette_.state("error")
        else:
            self.mic_btn.active_bg = None
            self.mic_btn.color = QColor(self.palette_.text)
        self.mic_btn.update()

    def _update_pause_button(self) -> None:
        paused = self.state == "paused"
        self.pause_btn.set_icon_name("play" if paused else "pause")
        self.pause_btn.setToolTip(self.tr_("btn.resume" if paused else "btn.pause"))

    def _update_expand_button(self) -> None:
        self.expand_btn.set_icon_name("collapse" if self.expanded else "expand")
        self.expand_btn.setToolTip(self.tr_("btn.collapse" if self.expanded else "btn.expand"))

    # ---------------------------------------------------------- approvals
    def add_approval(self, request_id: str, tool: str, summary: str, risk: str, reasons: list[str]) -> None:
        self.approval.add(PendingApproval(request_id, tool, summary, risk, list(reasons)))
        self._refresh_detail()

    def remove_approval(self, request_id: str) -> None:
        self.approval.remove(request_id)

    # ------------------------------------------------------------- painting
    def paintEvent(self, _e: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette_
        surface = QColor(pal.surface)
        surface.setAlphaF(self.opacity)
        for w, radius in ((self.pill, PILL_H / 2), (self.caption, 14), (self.approval, 14), (self.panel, 18)):
            if not w.isVisible() or w.height() <= 0:
                continue
            r = QRectF(w.geometry())
            self._shadow(p, r, radius)
            if w is self.approval:
                continue  # the card paints its own surface
            p.setPen(QPen(pal.border, 1.0))
            p.setBrush(surface)
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        now = time.monotonic()
        if now < self._flash_until:
            a = (self._flash_until - now) / 0.8
            c = QColor(pal.state("error"))
            c.setAlphaF(0.9 * a)
            p.setPen(QPen(c, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.pill.geometry()).adjusted(-1, -1, 1, 1), PILL_H / 2, PILL_H / 2)
        elif self.state not in ("idle", "paused"):
            # thin state-colored accent under the pill's top edge
            c = QColor(pal.state(self.state))
            c.setAlphaF(0.55)
            g = QRectF(self.pill.geometry())
            path = QPainterPath()
            path.addRoundedRect(g.adjusted(0.5, 0.5, -0.5, -0.5), PILL_H / 2, PILL_H / 2)
            p.setPen(QPen(c, 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        p.end()

    def _shadow(self, p: QPainter, r: QRectF, radius: float) -> None:
        base = self.palette_.shadow
        p.setPen(Qt.PenStyle.NoPen)
        steps = 7
        for i in range(steps, 0, -1):
            c = QColor(base)
            c.setAlphaF(base.alphaF() * ((1 - i / (steps + 1)) ** 2) / 3.0)
            p.setBrush(c)
            g = r.adjusted(-i, -i + 3, i, i + 3)
            p.drawRoundedRect(g, radius + i, radius + i)

    # ---------------------------------------------------------- drag / misc
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if (
            obj is self.orb
            and event.type() == QEvent.Type.MouseButtonRelease
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self.toggle_listen.emit()
            return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.pill.geometry().contains(e.position().toPoint()):
            self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._drag_offset is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self.moved.emit(self.pos())

    def showEvent(self, e: QEvent) -> None:
        super().showEvent(e)
        if not self._excluded and QGuiApplication.platformName() == "windows":
            with contextlib.suppress(Exception):
                self._excluded = exclude_from_capture(int(self.winId()))

    def place(self, position: tuple[int, int] | None) -> None:
        """Move to a saved position (clamped to a visible screen) or top-center."""
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if position is not None:
            pt = QPoint(*position)
            for s in QGuiApplication.screens():
                if s.availableGeometry().adjusted(-40, -40, 40, 40).contains(pt + QPoint(40, 40)):
                    self.move(pt)
                    return
        if screen is not None:
            g = screen.availableGeometry()
            self.move(g.center().x() - self.width() // 2, g.top() + 12)
