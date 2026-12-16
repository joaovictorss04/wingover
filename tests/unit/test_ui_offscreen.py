"""UI tests on Qt's offscreen platform: no window is shown, no input is sent."""

from __future__ import annotations

import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

import pytest

pytest.importorskip("PySide6")

from wingover.core import events as ev
from wingover.core.config import AppConfig, ModelRef
from wingover.core.events import EventBus
from wingover.ui.app import UiController, WingoverUi, ensure_app
from wingover.ui.settings import valid_hotkey

STATES = [
    "idle",
    "listening",
    "thinking",
    "observing",
    "planning",
    "executing",
    "speaking",
    "waiting",
    "paused",
    "error",
]


class FakeController:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def toggle_listening(self) -> None:
        self.calls.append(("toggle_listening", None))

    def set_muted(self, muted: bool) -> None:
        self.calls.append(("set_muted", muted))

    def pause(self) -> None:
        self.calls.append(("pause", None))

    def resume(self) -> None:
        self.calls.append(("resume", None))

    def emergency_stop(self) -> None:
        self.calls.append(("emergency_stop", None))

    def submit_text(self, text: str) -> None:
        self.calls.append(("submit_text", text))

    def approve(self, request_id: str, approved: bool) -> None:
        self.calls.append(("approve", (request_id, approved)))

    def save_config(self, config: AppConfig) -> None:
        self.calls.append(("save_config", config))

    def quit(self) -> None:
        self.calls.append(("quit", None))


class FakeSecrets:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def has_api_key(self, profile) -> bool:
        return profile.name in self.store

    def set_api_key(self, name: str, key: str) -> None:
        self.store[name] = key

    def delete_api_key(self, name: str) -> None:
        self.store.pop(name, None)


def pump(seconds: float = 0.05) -> None:
    app = ensure_app()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture()
def ui():
    bus = EventBus()
    ctrl = FakeController()
    cfg = AppConfig()
    cfg.language = "en"
    w = WingoverUi(bus, cfg, ctrl, secrets_api=FakeSecrets(), apply_autostart=False)
    w.overlay.show()
    pump()
    yield w, bus, ctrl
    w.shutdown()
    pump()


def test_controller_protocol() -> None:
    assert isinstance(FakeController(), UiController)


def test_all_states_render_and_timers_stop_when_idle(ui) -> None:
    w, bus, _ = ui
    prev = "idle"
    for s in STATES:
        bus.publish(ev.StateChanged(old=prev, new=s, detail=f"detail {s}"))
        prev = s
        pump(0.04)
        assert w.overlay.state == s
        assert w.overlay.status.text() == w.i18n(f"state.{s}")
        assert w.tray.state == s
        w.overlay.grab()  # paints without raising
        if s in ("thinking", "executing", "listening"):
            assert w.overlay.anim_timer.isActive()
    bus.publish(ev.StateChanged(old=prev, new="idle"))
    pump(0.15)
    assert not w.overlay.anim_timer.isActive(), "frame clock must stop when idle"
    bus.publish(ev.StateChanged(old="idle", new="paused"))
    pump(0.1)
    assert not w.overlay.anim_timer.isActive(), "frame clock must stop when paused"


def test_error_state_animates_briefly_then_stops(ui) -> None:
    w, bus, _ = ui
    bus.publish(ev.StateChanged(old="idle", new="error", detail="boom"))
    pump(0.05)
    assert w.overlay.anim_timer.isActive()
    pump(0.8)
    assert not w.overlay.anim_timer.isActive()


def test_audio_levels_drive_waveform_only_in_audio_states(ui) -> None:
    w, bus, _ = ui
    bus.publish(ev.AudioLevel(source="mic", rms=0.2))
    assert w.overlay.waveform.settled  # ignored while idle
    bus.publish(ev.StateChanged(old="idle", new="listening"))
    for _ in range(5):
        bus.publish(ev.AudioLevel(source="mic", rms=0.2))
        pump(0.02)
    assert not w.overlay.waveform.settled
    assert w.overlay.line2.currentWidget() is w.overlay.waveform


def test_events_from_worker_thread_are_queued(ui) -> None:
    w, bus, _ = ui
    t = threading.Thread(target=lambda: bus.publish(ev.StateChanged(old="idle", new="thinking")))
    t.start()
    t.join()
    pump(0.05)
    assert w.overlay.state == "thinking"


def test_transcript_and_captions(ui) -> None:
    w, bus, _ = ui
    bus.publish(ev.TranscriptDelta(role="user", text="Abra o ", turn_id="t1"))
    bus.publish(ev.TranscriptDelta(role="user", text="Bloco de Notas", turn_id="t1"))
    pump()
    assert w.overlay.caption.isVisible()
    assert "Abra o Bloco de Notas" in w.overlay.caption.text()
    # a final event repeating the whole utterance replaces instead of duplicating
    bus.publish(ev.TranscriptDelta(role="user", text="Abra o Bloco de Notas.", final=True, turn_id="t1"))
    pump()
    assert w.overlay.transcript.row_count() == 1
    assert w.overlay.caption.text().count("Bloco") == 1


def test_capture_indicator(ui) -> None:
    w, bus, _ = ui
    bus.publish(ev.CaptureActive(active=True, target="monitor 1"))
    pump()
    assert w.overlay.capture_chip.isVisible()
    bus.publish(ev.CaptureActive(active=False))
    pump()
    assert not w.overlay.capture_chip.isVisible()


def test_approval_flow_calls_controller_with_id(ui) -> None:
    w, bus, ctrl = ui
    bus.publish(ev.StateChanged(old="idle", new="waiting"))
    bus.publish(
        ev.ApprovalRequested(
            request_id="abc123", tool="delete_file", summary="Delete x.txt", risk="high", reasons=("deletes",)
        )
    )
    bus.publish(
        ev.ApprovalRequested(request_id="def456", tool="run_command", summary="git status", risk="high")
    )
    pump()
    card = w.overlay.approval
    assert card.isVisible() and card.current.request_id == "abc123"
    card.approve_btn.click()
    assert ("approve", ("abc123", True)) in ctrl.calls
    assert card.current.request_id == "def456"
    card.deny_btn.click()
    assert ("approve", ("def456", False)) in ctrl.calls
    assert not card.isVisible()
    # a request resolved elsewhere (e.g. by voice) disappears from the card
    bus.publish(ev.ApprovalRequested(request_id="r9", tool="t", summary="s", risk="moderate"))
    bus.publish(ev.ApprovalResolved(request_id="r9", approved=True, by="voice"))
    pump()
    assert card.current is None


def test_history_and_usage(ui) -> None:
    w, bus, _ = ui
    bus.publish(ev.ActionStarted(action_id="a1", tool="open_app", summary="notepad", risk="low"))
    bus.publish(
        ev.ActionFinished(
            action_id="a1", tool="open_app", ok=True, verified=True, message="", duration_ms=120
        )
    )
    bus.publish(ev.ActionStarted(action_id="a2", tool="type_text", summary="hi", risk="moderate"))
    bus.publish(
        ev.ActionFinished(
            action_id="a2", tool="type_text", ok=False, verified=False, message="lost focus", duration_ms=30
        )
    )
    bus.publish(
        ev.UsageUpdate(provider="openai", model="m1", input_tokens=100, output_tokens=10, cost_usd=0.01)
    )
    bus.publish(
        ev.UsageUpdate(
            provider="local", model="m2", input_tokens=50, output_tokens=5, images=2, audio_seconds=1.5
        )
    )
    pump()
    h = w.overlay.history
    assert h.row_count() == 2
    assert h.actions["a1"].icon.text() == "✓"
    assert h.actions["a2"].icon.text() == "✕"
    t = w.overlay.usage.totals
    assert (t.input_tokens, t.output_tokens, t.images) == (150, 15, 2)
    assert t.cost_usd == pytest.approx(0.01)
    assert "US$ 0.0100" in w.overlay.usage._values["usage.cost"].text()


def test_buttons_call_controller(ui) -> None:
    w, bus, ctrl = ui
    o = w.overlay
    o.mic_btn.click()
    o.stop_btn.click()
    o.pause_btn.click()
    bus.publish(ev.StateChanged(old="idle", new="paused"))
    pump()
    o.pause_btn.click()
    o.set_expanded(True, animate=False)
    o.input.setText("  abra a calculadora ")
    o.send_btn.click()
    names = [c[0] for c in ctrl.calls]
    assert ("set_muted", True) in ctrl.calls
    assert "emergency_stop" in names and "pause" in names and "resume" in names
    assert ("submit_text", "abra a calculadora") in ctrl.calls
    assert o.panel.isVisible()
    o.set_expanded(False, animate=False)
    assert not o.panel.isVisible()


def test_emergency_stop_clears_approvals(ui) -> None:
    w, bus, _ = ui
    bus.publish(ev.ApprovalRequested(request_id="x", tool="t", summary="s", risk="high"))
    bus.publish(ev.EmergencyStop(reason="hotkey"))
    pump()
    assert w.overlay.approval.current is None
    assert w.overlay.anim_timer.isActive()  # red flash
    pump(1.0)
    assert not w.overlay.anim_timer.isActive()


def test_settings_roundtrip(ui, tmp_path) -> None:
    w, _, ctrl = ui
    w.config.roles.tools = ModelRef(profile="openai", model="old-model")
    dlg = w.open_settings()
    pump()
    dlg.mode.setCurrentIndex(dlg.mode.findData("local"))
    dlg.theme.setCurrentIndex(dlg.theme.findData("light"))
    dlg.opacity.setValue(80)
    cb, le = dlg.role_widgets["vision"]
    cb.setCurrentIndex(cb.findData("llamacpp"))
    le.setText("qwen-vl")
    dlg.allowed_dirs.addItem("C:/Temp/wingover-tests")
    dlg.allowed_apps.setPlainText("notepad.exe\ncalc.exe\n")
    dlg.budget.setValue(5.5)
    dlg.hotkey_widgets["pause"].setText("ctrl+alt+9")
    # API keys go to the secrets store and are cleared from the widget
    key, _status = dlg.key_widgets["openai"]
    key.setText("sk-test-not-a-real-key")
    dlg._save_key("openai")
    assert key.text() == ""
    assert w._secrets_api.store["openai"] == "sk-test-not-a-real-key"
    # invalid hotkey disables Save
    dlg.hotkey_widgets["show_hide"].setText("ctrl+")
    assert not dlg._validate()
    dlg.hotkey_widgets["show_hide"].setText("ctrl+alt+w")
    assert dlg._validate()
    dlg.accept()
    pump()
    saved = [c[1] for c in ctrl.calls if c[0] == "save_config"][-1]
    assert saved.mode.value == "local"
    assert saved.ui.theme == "light" and saved.ui.opacity == pytest.approx(0.8)
    assert saved.roles.vision.profile == "llamacpp" and saved.roles.vision.model == "qwen-vl"
    assert saved.roles.tools.model == "old-model"
    assert saved.security.allowed_apps == ["notepad.exe", "calc.exe"]
    assert saved.hotkeys.pause == "ctrl+alt+9"
    # no secret ever ends up in the config file
    path = tmp_path / "config.toml"
    saved.save(path)
    text = path.read_text(encoding="utf-8")
    assert "sk-test" not in text
    loaded = AppConfig.load(path)
    assert loaded.security.allowed_dirs == ["C:/Temp/wingover-tests"]
    assert loaded.security.daily_budget_usd == pytest.approx(5.5)
    assert w.palette.name == "light"


@pytest.mark.parametrize(
    ("combo", "ok"),
    [
        ("ctrl+alt+space", True),
        ("ctrl+alt+backspace", True),
        ("win+shift+f5", True),
        ("pause", True),
        ("ctrl+", False),
        ("space", False),
        ("ctrl+ctrl+a", False),
        ("alt+banana", False),
    ],
)
def test_hotkey_validation(combo: str, ok: bool) -> None:
    assert valid_hotkey(combo) is ok


def test_language_switch_retranslates(ui) -> None:
    w, _, _ = ui
    cfg = w.config.model_copy(deep=True)
    cfg.language = "pt-BR"
    w.apply_config(cfg, persist=False)
    assert w.overlay.status.text() == "Pronto"
    assert w.overlay.tab_buttons[0].text() == "Conversa"
