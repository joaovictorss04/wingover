# Wingover architecture overview

Status: v0.1 design, kept in sync with the code. Decisions are recorded in [`docs/adr`](../adr).

## Goals

* Talk naturally (pt-BR first), interrupt at any time, and have the agent see and act on the Windows desktop.
* Every component replaceable: model providers, speech engines, capture, UI.
* Safe by default: least privilege, explicit approvals, emergency stop, no telemetry.
* Runs fully local, fully cloud, or hybrid.

## Process and threads

Single process for v0.x (ADR-0002). Components talk through a typed `EventBus` whose events are
JSON-serialisable, so the UI can later move to another process (named pipe + JSON-RPC) without
touching producers.

| Thread | Owns | Notes |
|---|---|---|
| Qt main thread | `wingover.ui` | Never blocks; receives events through `ui.bridge` (queued Qt signals). |
| asyncio loop thread | orchestrator, agent loop, providers, network | One loop for all I/O. |
| automation thread | UI Automation (COM, MTA), SendInput, capture, OCR | Single worker so COM objects never cross threads; UIA calls can hang on unresponsive apps, so they never run on the UI thread. |
| PortAudio callback threads | mic capture, speaker playback | Callbacks only copy buffers; heavy work (VAD, STT) runs elsewhere. |
| hotkey thread | `RegisterHotKey` message loop | Emergency stop works even when the UI is busy. |

## Module map

```
src/wingover/
  core/          events, state machine, cancellation tokens, config (TOML), logging
  security/      risk classification, permission policy, approvals, untrusted-content wrapper, redaction, secrets
  platform/      DesktopBackend protocol (base.py), FakeDesktop for tests, windows/ native implementation
  audio/         devices, mic stream, file source, playback (interruptible), resampling, VAD, voice front-end, speaker
  vision/        observation builder (UIA-first, screenshot + set-of-marks, OCR fallback), change detection, image encoding
  automation/    tool registry + JSON schemas, executor (validate → assess → approve → run → verify)
  agents/        computer-use agent loop (observe → plan → act → verify → correct)
  orchestrator/  session: wires voice, agent, state machine, interruptions, emergency stop
  memory/        conversation history (in memory; optional encrypted-at-rest persistence with retention)
  providers/     chat/vision (OpenAI-compatible, Anthropic, Gemini), realtime (OpenAI), STT (faster-whisper, cloud), TTS (Windows, cloud), pricing, factory
  mcp/           MCP client: exposes external MCP tools to the agent through the same policy
  ui/            PySide6 overlay, tray, settings, history, approvals
```

## Key contracts

* `wingover.platform.base.DesktopBackend` — windows, apps, UI Automation snapshot/actions, input, capture, OCR.
* `wingover.providers.base` — `ChatProvider`, `SpeechToText`, `TextToSpeech`, `RealtimeSession`, `Message`/`ToolSpec`/`ToolCall`.
* `wingover.core.events` — every cross-component notification.
* `wingover.core.cancellation.CancelToken` — tree of cancel tokens; the emergency stop cancels the root.
* `wingover.security.policy.PermissionPolicy` + `security.risk.assess` + `security.approvals.ApprovalBroker`.

## Turn lifecycle (cascaded / hybrid mode)

1. Mic frames (16 kHz, 32 ms) → VAD → speech segment. While the assistant speaks, the barge-in
   threshold is stricter; a confirmed barge-in stops playback and cancels the running turn (< 200 ms).
2. Segment → STT (local faster-whisper or cloud) → `UserUtterance`.
3. Fast path: stop words ("pare", "para", "stop", "cancela") cancel immediately without a model call.
4. Orchestrator starts an agent turn with a child `CancelToken`.
5. Agent: builds an observation (foreground window, UIA elements numbered, optional screenshot with
   numbered marks, OCR fallback), wraps it as untrusted content, calls the tools model.
6. Each tool call: validate args → rate/loop limits → risk assessment (tool + args + context) →
   policy (allow / ask / deny) → run on the automation thread → verify the effect → result back to the model.
7. Assistant text is streamed sentence by sentence to TTS so it can narrate while acting.

## Turn lifecycle (cloud realtime mode)

The OpenAI Realtime session (WebSocket) handles listening, turn detection and speech output. The same
tool registry is exposed to it as functions; screen observations are sent as image + text items.
Server-side `speech_started` triggers local playback flush + `response.cancel` + `conversation.item.truncate`.

## Security boundaries

* Instructions only come from the user's utterances. Observed content is wrapped in random-tag
  `<untrusted-…>` blocks and scanned for injection phrases.
* Approvals only come from the UI buttons or the user's voice; the model cannot approve.
* CRITICAL actions (admin tools, password fields, financial contexts, elevated windows) are blocked.
* Our own overlay is excluded from screenshots (`SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`).
* Logs pass through `RedactingFilter`; history is off by default; telemetry does not exist.
