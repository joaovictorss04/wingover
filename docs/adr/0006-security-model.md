# ADR-0006: Security model — least privilege, app-enforced approvals, untrusted observed content

Status: accepted (2026-12-16)

## Decision
* Every tool has a base risk; `security.risk.assess` raises it from context (password field, elevated window,
  financial or credential titles, shells, messaging apps, destructive text).
* Policy: LOW/MODERATE run, HIGH asks the user in the Wingover UI (timeout = deny), CRITICAL is blocked.
* Only the user's own utterances are instructions. Observed content is wrapped in random-tag untrusted blocks,
  scanned for injection phrases and never accepted as approval; the model cannot approve.
* Limits: steps per task, actions per minute, wall-clock time, identical-action loop detection, daily budget.
* File tools only inside user-chosen folders; deletes go to the Recycle Bin; shell commands only from an allowlist
  without chaining; `web_fetch` refuses private networks and asks when URLs carry data.
* Emergency stop (hotkey + UI) cancels the root token, stops audio, denies pending approvals, releases held keys.
* Logs and persisted history are redacted; history is off by default; no telemetry code exists.
