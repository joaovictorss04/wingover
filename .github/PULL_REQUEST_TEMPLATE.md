## What and why

## How it was tested
- [ ] `uv run pytest` (state which markers you ran: desktop / local_models / audio)
- [ ] `uv run ruff check src tests scripts`
- [ ] `uv run python scripts/archgraph.py report` (commit the updated module graph if modules changed)

## Safety and privacy checklist
- [ ] New tools declare a risk level and verification; no new way for observed content to trigger actions
- [ ] No secrets, personal data, real logs, recordings or screenshots in the diff
- [ ] Third-party code/licences recorded in THIRD_PARTY_NOTICES.md
