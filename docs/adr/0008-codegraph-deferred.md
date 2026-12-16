# ADR-0008: CodeGraph not installed yet; stdlib architecture graph instead

Status: accepted (2026-12-16) — revisit when upstream issues are resolved

## Context
The legitimate CodeGraph is `colbymchenry/codegraph` (MIT, npm `@colbymchenry/codegraph` 1.6.7, provenance-
verified). Vetting ([research/tooling-codegraph-gitleaks.md](../research/tooling-codegraph-gitleaks.md)) found:
telemetry on by default; installer and `upgrade` modify global agent configuration (MCP registration, permission
auto-allow, prompt hook, global CLAUDE.md); a 37.7 MB unsigned native addon; per-user state in the home folder even
for local-only use; and an open, unresolved Windows report (#3731) of the tool touching password bait files.

## Decision
Do not install CodeGraph on the maintainer's personal machine for now. Use `scripts/archgraph.py` (stdlib `ast`,
repository-only, no network): module map, import graph (Mermaid), cycle detection, coupling table, duplicated
function bodies and reverse-dependency impact analysis, regenerated into
[docs/architecture/module-graph.md](../architecture/module-graph.md) and checked in CI (no cycles allowed).
If CodeGraph is adopted later, use the project-local, telemetry-off, kernel-off procedure from the vetting report,
never the global installer.
