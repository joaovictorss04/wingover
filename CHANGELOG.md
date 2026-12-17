# Changelog

All notable changes are documented here. The project follows [Semantic Versioning](https://semver.org/) and the
[Keep a Changelog](https://keepachangelog.com/) format.

## [Unreleased]

### Added
- **Instant commands** (`agents/fast_path.py`): "abre o explorador", "fecha as configurações", "minimiza o chrome",
  "fecha essa janela", "vai para downloads" run straight through the executor (same policy, risk and approvals)
  without asking the AI model; anything longer, compound ("… e depois …") or pointing at the screen still goes to
  the model, and a failed instant command falls back to it. Our part takes ~50 ms; File Explorer was on screen
  ~230 ms after the command on the reference PC. Toggle: `instant_commands`.
- **Prediction while you speak** (GPU speech recognition only): live partial transcripts; the app is looked up
  while the sentence is still being said; what was said is transcribed as soon as you pause (150 ms) and reused
  instead of transcribing again; a complete command with an unmistakable target ends the utterance after 220 ms of
  silence instead of 550 ms. "abre o bloco…" never ends early, since "de notas" may follow.
- **Silent mode** (now the default): acts and shows text without speaking. "pode falar" / "fica em silêncio" switch
  it by voice; also in Settings (`speak_replies`).
- Known folders by name (`shell:Downloads`, Documents, Pictures, Music, Videos, Desktop); in an open File Explorer
  the folder opens in place through the address bar instead of clicking through the sidebar.
- **Asks before anything that can install, remove or damage**: clicking buttons labelled install/uninstall/delete/
  remove/format/reset/restore/disable/restart (pt-BR and English), typing winget/msiexec/choco/pip/npm install
  commands, overwriting an existing file, and changing Windows Settings now need the user's "yes".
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
- Windows Settings is no longer blocked outright: closing, minimising and reading it are allowed; changes ask.
- The app index (Start menu + Store apps) is built at start-up and refreshed in the background instead of expiring:
  WhatsApp resolves in ~10 ms instead of ~1.7 s cold.
- Requests that are not about the screen send only the active window's name instead of the element list
  (shorter prompt, faster reply); the model calls `observe_screen` when it needs more.
- faster-whisper loads from the local model folder without contacting Hugging Face, and only once when warm-up and
  the first utterance race.

### Fixed
- The agent no longer loops: an action that already succeeded is not repeated in the same task, and a model that
  says the same sentence twice is stopped (a local model kept closing a window and repeating itself).
- Risk of `window_action`/`focus_window` is judged on the target window, not on whatever is in front.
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
