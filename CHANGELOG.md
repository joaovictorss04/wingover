# Changelog

All notable changes are documented here. The project follows [Semantic Versioning](https://semver.org/) and the
[Keep a Changelog](https://keepachangelog.com/) format.

## [Unreleased]

### Added
- **Live screen** (`vision/live.py`): while idle, the foreground window is fingerprinted twice a second and re-read
  only when it changes; reading starts the moment the user begins to speak, so visual requests start with the
  screen already observed (~30 ms instead of a fresh observation). ~0.4% CPU. Off with `vision.capture = "on_demand"`.
- **Talking over the assistant**: a new utterance while a turn runs cancels it. If the assistant had not answered or
  acted yet and the previous utterance was under 5 s ago, both are merged into one request (a pause mid-sentence);
  otherwise the new one becomes the request, with the old one only as context for corrections.
- Echo filter: transcripts that mostly repeat what the assistant just said are dropped (speakers leaking into the
  mic). Replies under three words always pass, so "sim", "não" and "para" keep working.
- Local model warm-up at start: primes llama.cpp's prompt cache with the system prompt and tools. First word of a
  short answer went from ~2.2 s to ~0.15 s on the reference PC.

### Changed
- Requests that are not about the screen send only the active window's name instead of the element list
  (shorter prompt, faster reply); the model calls `observe_screen` when it needs more.
- faster-whisper loads from the local model folder without contacting Hugging Face, and only once when warm-up and
  the first utterance race.

### Fixed
- UI Automation on windows whose subtree cache fails (seen on a WinUI 3 app with ~27 000 elements): bounded
  level-by-level walk (≤600 nodes, ≤1.2 s), remembered per window; that window went from failing after up to 12 s to
  ~0.34 s. Windows that still fail are skipped for 30 s and covered by OCR/screenshot, logged once.
- Redaction no longer masks negative error codes (HRESULTs) as phone numbers in logs.

## [0.1.0] - 2026-12-16 — first preview

### Added
- Research report on OpenAI Skydive, the Freefall project and the open-source ecosystem; cost model (USD/BRL).
- Architecture (single process, typed event bus, cancellation tree), 8 ADRs, generated module graph (`scripts/archgraph.py`).
- Security core: risk assessment, permission policy (limits, folder sandbox, command allowlist), approvals,
  untrusted-content wrapping and injection scanner, redaction, Credential Manager secrets, budget tracker.
- Windows platform: UI Automation snapshots, SendInput, DPI awareness, window management, PrintWindow/mss capture,
  Windows OCR, global hotkeys, safe app launcher, capture exclusion for the overlay.
- Voice: WASAPI microphone, Silero VAD, segmenter with barge-in, faster-whisper (CUDA/CPU), Windows OneCore TTS,
  sentence-streaming speaker with instant interruption, OpenAI transcription/TTS clients.
- Providers: OpenAI-compatible (OpenAI, OpenRouter, Ollama, LM Studio, llama.cpp), Anthropic, Gemini, OpenAI Realtime;
  pricing table; per-role factory; local/hybrid/cloud defaults.
- Agent: 25 verified tools, executor with policy/approvals on a dedicated automation thread, computer agent loop,
  observation (UIA-first, set-of-marks screenshots, OCR fallback), conversation memory.
- UI: floating overlay with 10 animated states, captions, history, approvals, usage panel, tray, settings.
- Orchestrator, CLI (`wingover`, `doctor`, `run`, `observe`, `say`, `config`, `keys`), redacted rotating logs.
- Tests: unit, security, integration (fake desktop + real Windows fixture window), speech pipeline, local-model e2e.
- CI (lint, tests, import-cycle check, pip-audit, Gitleaks), contribution and security docs.
