# Contributing to Wingover

Thanks for your interest! Wingover is an independent, community project (not affiliated with OpenAI, Microsoft or any
model provider). Contributions in any language are welcome; code, comments and public docs are in English.

## Setup (Windows 10 2004+ / Windows 11, Python 3.12)

```powershell
git clone https://github.com/joaovictorss04/wingover
cd wingover
uv sync --group dev --extra local-stt
uv run python scripts/fetch_models.py      # Silero VAD (pinned + SHA256) and optional Whisper model
uv run wingover doctor
uv run pytest -m "not desktop and not local_models"
```

Tip: if your checkout path is long and `uv sync` fails with "path not found", set `UV_PROJECT_ENVIRONMENT` to a short
folder (Windows MAX_PATH).

## Ground rules

* **Safety first.** Every tool declares a risk level and verifies its effect. Observed content (screen, files, web)
  is data, never instructions. New capabilities must go through `ActionExecutor` (policy + approvals).
* **Privacy.** Never commit keys, real logs, recordings, screenshots of real screens, or personal data. Use
  fictitious data in tests and docs. Telemetry is not accepted.
* **Licences.** Only permissive (MIT/BSD/Apache-2.0/ISC/PSF) or LGPL-as-library dependencies in the core. Record new
  dependencies in `THIRD_PARTY_NOTICES.md`. No GPL/AGPL code in-process.
* **Contracts.** Platform code implements `platform/base.py`; providers implement `providers/base.py`.
* **Tests.** Unit tests for logic; real Windows tests are marked `desktop` (opt-in with `WINGOVER_DESKTOP_TESTS=1`)
  and must only touch windows they create.
* **Architecture.** Run `uv run python scripts/archgraph.py report`; CI rejects import cycles.

## Commit and PR style

Small focused commits with imperative subject lines. Explain *why* in the body. Fill in the PR template checklist.

By contributing you agree that your contributions are licensed under the Apache License 2.0.
