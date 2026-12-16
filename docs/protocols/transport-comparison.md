# Transport and protocol comparison

How each candidate transport fits Wingover. "Use" says where (or whether) the project uses it today.

| Protocol | Purpose | Strengths | Limits | Use in Wingover |
|---|---|---|---|---|
| **WebSocket** | Full-duplex message stream over one TCP/TLS connection | Simple from Python (`websockets`); bidirectional events; one socket for audio + control; works through most proxies | TCP head-of-line blocking (a lost packet stalls audio); no built-in jitter buffer, echo cancellation or congestion control; base64 audio adds ~33 % overhead | **OpenAI Realtime** client (`openai_realtime.py`): server-to-server style connection from the desktop app |
| **WebRTC** | Real-time media (Opus over SRTP/UDP) + data channels | Lowest latency on lossy networks; built-in jitter buffer, AEC/AGC/NS in browser stacks; Opus compression | Heavy native stack in Python (`aiortc`), ICE/SDP complexity; ephemeral-token flow intended for browsers/mobile | Not in v0.x. Candidate for v0.9+ if WebSocket latency/jitter on home Wi-Fi proves insufficient (needs measurement) |
| **HTTP/1.1–2 + SSE** | Request/response with streamed server events | Universal; easy retries; supported by every chat provider; HTTP/2 multiplexing | One-way streaming; per-turn connection cost unless kept alive | **All chat/vision providers** (OpenAI-compatible, Anthropic, Gemini-compat) via `httpx` streaming + our SSE parser |
| **gRPC** | Typed RPC over HTTP/2 with protobuf, bidi streaming | Strong schemas, efficient binary, bidi streams | Extra codegen/toolchain; few model providers expose it publicly | Not used. Possible for a future out-of-process local inference service, but JSON-RPC over pipes is simpler |
| **JSON-RPC 2.0 / MCP** | Tool/resource protocol between AI apps and tool servers (stdio or Streamable HTTP transports) | Standard ecosystem of tool servers; language-neutral | Tool servers are third-party code: must be permissioned like any action | **MCP client** (`wingover.mcp`, v0.8): external MCP tools are exposed to the agent through the same risk/approval policy |
| **Named pipes (Windows IPC)** | Local inter-process byte streams with Windows ACLs | No network exposure; ACLs restrict to the current user; low latency | Windows-specific; needs framing (e.g. JSON-RPC lines) | Planned for splitting UI and core into separate processes (ADR-0002); not used in v0.x single-process build |
| **In-process EventBus** | Typed events between components | Zero copy, trivial to test | Same process only | **Current** backbone (`core/events.py`); events are JSON-serialisable so they can later travel over a named pipe |

## Operational rules

* **Timeouts:** connect ≤ 10 s; read timeout = profile `timeout_s` (default 60 s) for HTTP; realtime open timeout 15 s.
* **Retries:** exponential backoff with jitter, capped at 8 s, `Retry-After` honoured; never retried after a stream
  started producing output (to avoid duplicate speech/actions).
* **Reconnection:** realtime WebSocket reconnects up to 3 times and re-sends `session.update`; conversation state on
  the server is lost and the orchestrator is notified.
* **Flow control:** mic audio is appended in small frames (20–40 ms); the client never buffers more than the
  WebSocket send queue; playback is flushed locally on barge-in instead of waiting for the server.
* **Authentication:** API keys from environment variables or Windows Credential Manager only; sent solely in
  headers to the configured provider host; never logged (logging passes through `RedactingFilter`).
* **Rate limits:** HTTP 429 is retried with backoff; the daily budget (`BudgetTracker`) blocks further paid calls
  once the configured cap is reached.
