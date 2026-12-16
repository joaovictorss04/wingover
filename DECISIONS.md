# Decisions log

Formal records live in [docs/adr](docs/adr). Short log:

| Date | Decision | Why |
|---|---|---|
| 2026-12-16 | Python 3.12 + PySide6 + ctypes/comtypes/WinRT (ADR-0001) | Fast iteration, mature Windows APIs, permissive/LGPL licences |
| 2026-12-16 | Single process, typed event bus, cancellation tree (ADR-0002) | Lowest latency for stop/barge-in; simple to debug |
| 2026-12-16 | Accessibility-first perception (ADR-0003) | UIA is cheaper, faster and more precise than pixels |
| 2026-12-16 | Native tool calling with pydantic validation (ADR-0004) | Works across providers; Freefall's line grammar kept as a future fallback for small models |
| 2026-12-16 | Provider per role; local/hybrid/cloud modes (ADR-0005) | Provider independence and cost control |
| 2026-12-16 | Risk/policy/approvals model (ADR-0006) | Observed content must never authorise actions |
| 2026-12-16 | Apache-2.0 (ADR-0007) | Patent grant, permissive |
| 2026-12-16 | CodeGraph not installed; in-repo `scripts/archgraph.py` instead (ADR-0008) | Telemetry on by default, global config changes, unsigned native addon |
| 2026-12-16 | llama.cpp + Qwen3-VL-8B Q4_K_M as the reference local model | Apache-2.0, vision, fits 12 GB with Whisper |
| 2026-12-16 | `wingover[gpu]` extra with NVIDIA cuBLAS wheel | 8× faster local STT on NVIDIA GPUs |
| 2026-12-16 | Voice pipeline outlives emergency stop | Stop cancels tasks, not listening |
