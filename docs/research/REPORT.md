# Technical intelligence report — Skydive, Freefall and a Windows-native alternative

Consulted: 2026-12-16. Detailed dossiers (each claim labelled and sourced):
[skydive.md](skydive.md) · [freefall.md](freefall.md) · [ecosystem-agents-windows.md](ecosystem-agents-windows.md) ·
[ecosystem-voice-local-ui.md](ecosystem-voice-local-ui.md) · [providers-costs.md](providers-costs.md) ·
[tooling-codegraph-gitleaks.md](tooling-codegraph-gitleaks.md)

Evidence labels: **CONFIRMED** (primary source or our own test) · **OBSERVED** (public demo/report) ·
**INFERRED** (well-founded conclusion) · **HYPOTHESIS** (not validated) · **PROPOSED** (our design) ·
**UNKNOWN** (not available). Wingover is an independent project and is not affiliated with OpenAI.

## 1. Executive summary

* Skydive is real: a mode of the ChatGPT desktop app for macOS, announced by OpenAI on 2026-12-14 (CONFIRMED). It
  streams the whole desktop as live video plus the user's voice to GPT-6.1 Terra and acts while the user is still
  speaking (CONFIRMED). There is no Windows version yet ("coming soon", no date) and no API (CONFIRMED).
* Freefall (`walidboulanouar/freefall`, MIT, created 2026-12-15) is a legitimate but two-day-old, very high-churn
  project: a Python "brain" plus native clients joined by a versioned WebSocket protocol (CONFIRMED). On Windows it
  is a headless CLI preview — no GUI, overlay, microphone, spoken replies or credential store (CONFIRMED).
* Gap and opportunity: a Windows-first app with voice, overlay, approvals, any-model support and local privacy
  controls (INFERRED). Wingover fills it with a Python 3.12 core, PySide6 UI, UI Automation-first perception,
  native SendInput, local VAD/STT/TTS and a provider-neutral layer (PROPOSED, see ADRs).
* Cost: continuously streamed screen video dominates cloud cost (~US$34/h at 1 fps on `gpt-realtime-2.1`);
  Wingover's hybrid default (local speech + accessibility text + frames only when needed + cheap text model)
  is estimated at ~US$0.05–0.24 per active hour (ESTIMATE, [providers-costs.md](providers-costs.md)).

## 2. Identity and history of Skydive

* Name "Skydive"; mode inside ChatGPT for Mac (macOS 26+); launched Monday 2026-12-14 (CONFIRMED).
* Plans: Pro 100/200/500 outside EEA/UK/CH; Business Premium worldwide; not Plus/Business Standard (CONFIRMED).
* Usage draws on the shared ChatGPT/Codex allowance, including background listening; extra credits priced per
  minute (Default vs "Fastest") (CONFIRMED). Lineage: Operator → ChatGPT agent → Atlas browser → Advanced Voice →
  Realtime API → GPT-6.1 Terra computer use (CONFIRMED as product history; the internal relationship is INFERRED).

## 3. Confirmed features

Voice and text control; live view of the whole desktop; acting while the user speaks; interruption/redirect
mid-task; multi-app control; Default and Fastest modes; confirmation before sending messages or permanently deleting
files; start shortcut (CONFIRMED). Contradictions: whether the shortcut stops or minimises Skydive, and whether user
input always pre-empts the agent (announcement vs Help Center) (CONFIRMED conflict).

## 4. Observable architecture

Local app captures screen continuously and microphone; inference is remote; raw audio/video not retained; flagged
sessions keep text records for 30 days (CONFIRMED / spokesperson). macOS permissions: Screen Recording,
Accessibility, Microphone (OBSERVED).

## 5. Probable architecture

Bidirectional real-time media session (video up, audio up/down, control channel for actions) with server-side
model emitting UI actions executed by the local client; two-tier safety monitor before each action (INFERRED from
system card + transport reports). Transport reported as WebRTC by an OpenAI engineer (INFERRED, strong). An
unofficial client describes H.264 video, Opus audio and a JSON data channel to an undocumented endpoint
(HYPOTHESIS — Wingover must not depend on it).

## 6. Technologies identified

GPT-6.1 Terra (only model; CONFIRMED); continuous video tokens (CONFIRMED); WebRTC (INFERRED); safety probes +
reasoning monitor (CONFIRMED in system card). Public developer equivalents: `gpt-6.1-terra` with the
screenshot-based computer tool, Realtime API (`gpt-realtime-2.1`, `-mini`), `gpt-live-1.1` (CONFIRMED).

## 7. Communication protocols (for our implementation)

See [docs/protocols/transport-comparison.md](../protocols/transport-comparison.md). Summary (PROPOSED):
WebSocket for OpenAI Realtime and future Freefall-protocol compatibility; HTTPS + SSE for chat/vision providers;
MCP (stdio/HTTP) for external tools; in-process event bus now, named pipes + JSON-RPC when UI and core split;
WebRTC deferred (better jitter handling and AEC but heavier dependency).

## 8. Known parameters

Skydive frame rate, resolution, codec and absolute latency: UNKNOWN. "~300 clicks per minute" on Fastest (OBSERVED,
livestream). Realtime API: PCM16 24 kHz, ~600 user / ~1,200 assistant audio tokens per minute, 60-minute sessions
(CONFIRMED). Gemini Live: 16 kHz in / 24 kHz out, ≤1 fps video, audio+video sessions capped at ~2 min without
context compression (CONFIRMED). Wingover's own parameters (PROPOSED, `src/wingover/core/config.py`): 16 kHz/32 ms
frames, Silero VAD threshold 0.5 (barge-in 0.75 / 260 ms), 1280 px max image side, JPEG q70, adaptive capture
0.2–2 fps, 40 steps/task, 90 actions/min, US$2/day default budget.

## 9. Public commands and events

No public Skydive API or event list (CONFIRMED absence). Realtime API client/server events used by Wingover are
documented in [docs/protocols/openai-realtime.md](../protocols/openai-realtime.md).

## 10. Voice interaction

Skydive: audio tokens streamed to the model, interruption supported (CONFIRMED). Wingover: local Silero VAD with a
stricter barge-in mode while speaking, local faster-whisper or cloud STT, Windows OneCore pt-BR voices (Maria,
Daniel) or cloud TTS, sentence-streamed narration; or full speech-to-speech via OpenAI Realtime (PROPOSED).

## 11. Visual understanding

Skydive: continuous video (CONFIRMED). Wingover: UI Automation tree first (numbered elements), screenshot with
set-of-marks when needed, Windows OCR fallback (pt-BR installed), change-gated adaptive capture, overlay excluded
from capture via `WDA_EXCLUDEFROMCAPTURE` (PROPOSED; components tested in `tests/`).

## 12. Computer control

Skydive: clicks, typing, app switching at high speed (CONFIRMED/OBSERVED). Wingover: UIA patterns first (Invoke,
Value, Toggle, ExpandCollapse, SelectionItem), SendInput second (Unicode typing, virtual-desktop coordinates),
verification after every action, Recycle-Bin deletes, elevated windows refused (PROPOSED/CONFIRMED by tests).

## 13. Freefall analysis

See [freefall.md](freefall.md). Key lessons adopted (with MIT attribution where code ideas are adapted): element
table with ids, re-validation of stale targets, safety-gate layering, "confirmation timeout ⇒ deny", release of held
keys on stop, disclosure before first frame, password-field exclusion. Differences: Wingover uses native tool calling
(Freefall streams a line-command grammar — a candidate future mode for small local models) and is Windows-native
end to end.

## 14. Windows compatibility

macOS → Windows mapping validated in [freefall.md §24](freefall.md) and
[ecosystem-agents-windows.md](ecosystem-agents-windows.md): ScreenCaptureKit → WGC/mss; AX → UI Automation;
CGEvent → SendInput; NSPanel → layered top-most tool window; Keychain → Credential Manager; Core Audio → WASAPI
(PortAudio); AVSpeech → OneCore TTS (CONFIRMED available on the test machine). UIPI prevents driving elevated
windows from a normal process (CONFIRMED, Microsoft docs).

## 15. Alternative projects

Tables in the ecosystem dossiers. Most relevant: Microsoft UFO (reference), Windows-MCP (reference; telemetry
opt-out — do not copy as is), OmniParser (AGPL detector weights — avoid in core), UI-TARS / Qwen3-VL (local
grounding), Pipecat/LiveKit (reference), MCP Python SDK (adopted as optional extra) (CONFIRMED licences/status
as of 2026-12-16).

## 16. Recommended dependencies

Pinned in `uv.lock`: PySide6-Essentials (LGPL-3.0, dynamic), numpy, pydantic, httpx, websockets, sounddevice,
mss, Pillow, comtypes, PyWinRT (OCR/TTS), onnxruntime (Silero VAD), keyring, tomli-w; optional faster-whisper and
mcp. Avoid in core: Piper (GPL-3.0), espeak-ng/phonemizer (GPL-3.0), OmniParser detector (AGPL), Porcupine
(proprietary), openWakeWord pre-trained models (CC BY-NC-SA) (CONFIRMED).

## 17. Technical limitations

No video-streaming computer-use API is publicly available (CONFIRMED); UIPI blocks elevated windows; UIA trees of
Chromium/Electron apps can be sparse unless accessibility is enabled; acoustic echo cancellation is not yet built
in (headset recommended); Windows OCR needs language packs; unpackaged apps lack package identity for some WinRT
features (INFERRED from docs).

## 18. Security risks

Prompt injection from on-screen content (top risk, CONFIRMED by vendors); credential/financial misuse; runaway
loops; data leaving the machine; supply chain (CodeGraph findings in
[tooling-codegraph-gitleaks.md](tooling-codegraph-gitleaks.md)). Mitigations: [docs/security](../security).

## 19. Cost estimate

Full tables (USD and BRL, PTAX 5.7868 of 2026-12-15) in [providers-costs.md](providers-costs.md); reproducible with
`python scripts/cost_model.py`. Highlights (ESTIMATE): realtime full model 1 fps ≈ US$34/active h; frame-on-turn
≈ US$8/h (mini ≈ US$1.8/h); hybrid default ≈ US$0.05–0.24/h; local ≈ US$0 API cost.

## 20. Performance estimate

Targets and our measured results: [docs/benchmarks](../benchmarks). Skydive's absolute latency is UNKNOWN; its
whole-task time on OSWorld 2.1 reportedly fell from ~11 to ~2 minutes (CONFIRMED as OpenAI claim; accuracy
"similar", no number published).

## 21. Implementation strategy

Incremental versions v0.1 → v1.0 ([ROADMAP.md](../../ROADMAP.md)); contracts first (`platform/base.py`,
`providers/base.py`), parallel native implementations, real tests on Windows for every component (PROPOSED).

## 22. Opportunities to improve on Skydive

Windows first; any model including fully local; on-device redaction of sensitive text before cloud calls; app-enforced
confirmations and an emergency hotkey; Recycle-Bin deletes; local audit log of actions; published latency and
accuracy numbers; explicit cost meter and daily budget (PROPOSED).

## 23. References

All URLs with access dates are listed at the end of each dossier linked above.
