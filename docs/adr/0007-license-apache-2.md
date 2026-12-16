# ADR-0007: Apache License 2.0

Status: accepted (2026-12-16)

## Decision
Wingover is licensed under Apache-2.0: permissive like MIT (compatible with Freefall's MIT and our BSD/MIT/Apache
dependencies) plus an explicit patent grant and clear contribution terms. PySide6 (LGPL-3.0) is used as a
dynamically linked library; binary distributions must ship the Qt licence notices and allow replacing Qt.
GPL/AGPL components (Piper, espeak-ng, OmniParser detector weights) are excluded from the core; they may only be
used as separate, user-installed processes. Third-party notices: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
