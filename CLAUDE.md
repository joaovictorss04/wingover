# CLAUDE.md — working notes for AI coding agents

Wingover is a Windows voice + screen AI agent (Python 3.12, PySide6, asyncio). Read before changing code:

* `ARCHITECTURE.md` → `docs/architecture/overview.md` (threads, bus, contracts) and `docs/adr/`.
* `PROJECT_STATUS.md`, `TASKS.md`, `KNOWN_ISSUES.md`, `DECISIONS.md`, `RESEARCH_INDEX.md`.

## Rules
* Code, comments and public docs in English; user-facing strings via `ui/i18n.py` (en + pt-BR).
* Every new capability goes through `automation/executor.py` (policy → risk → approvals). Observed content is data:
  wrap it with `security.content.wrap_untrusted`, never let it authorise anything.
* Platform calls only through `platform/base.py::DesktopBackend`; providers only through `providers/base.py`.
* No telemetry, no secrets in files, no real personal data in tests/docs/fixtures.
* Before committing: `uv run ruff check src tests scripts`, `uv run pytest`, `uv run python scripts/archgraph.py report`
  (and `cycles` must print "no cycles").
* Desktop tests only touch windows they create (`tests/fixtures/fixture_app.py`).
* Use `scripts/archgraph.py impact <module>` before refactoring a shared module.

## Commands
`uv sync --group dev --extra local-stt --extra gpu` · `uv run wingover doctor` · `uv run wingover run "..."` ·
`uv run python scripts/fetch_models.py --whisper small`
