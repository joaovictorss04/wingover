"""UI composition root: wires the EventBus bridge, overlay, tray and settings to a controller."""

from __future__ import annotations

import contextlib
import sys
from typing import Protocol, runtime_checkable

from PySide6.QtCore import QObject, QPoint, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from wingover.core.config import AppConfig
from wingover.core.events import EventBus
from wingover.ui import autostart, theme
from wingover.ui.bridge import EventBridge
from wingover.ui.i18n import I18n
from wingover.ui.overlay import OverlayWindow
from wingover.ui.settings import SettingsDialog
from wingover.ui.tray import TrayIcon


@runtime_checkable
class UiController(Protocol):
    """What the UI asks of the application (implemented by the orchestrator)."""

    def toggle_listening(self) -> None: ...
    def set_muted(self, muted: bool) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    def emergency_stop(self) -> None: ...
    def submit_text(self, text: str) -> None: ...
    def approve(self, request_id: str, approved: bool) -> None: ...
    def save_config(self, config: AppConfig) -> None: ...
    def quit(self) -> None: ...


def ensure_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv or sys.argv[:1])
    assert isinstance(app, QApplication)
    app.setApplicationName("Wingover")
    app.setQuitOnLastWindowClosed(False)  # lives in the tray
    app.setFont(theme.font(9.5))
    return app


class WingoverUi(QObject):
    """Builds and connects every widget. Must be created on the GUI thread."""

    def __init__(
        self,
        bus: EventBus,
        config: AppConfig,
        controller: UiController,
        *,
        secrets_api: object | None = None,
        apply_autostart: bool = True,
    ) -> None:
        super().__init__()
        self.app = ensure_app()
        self.bus = bus
        self.config = config
        self.controller = controller
        self._secrets_api = secrets_api
        self._apply_autostart = apply_autostart
        self.i18n = I18n(config.language)
        self.palette = theme.resolve(config.ui.theme)
        self.bridge = EventBridge(bus, self)
        self.overlay = OverlayWindow(self.i18n, self.palette, config.ui.opacity)
        self.overlay.show_captions = config.ui.show_transcript
        self.tray = TrayIcon(self.i18n, self.palette, self)
        self.settings: SettingsDialog | None = None
        self._connect()
        with contextlib.suppress(AttributeError, RuntimeError):  # Qt < 6.5 has no colorSchemeChanged
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_theme_changed)

    # ---------------------------------------------------------------- wiring
    def _connect(self) -> None:
        o, b, c, t = self.overlay, self.bridge, self.controller, self.tray
        b.state_changed.connect(self._on_state)
        b.audio_level.connect(lambda src, rms, _pk: o.push_level(src, rms))
        b.transcript.connect(o.add_transcript)
        b.capture.connect(o.set_capture)
        b.action_started.connect(self._on_action_started)
        b.action_finished.connect(o.history.finished)
        b.approval_requested.connect(o.add_approval)
        b.approval_resolved.connect(lambda rid, _ok, _by: o.remove_approval(rid))
        b.usage.connect(o.usage.add)
        b.error.connect(
            lambda msg, _rec, _src: (
                o.show_notice(msg, 6.0),
                o.history.note(msg, self.palette.state("error")),
            )
        )
        b.notice.connect(lambda text, _lvl: o.show_notice(text))
        b.emergency_stop.connect(lambda _r: o.flash_stop())
        b.injection.connect(self._on_injection)

        o.toggle_listen.connect(c.toggle_listening)
        o.mute_toggled.connect(c.set_muted)
        o.pause_clicked.connect(c.pause)
        o.resume_clicked.connect(c.resume)
        o.stop_clicked.connect(c.emergency_stop)
        o.settings_clicked.connect(self.open_settings)
        o.text_submitted.connect(c.submit_text)
        o.approval_decided.connect(c.approve)
        o.moved.connect(self._on_moved)

        t.show_hide.connect(self.toggle_visibility)
        t.pause.connect(c.pause)
        t.resume.connect(c.resume)
        t.stop.connect(c.emergency_stop)
        t.settings.connect(self.open_settings)
        t.quit.connect(c.quit)

    def _on_state(self, _old: str, new: str, detail: str) -> None:
        self.overlay.set_state(new, detail)
        self.tray.set_state(new)

    def _on_action_started(self, action_id: str, tool: str, summary: str, risk: str) -> None:
        self.overlay.history.started(action_id, tool, summary, risk)
        self.overlay.set_detail(summary)

    def _on_injection(self, source: str, excerpt: str) -> None:
        self.overlay.show_notice(self.i18n("hint.injection"), 6.0)
        self.overlay.history.note(f"{source}: {excerpt[:140]}", self.palette.risk("high"), "⚠")

    def _on_moved(self, pos: QPoint) -> None:
        self.config.ui.position = (pos.x(), pos.y())
        self.controller.save_config(self.config)

    def _system_theme_changed(self, *_a: object) -> None:
        if self.config.ui.theme == "system":
            self.apply_config(self.config, persist=False)

    # ------------------------------------------------------------ public API
    @property
    def state(self) -> str:
        return self.overlay.state

    def show(self) -> None:
        self.overlay.place(self.config.ui.position)
        if not self.config.ui.start_minimized:
            self.overlay.show()
        self.tray.show()

    def hide(self) -> None:
        self.overlay.hide()

    def toggle_visibility(self) -> None:
        if self.overlay.isVisible():
            self.overlay.hide()
        else:
            self.overlay.show()
            self.overlay.raise_()

    def set_muted(self, muted: bool) -> None:
        self.overlay.set_muted(muted)

    def open_settings(self) -> SettingsDialog:
        if self.settings is not None and self.settings.isVisible():
            self.settings.raise_()
            return self.settings
        kwargs = {"secrets_api": self._secrets_api} if self._secrets_api is not None else {}
        self.settings = SettingsDialog(self.config, self.i18n, **kwargs)  # type: ignore[arg-type]
        self.settings.saved.connect(self._settings_saved)
        self.settings.show()
        return self.settings

    def _settings_saved(self, cfg: AppConfig) -> None:
        if self._apply_autostart and cfg.ui.start_with_windows != self.config.ui.start_with_windows:
            try:
                autostart.apply(cfg.ui.start_with_windows)
            except OSError as exc:
                self.overlay.show_notice(str(exc))
        self.apply_config(cfg)

    def apply_config(self, cfg: AppConfig, *, persist: bool = True) -> None:
        cfg.ui.position = self.config.ui.position if cfg.ui.position is None else cfg.ui.position
        self.config = cfg
        self.i18n.set_language(cfg.language)
        self.palette = theme.resolve(cfg.ui.theme)
        self.overlay.show_captions = cfg.ui.show_transcript
        self.overlay.apply_palette(self.palette, cfg.ui.opacity)
        self.overlay.retranslate()
        self.tray.set_palette(self.palette)
        self.tray.retranslate()
        if persist:
            self.controller.save_config(cfg)

    def shutdown(self) -> None:
        self.bridge.close()
        self.overlay.anim_timer.stop()
        self.tray.hide()
        self.overlay.close()
        if self.settings is not None:
            self.settings.close()


# --------------------------------------------------------------------- demo
class _DemoController:
    def __init__(self) -> None:
        self.log: list[tuple[str, object]] = []

    def _rec(self, name: str, value: object = None) -> None:
        self.log.append((name, value))
        print("controller:", name, value if value is not None else "")

    def toggle_listening(self) -> None:
        self._rec("toggle_listening")

    def set_muted(self, muted: bool) -> None:
        self._rec("set_muted", muted)

    def pause(self) -> None:
        self._rec("pause")

    def resume(self) -> None:
        self._rec("resume")

    def emergency_stop(self) -> None:
        self._rec("emergency_stop")

    def submit_text(self, text: str) -> None:
        self._rec("submit_text", text)

    def approve(self, request_id: str, approved: bool) -> None:
        self._rec("approve", (request_id, approved))

    def save_config(self, config: AppConfig) -> None:
        self._rec("save_config")

    def quit(self) -> None:
        QApplication.quit()


def run_demo() -> int:
    """Cycle through every state with fake events (no models, no input)."""
    import math
    import random

    from wingover.core import events as ev

    app = ensure_app()
    bus = EventBus()
    cfg = AppConfig()
    ctrl = _DemoController()
    ui = WingoverUi(bus, cfg, ctrl, apply_autostart=False)
    ui.show()
    script = [
        ("listening", ""),
        ("thinking", ""),
        ("observing", "Notepad"),
        ("planning", ""),
        ("executing", "Typing text into Notepad"),
        ("speaking", ""),
        ("waiting", ""),
        ("paused", ""),
        ("error", "Network timeout — retrying"),
        ("idle", ""),
    ]
    step = {"i": 0, "t": 0.0}
    prev = {"s": "idle"}

    def next_state() -> None:
        new, detail = script[step["i"] % len(script)]
        step["i"] += 1
        bus.publish(ev.StateChanged(old=prev["s"], new=new, detail=detail))
        prev["s"] = new
        if new == "listening":
            bus.publish(
                ev.TranscriptDelta(
                    role="user", text="Abra o Bloco de Notas e escreva um teste", final=True, turn_id="d1"
                )
            )
        if new == "observing":
            bus.publish(ev.CaptureActive(active=True, target="window: Notepad"))
        if new == "executing":
            bus.publish(
                ev.ActionStarted(action_id="a1", tool="type_text", summary="'Olá, mundo'", risk="moderate")
            )
            bus.publish(
                ev.ActionFinished(
                    action_id="a1", tool="type_text", ok=True, verified=True, message="", duration_ms=84
                )
            )
        if new == "speaking":
            bus.publish(ev.CaptureActive(active=False))
            bus.publish(
                ev.TranscriptDelta(
                    role="assistant",
                    text="Pronto, escrevi o texto no Bloco de Notas.",
                    final=True,
                    turn_id="d2",
                )
            )
            bus.publish(
                ev.UsageUpdate(
                    provider="openai", model="demo", input_tokens=1200, output_tokens=80, cost_usd=0.0021
                )
            )
        if new == "waiting":
            bus.publish(
                ev.ApprovalRequested(
                    request_id="r1",
                    tool="delete_file",
                    summary="Delete report.txt",
                    risk="high",
                    reasons=("deletes a file",),
                )
            )

    def audio() -> None:
        step["t"] += 0.05
        level = abs(math.sin(step["t"] * 3)) * 0.15 + random.random() * 0.05  # noqa: S311 - demo only
        src = "mic" if prev["s"] == "listening" else "speaker"
        bus.publish(ev.AudioLevel(source=src, rms=level))

    t1, t2 = QTimer(), QTimer()
    t1.timeout.connect(next_state)
    t1.start(2200)
    t2.timeout.connect(audio)
    t2.start(40)
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_demo())
