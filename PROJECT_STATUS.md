# Project status — 2026-12-16

**Version 0.1.0 (preview).** End-to-end flow works with a local model on Windows 11: voice in (VAD + local Whisper),
screen understanding (UI Automation + screenshots + OCR), verified actions, spoken replies, approvals, emergency stop,
overlay UI. See [docs/benchmarks/README.md](docs/benchmarks/README.md) for measured numbers and scenario results.

| Area | State |
|---|---|
| Research & architecture | done (report, ADRs, module graph) |
| Security core | done, unit-tested |
| Windows platform | done, tested on real windows |
| Voice | done; echo cancellation pending |
| Providers | done; cloud providers tested with mocks only (no live keys) |
| Agent / tools / executor | done; tested with fake desktop and real local model |
| UI | done; offscreen tests + manual preview |
| Packaging (installer, signing, updates) | not started |
| MCP client | not started |
