# Architecture (summary)

Full description: [docs/architecture/overview.md](docs/architecture/overview.md) · generated module graph:
[docs/architecture/module-graph.md](docs/architecture/module-graph.md) · decisions: [docs/adr](docs/adr).

```
 Mic ─► MicStream ─► Silero VAD/Segmenter ─► STT ─┐                 ┌─► Speaker (TTS, sentence streaming) ─► Player
                     (barge-in → interrupt)       ▼                 │
 Hotkeys/UI ──► Session (orchestrator) ──► ComputerAgent ── chat ──► ChatProvider (OpenAI-compat / Anthropic / Gemini / local)
                     │  CancelToken tree          │ tool calls
                     ▼                            ▼
                 EventBus ◄──── ActionExecutor ── policy · risk · approvals ──► Tools ──► DesktopBackend (UIA, SendInput,
                     │                            ▲                                        capture, OCR) on one COM thread
                     ▼                            └── Observer (UIA tree → set-of-marks screenshot → OCR)
                 Overlay UI (Qt thread): orb states, captions, history, approvals, usage, tray, settings
```

Threads: Qt main thread · orchestrator asyncio loop · single automation/COM worker · PortAudio callbacks · hotkey thread.
