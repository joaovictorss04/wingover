# Roadmap

| Version | Scope | Status |
|---|---|---|
| v0.1.0 | Research, architecture/ADRs, architecture graph, contracts, security core, overlay UI | done |
| v0.2.0 | Microphone, Silero VAD, local speech recognition (faster-whisper) | done (tested with synthetic pt-BR speech) |
| v0.3.0 | Conversation with AI and spoken replies (Windows voices), OpenAI Realtime client | text+speech done; realtime needs a live key test |
| v0.4.0 | Screen capture, UI Automation tree, set-of-marks screenshots, Windows OCR | done |
| v0.5.0 | Basic Windows automation (apps, windows, click, type, keys, scroll, drag, files) | done |
| v0.6.0 | Planning/execution loop with verification and recovery | done |
| v0.7.0 | Voice interruption (barge-in), emergency stop, realtime execution narration | in progress |
| v0.8.0 | MCP client tools, multiple providers (OpenAI, Anthropic, Gemini, OpenRouter, local) | providers done; MCP pending |
| v0.9.0 | Local models, security hardening, optimisation, AEC | local llama.cpp path tested; AEC pending |
| v1.0.0 | Stable app, signed installer (MSIX/MSI), updates, docs | planned |

Ideas: Freefall protocol v1 compatibility, line-command mode for small local models, Gemini Live, WebRTC transport,
user-input takeover detection (low-level hooks), per-app notes, local audit-log viewer, WindowsAgentArena evaluation.
