# Changelog

All notable changes are documented here. The project follows [Semantic Versioning](https://semver.org/) and the
[Keep a Changelog](https://keepachangelog.com/) format.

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
