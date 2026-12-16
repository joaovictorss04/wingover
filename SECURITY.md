# Security policy

Wingover controls a real computer, so security reports are a top priority.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub private vulnerability reporting:
<https://github.com/joaovictorss04/wingover/security/advisories/new>. Include steps to reproduce and impact. Do not send
real personal data or secrets; use fictitious examples.

In scope: prompt injection that leads to actions without approval, bypasses of the risk policy / folder sandbox /
command allowlist, emergency-stop failures, leaks of secrets or screen content (logs, history, network), unsafe
dependency or update handling.

## Built-in protections (see docs/security/threat-model.md)

* Only the user's own utterances are instructions; observed content is wrapped as untrusted and scanned.
* Risk levels: low/moderate run, high needs explicit approval in the Wingover UI or by voice, critical is blocked
  (passwords, payments, admin tools, elevated windows).
* Emergency stop hotkey (default `Ctrl+Alt+Backspace`) and button; limits on steps, rate, time, repetition and budget.
* File tools only inside folders the user allows; deletions go to the Recycle Bin.
* API keys in Windows Credential Manager; logs/history redacted; history off by default; **no telemetry**.

## Supported versions

Only the latest release receives fixes while the project is pre-1.0.
