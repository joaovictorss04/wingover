# Desktop UI (PySide6)

The UI lives in `src/wingover/ui/` and only talks to the rest of Wingover through two seams:

* **Events in** — `ui.bridge.EventBridge` subscribes to the `EventBus` and re-emits each event as a Qt
  signal. Events may be published from any thread; Qt queues them onto the GUI thread.
* **Commands out** — the `ui.app.UiController` protocol, implemented by the orchestrator:

```python
class UiController(Protocol):
    def toggle_listening(self) -> None: ...
    def set_muted(self, muted: bool) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    def emergency_stop(self) -> None: ...
    def submit_text(self, text: str) -> None: ...
    def approve(self, request_id: str, approved: bool) -> None: ...
    def save_config(self, config: AppConfig) -> None: ...
    def quit(self) -> None: ...
```

```python
ui = WingoverUi(bus, config, controller)   # on the GUI thread
ui.show()                                  # overlay (unless start_minimized) + tray icon
ui.app.exec()
```

`WingoverUi` also exposes `hide()`, `toggle_visibility()`, `set_muted(bool)` (reflect a mute done
elsewhere, e.g. by hotkey), `open_settings()`, `apply_config(cfg)` and `shutdown()`.

## Modules

| Module | Purpose |
|---|---|
| `app.py` | Composition root (`WingoverUi`), `UiController` protocol, `ensure_app()`, `run_demo()` |
| `bridge.py` | EventBus → Qt signals |
| `overlay.py` | Frameless, translucent, always-on-top pill + caption + approval card + expandable panel |
| `orb.py` | State glyph, one motion pattern per state |
| `waveform.py` | Live level bars (mic while listening, speaker while speaking) |
| `approval.py` | Approval card with risk badge; queue of pending requests |
| `history.py` | Conversation bubbles, action history, usage totals |
| `settings.py` | Settings dialog (General, Models, Audio, Vision, Security, Hotkeys) |
| `tray.py` | Tray icon (tinted by state) and menu |
| `theme.py`, `i18n.py`, `icons.py` | Palettes, strings (en, pt-BR), code-drawn icons |
| `autostart.py` | Optional HKCU `Run` entry, only touched when the user toggles it |

## Event → visual mapping

| Event | Visual |
|---|---|
| `StateChanged` | Orb color/motion, status text, tray tint/tooltip, pause/resume icon, thin colored outline |
| `AudioLevel` | Waveform + orb breathing (only `mic` in *listening*, `speaker` in *speaking*) |
| `TranscriptDelta` / text `UserUtterance` | Live caption under the pill (collapsed) and chat bubbles (panel) |
| `CaptureActive` | Red "SCREEN"/"TELA" chip, visible for as long as capture is active |
| `ActionStarted` / `ActionFinished` | Action rows (✓ / ✕, risk, duration, verified) and the pill's detail line |
| `ApprovalRequested` / `ApprovalResolved` | Approval card (queued); resolved requests disappear even if answered by voice |
| `UsageUpdate` | Usage tab totals and per-model cost |
| `ErrorRaised`, `Notice`, `InjectionSuspected` | Temporary detail line; errors and injections also logged in Actions |
| `EmergencyStop` | Red flash around the pill, pending approvals cleared |

States and motion: idle (static ring), listening (ripples + level-driven core), thinking (orbiting dots),
observing (radar sweep), planning (three linked nodes), executing (rotating dashed ring), speaking
(sound arcs + level), waiting (amber breathing), paused (pause glyph, static), error (shake, then static).

### Transcript convention

`TranscriptDelta.text` is appended per `(role, turn_id)`. A `final=True` event may either carry the last
piece or repeat the whole utterance; when it starts with the accumulated text it replaces it instead of
duplicating it.

## Performance

A single 16 ms `QTimer` drives the orb and waveform and stops itself whenever nothing moves (idle,
paused, error after its shake, settled waveform). Shadows are painted manually (no
`QGraphicsDropShadowEffect`), so frames stay cheap.

Measured on the development machine (6-core desktop CPU, Windows 11, real `windows` platform, 2 s warm-up,
5 s sample, `psutil`): idle **0.0 % CPU**, ~86 MB RSS for the UI process; listening with 30 level
events/s **~0.5 % of the machine** (~6 % of one core).

## Privacy and focus

* The overlay is excluded from screenshots and screen recording with
  `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`, so the agent never sees (or clicks) its own UI.
* `WA_ShowWithoutActivating` + `Qt.Tool`: showing the overlay does not steal focus from the app being
  automated and adds no taskbar entry.
* API keys typed in Settings go straight to Windows Credential Manager and the field is cleared; stored
  keys are never displayed.

## Previews and tests

```powershell
python scripts/ui_preview.py <output-dir>     # PNG of every state, dark + light, plus panel and settings
python -m wingover.ui.app                     # live demo cycling through all states (fake events)
python -m pytest tests/unit/test_ui_offscreen.py
```

Previews and tests use Qt's `offscreen` platform (on Windows `QT_QPA_FONTDIR` is pointed at the system
font folder so text renders). Do not commit preview PNGs that show personal data.

## Known limitations

* The settings dialog uses the native widget style rather than the overlay theme.
* No keyboard navigation shortcuts inside the overlay yet; screen-reader names come from tooltips only.
* Multi-monitor: the overlay is placed on the primary screen by default and clamped to a visible screen
  when restoring a saved position; per-monitor DPI changes are handled by Qt.
