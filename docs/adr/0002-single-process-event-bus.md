# ADR-0002: Single process with a typed, serialisable event bus (IPC-ready)

Status: accepted (2026-12-16)

## Decision
v0.x runs UI, orchestrator, audio and automation in one process with dedicated threads (Qt, asyncio loop,
automation/COM worker, PortAudio callbacks, hotkey loop). Components communicate through `core.events.EventBus`
with frozen dataclass events that serialise to JSON (`Event.to_dict`).

## Consequences
+ Lowest latency and simplest deployment; no local sockets to secure.
+ Moving the UI (or a Freefall-protocol client) out of process later only needs a JSON-RPC bridge over a named pipe.
- A crash in a native call can take the whole app down; mitigated by keeping COM on one worker and time-boxing UIA.
