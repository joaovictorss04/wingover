"""Settings dialog. Edits a copy of :class:`AppConfig`; API keys go straight to
Windows Credential Manager and are never shown back."""

from __future__ import annotations

import re
from collections.abc import Callable
from types import ModuleType
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wingover.core.config import AppConfig, Mode, ModelRef, ProviderKind
from wingover.ui import theme
from wingover.ui.i18n import I18n

ROLE_NAMES = ("conversation", "reasoning", "vision", "tools", "realtime")
_KEYS = (
    r"[a-z]|[0-9]|f(?:[1-9]|1[0-9]|2[0-4])|space|backspace|enter|return|esc|escape|tab|pause|home|end|insert|"
    r"delete|del|pageup|pagedown|up|down|left|right|print|printscreen|minus|plus|comma|period"
)
HOTKEY_RE = re.compile(rf"^(?:(?:ctrl|alt|shift|win)\+){{1,3}}(?:{_KEYS})$|^(?:pause|f(?:1[3-9]|2[0-4]))$")


def valid_hotkey(text: str) -> bool:
    combo = text.strip().lower().replace(" ", "")
    if not HOTKEY_RE.match(combo):
        return False
    mods = combo.split("+")[:-1]
    return len(mods) == len(set(mods))


def list_audio_devices() -> tuple[list[str], list[str]]:
    """(input names, output names); empty lists when PortAudio is unavailable."""
    try:
        import sounddevice as sd

        apis = {i: a["name"] for i, a in enumerate(sd.query_hostapis())}
        ins, outs = [], []
        for d in sd.query_devices():
            api = apis.get(d["hostapi"], "")
            if "WASAPI" not in api and "MME" not in api:
                continue
            label = f"{d['name']} ({api})"
            if d["max_input_channels"] > 0:
                ins.append(label)
            if d["max_output_channels"] > 0:
                outs.append(label)
        return sorted(set(ins)), sorted(set(outs))
    except Exception:
        return [], []


def _lines(widget: QPlainTextEdit) -> list[str]:
    return [ln.strip() for ln in widget.toPlainText().splitlines() if ln.strip()]


class SettingsDialog(QDialog):
    saved = Signal(object)  # AppConfig

    def __init__(
        self,
        config: AppConfig,
        i18n: I18n,
        parent: QWidget | None = None,
        *,
        secrets_api: ModuleType | Any | None = None,
        device_lister: Callable[[], tuple[list[str], list[str]]] = list_audio_devices,
    ) -> None:
        super().__init__(parent)
        self._cfg = config.model_copy(deep=True)
        self._tr = i18n
        if secrets_api is None:
            from wingover.security import secrets as secrets_api
        self._secrets = secrets_api
        self._devices = device_lister()
        self.setWindowTitle(i18n("settings.title"))
        self.setMinimumSize(560, 520)
        self.setFont(theme.font(9.5))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._scroll(self._general()), i18n("settings.general"))
        self.tabs.addTab(self._scroll(self._models()), i18n("settings.models"))
        self.tabs.addTab(self._scroll(self._audio()), i18n("settings.audio"))
        self.tabs.addTab(self._scroll(self._vision()), i18n("settings.vision"))
        self.tabs.addTab(self._scroll(self._security()), i18n("settings.security"))
        self.tabs.addTab(self._scroll(self._hotkeys()), i18n("settings.hotkeys"))

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs)
        lay.addWidget(self.buttons)
        self._validate()

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _scroll(w: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.Shape.NoFrame)
        sa.setWidget(w)
        return sa

    @staticmethod
    def _combo(items: list[tuple[str, str]], current: str) -> QComboBox:
        cb = QComboBox()
        for label, data in items:
            cb.addItem(label, data)
        idx = cb.findData(current)
        cb.setCurrentIndex(max(0, idx))
        return cb

    @staticmethod
    def _text_list(values: list[str], placeholder: str) -> QPlainTextEdit:
        w = QPlainTextEdit("\n".join(values))
        w.setPlaceholderText(placeholder)
        w.setFixedHeight(84)
        return w

    # ---------------------------------------------------------------- tabs
    def _general(self) -> QWidget:
        c, t = self._cfg, self._tr
        w = QWidget()
        f = QFormLayout(w)
        self.mode = self._combo(
            [("Cloud", Mode.CLOUD.value), ("Hybrid", Mode.HYBRID.value), ("Local", Mode.LOCAL.value)],
            c.mode.value,
        )
        self.language = self._combo([("Português (Brasil)", "pt-BR"), ("English", "en")], c.language)
        self.theme = self._combo([("System", "system"), ("Dark", "dark"), ("Light", "light")], c.ui.theme)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(30, 100)
        self.opacity.setValue(round(c.ui.opacity * 100))
        self.autostart = QCheckBox()
        self.autostart.setChecked(c.ui.start_with_windows)
        self.minimized = QCheckBox()
        self.minimized.setChecked(c.ui.start_minimized)
        self.captions = QCheckBox()
        self.captions.setChecked(c.ui.show_transcript)
        f.addRow(t("settings.mode"), self.mode)
        f.addRow(t("settings.language"), self.language)
        f.addRow(t("settings.theme"), self.theme)
        f.addRow(t("settings.opacity"), self.opacity)
        f.addRow(t("settings.transcript"), self.captions)
        f.addRow(t("settings.autostart"), self.autostart)
        f.addRow(t("settings.minimized"), self.minimized)
        return w

    def _models(self) -> QWidget:
        c, t = self._cfg, self._tr
        w = QWidget()
        v = QVBoxLayout(w)
        roles_box = QGroupBox("Roles")
        rf = QFormLayout(roles_box)
        profiles = [("—", "")] + [(p.name, p.name) for p in c.profiles]
        self.role_widgets: dict[str, tuple[QComboBox, QLineEdit]] = {}
        for role in ROLE_NAMES:
            ref: ModelRef | None = getattr(c.roles, role)
            cb = self._combo(profiles, ref.profile if ref else "")
            le = QLineEdit(ref.model if ref else "")
            le.setPlaceholderText("model id")
            row = QHBoxLayout()
            row.addWidget(cb, 1)
            row.addWidget(le, 2)
            rf.addRow(role.capitalize(), row)
            self.role_widgets[role] = (cb, le)
        self.transcription = QLineEdit(c.roles.transcription)
        self.tts = QLineEdit(c.roles.tts)
        rf.addRow("Transcription", self.transcription)
        rf.addRow("Text-to-speech", self.tts)
        v.addWidget(roles_box)

        self.key_widgets: dict[str, tuple[QLineEdit, QLabel]] = {}
        self.url_widgets: dict[str, QLineEdit] = {}
        for p in c.profiles:
            box = QGroupBox(f"{p.name} ({p.kind.value})")
            bf = QFormLayout(box)
            url = QLineEdit(p.base_url or "")
            url.setPlaceholderText(p.resolved_base_url)
            bf.addRow(t("settings.base_url"), url)
            self.url_widgets[p.name] = url
            if not p.is_local:
                key = QLineEdit()
                key.setEchoMode(QLineEdit.EchoMode.Password)
                status = QLabel()
                save = QPushButton(t("settings.save_key"))
                remove = QPushButton(t("settings.remove_key"))
                save.clicked.connect(lambda _=False, n=p.name: self._save_key(n))
                remove.clicked.connect(lambda _=False, n=p.name: self._remove_key(n))
                row = QHBoxLayout()
                row.addWidget(key, 1)
                row.addWidget(save)
                row.addWidget(remove)
                bf.addRow(t("settings.api_key"), row)
                bf.addRow("", status)
                self.key_widgets[p.name] = (key, status)
                self._refresh_key_status(p.name)
            v.addWidget(box)
        v.addStretch(1)
        return w

    def _audio(self) -> QWidget:
        c, t = self._cfg, self._tr
        ins, outs = self._devices
        w = QWidget()
        f = QFormLayout(w)
        default = t("settings.default_device")
        self.input_device = self._combo([(default, "")] + [(n, n) for n in ins], c.audio.input_device or "")
        self.output_device = self._combo(
            [(default, "")] + [(n, n) for n in outs], c.audio.output_device or ""
        )
        if c.audio.input_device and self.input_device.findData(c.audio.input_device) < 0:
            self.input_device.addItem(c.audio.input_device, c.audio.input_device)
            self.input_device.setCurrentIndex(self.input_device.count() - 1)
        if c.audio.output_device and self.output_device.findData(c.audio.output_device) < 0:
            self.output_device.addItem(c.audio.output_device, c.audio.output_device)
            self.output_device.setCurrentIndex(self.output_device.count() - 1)
        self.vad = QSlider(Qt.Orientation.Horizontal)
        self.vad.setRange(5, 95)
        # higher sensitivity = lower threshold
        self.vad.setValue(round((1.0 - c.audio.vad.threshold) * 100))
        self.barge_in = QCheckBox()
        self.barge_in.setChecked(c.audio.barge_in)
        self.speak_replies = QCheckBox()
        self.speak_replies.setChecked(c.speak_replies)
        self.instant_commands = QCheckBox()
        self.instant_commands.setChecked(c.instant_commands)
        f.addRow(t("settings.input_device"), self.input_device)
        f.addRow(t("settings.output_device"), self.output_device)
        f.addRow(t("settings.vad"), self.vad)
        f.addRow(t("settings.barge_in"), self.barge_in)
        f.addRow(t("settings.speak_replies"), self.speak_replies)
        f.addRow(t("settings.instant_commands"), self.instant_commands)
        return w

    def _vision(self) -> QWidget:
        c, t = self._cfg.vision, self._tr
        w = QWidget()
        f = QFormLayout(w)
        self.capture = self._combo(
            [("On demand", "on_demand"), ("Adaptive", "adaptive"), ("Continuous", "continuous")], c.capture
        )
        self.min_fps, self.max_fps = QDoubleSpinBox(), QDoubleSpinBox()
        for sb, val in ((self.min_fps, c.min_fps), (self.max_fps, c.max_fps)):
            sb.setRange(0.0, 15.0)
            sb.setSingleStep(0.1)
            sb.setDecimals(1)
            sb.setValue(val)
        self.max_fps.setMinimum(0.1)
        fps = QHBoxLayout()
        fps.addWidget(self.min_fps)
        fps.addWidget(self.max_fps)
        self.max_side = QSpinBox()
        self.max_side.setRange(512, 3840)
        self.max_side.setSingleStep(64)
        self.max_side.setValue(c.max_image_side)
        self.som = QCheckBox()
        self.som.setChecked(c.set_of_marks)
        self.ocr = QCheckBox()
        self.ocr.setChecked(c.ocr_fallback)
        self.redact = QCheckBox()
        self.redact.setChecked(c.redact_sensitive_text)
        f.addRow(t("settings.capture"), self.capture)
        f.addRow(t("settings.fps"), fps)
        f.addRow(t("settings.max_side"), self.max_side)
        f.addRow(t("settings.som"), self.som)
        f.addRow(t("settings.ocr"), self.ocr)
        f.addRow(t("settings.redact"), self.redact)
        return w

    def _security(self) -> QWidget:
        s, t = self._cfg.security, self._tr
        w = QWidget()
        f = QFormLayout(w)
        hint = t("settings.one_per_line")
        self.allowed_apps = self._text_list(s.allowed_apps, hint + " (e.g. notepad.exe)")
        self.blocked_apps = self._text_list(s.blocked_apps, hint)
        self.allowed_cmds = self._text_list(s.allowed_commands, hint)
        self.allowed_dirs = QListWidget()
        self.allowed_dirs.addItems(s.allowed_dirs)
        self.allowed_dirs.setFixedHeight(84)
        add, rem = QPushButton(t("settings.add_folder")), QPushButton(t("settings.remove"))
        add.clicked.connect(self._add_folder)
        rem.clicked.connect(
            lambda: [
                self.allowed_dirs.takeItem(self.allowed_dirs.row(i))
                for i in self.allowed_dirs.selectedItems()
            ]
        )
        dirs = QVBoxLayout()
        dirs.addWidget(self.allowed_dirs)
        db = QHBoxLayout()
        db.addWidget(add)
        db.addWidget(rem)
        db.addStretch(1)
        dirs.addLayout(db)
        risks = [("Moderate", "moderate"), ("High", "high"), ("Critical", "critical")]
        self.confirm_at = self._combo(risks, s.confirm_at)
        self.block_at = self._combo(risks[1:], s.block_at)
        self.budget = QDoubleSpinBox()
        self.budget.setRange(0.0, 10000.0)
        self.budget.setDecimals(2)
        self.budget.setValue(s.daily_budget_usd)
        self.keep_history = QCheckBox()
        self.keep_history.setChecked(s.keep_history)
        self.retention = QSpinBox()
        self.retention.setRange(0, 365)
        self.retention.setValue(s.history_retention_days)
        f.addRow(t("settings.allowed_apps"), self.allowed_apps)
        f.addRow(t("settings.blocked_apps"), self.blocked_apps)
        f.addRow(t("settings.allowed_dirs"), dirs)
        f.addRow(t("settings.allowed_cmds"), self.allowed_cmds)
        f.addRow(t("settings.confirm_at"), self.confirm_at)
        f.addRow(t("settings.block_at"), self.block_at)
        f.addRow(t("settings.budget"), self.budget)
        f.addRow(t("settings.keep_history"), self.keep_history)
        f.addRow(t("settings.retention"), self.retention)
        return w

    def _hotkeys(self) -> QWidget:
        h, t = self._cfg.hotkeys, self._tr
        w = QWidget()
        f = QFormLayout(w)
        self.hotkey_widgets: dict[str, QLineEdit] = {}
        for name in ("toggle_listen", "emergency_stop", "pause", "show_hide"):
            le = QLineEdit(getattr(h, name))
            le.textChanged.connect(self._validate)
            f.addRow(t(f"hotkey.{name}"), le)
            self.hotkey_widgets[name] = le
        self.hotkey_error = QLabel()
        self.hotkey_error.setStyleSheet("color:#DC2626")
        f.addRow("", self.hotkey_error)
        f.addRow("", QLabel("ctrl / alt / shift / win + key — e.g. ctrl+alt+space"))
        return w

    # -------------------------------------------------------------- actions
    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self._tr("settings.add_folder"))
        if path and not self.allowed_dirs.findItems(path, Qt.MatchFlag.MatchExactly):
            self.allowed_dirs.addItem(path)

    def _profile(self, name: str) -> Any:
        return self._cfg.profile(name)

    def _refresh_key_status(self, name: str) -> None:
        key, status = self.key_widgets[name]
        try:
            stored = bool(self._secrets.has_api_key(self._profile(name)))
        except Exception:
            stored = False
        status.setText(self._tr("settings.key_stored" if stored else "settings.key_missing"))
        key.setPlaceholderText("••••••••" if stored else "")

    def _save_key(self, name: str) -> None:
        key, _ = self.key_widgets[name]
        value = key.text().strip()
        key.clear()  # never keep the secret in the widget
        if value:
            self._secrets.set_api_key(name, value)
        self._refresh_key_status(name)

    def _remove_key(self, name: str) -> None:
        self._secrets.delete_api_key(name)
        self._refresh_key_status(name)

    def _validate(self) -> bool:
        bad = []
        for name, le in getattr(self, "hotkey_widgets", {}).items():
            ok = valid_hotkey(le.text())
            le.setStyleSheet("" if ok else "border:1px solid #DC2626;")
            if not ok:
                bad.append(name)
        values = [
            le.text().strip().lower().replace(" ", "") for le in getattr(self, "hotkey_widgets", {}).values()
        ]
        dup = len(values) != len(set(values))
        msg = ""
        if bad:
            msg = self._tr("settings.invalid_hotkey")
        elif dup:
            msg = self._tr("settings.invalid_hotkey") + " (duplicate)"
        if hasattr(self, "hotkey_error"):
            self.hotkey_error.setText(msg)
        ok = not bad and not dup
        if hasattr(self, "buttons"):
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(ok)
        return ok

    # ---------------------------------------------------------------- result
    def to_config(self) -> AppConfig:
        c = self._cfg.model_copy(deep=True)
        c.mode = Mode(self.mode.currentData())
        c.language = self.language.currentData()
        c.ui.theme = self.theme.currentData()
        c.ui.opacity = self.opacity.value() / 100
        c.ui.start_with_windows = self.autostart.isChecked()
        c.ui.start_minimized = self.minimized.isChecked()
        c.ui.show_transcript = self.captions.isChecked()
        for role, (cb, le) in self.role_widgets.items():
            prof, model = cb.currentData(), le.text().strip()
            old: ModelRef | None = getattr(c.roles, role)
            if prof and model:
                ref = old.model_copy() if old else ModelRef(profile=prof, model=model)
                ref.profile, ref.model = prof, model
                setattr(c.roles, role, ref)
            else:
                setattr(c.roles, role, None)
        c.roles.transcription = self.transcription.text().strip() or c.roles.transcription
        c.roles.tts = self.tts.text().strip() or c.roles.tts
        for p in c.profiles:
            url = self.url_widgets[p.name].text().strip()
            p.base_url = url or None
        c.audio.input_device = self.input_device.currentData() or None
        c.audio.output_device = self.output_device.currentData() or None
        c.audio.vad.threshold = round(1.0 - self.vad.value() / 100, 2)
        c.audio.barge_in = self.barge_in.isChecked()
        c.speak_replies = self.speak_replies.isChecked()
        c.instant_commands = self.instant_commands.isChecked()
        v = c.vision
        v.capture = self.capture.currentData()
        v.min_fps = self.min_fps.value()
        v.max_fps = max(self.max_fps.value(), v.min_fps, 0.1)
        v.max_image_side = self.max_side.value()
        v.set_of_marks = self.som.isChecked()
        v.ocr_fallback = self.ocr.isChecked()
        v.redact_sensitive_text = self.redact.isChecked()
        s = c.security
        s.allowed_apps = _lines(self.allowed_apps)
        s.blocked_apps = _lines(self.blocked_apps)
        s.allowed_commands = _lines(self.allowed_cmds)
        s.allowed_dirs = [self.allowed_dirs.item(i).text() for i in range(self.allowed_dirs.count())]
        s.confirm_at = self.confirm_at.currentData()
        s.block_at = self.block_at.currentData()
        s.daily_budget_usd = self.budget.value()
        s.keep_history = self.keep_history.isChecked()
        s.history_retention_days = self.retention.value()
        for name, le in self.hotkey_widgets.items():
            setattr(c.hotkeys, name, le.text().strip().lower().replace(" ", ""))
        return AppConfig.model_validate(c.model_dump())

    def accept(self) -> None:
        if not self._validate():
            return
        self.saved.emit(self.to_config())
        super().accept()


__all__ = ["ProviderKind", "SettingsDialog", "list_audio_devices", "valid_hotkey"]
