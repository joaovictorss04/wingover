# Chat / vision providers

Implementations: `src/wingover/providers/{openai_compat,anthropic,gemini,factory,defaults,pricing}.py`.
Tests (HTTP mocked with `httpx.MockTransport`, no network): `tests/unit/test_{openai_compat,anthropic,factory,pricing}.py`.

Accessed 2026-12-16. Evidence: **CONFIRMED** (official doc read on that date), **TRAINING** (known API behaviour
not re-read this session), **PENDING** (needs a live key/server).

## Common contract (agent loop ↔ providers)

* `role="tool"` messages carry **text only**. When a tool produced a screenshot the agent appends a separate
  `role="user"` message (text label + images) right after the tool messages. Only user messages carry images.
* Assistant messages may contain text **and** tool calls.
* `ChatResponse.usage.image_count` = number of images sent in the request (0 if the provider dropped them).
* `on_text` receives streamed text deltas so speech can start before the turn ends; `first_token_ms` and
  `latency_ms` are measured per call.
* Cancellation: `CancelToken` closes the in-flight HTTP stream; tests assert the call aborts in < 1 s.
* Retries: 408/409/425/429/5xx/529 and transport errors, exponential backoff with jitter (cap 8 s), `Retry-After`
  honoured, at most 2 retries, only before the first streamed byte.

## OpenAI-compatible (`OpenAICompatibleChat`)

`POST {base_url}/chat/completions`, `Authorization: Bearer <key>` (omitted when no key).

| Provider | Base URL | Notes |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `max_completion_tokens`; `stream_options.include_usage` for usage in streams (TRAINING) |
| OpenRouter | `https://openrouter.ai/api/v1` | OpenAI schema; optional attribution header `X-Title: Wingover` (no referer is sent, to avoid identifying data) (TRAINING) |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | Official compatibility layer, labelled **beta** by Google (CONFIRMED: https://ai.google.dev/gemini-api/docs/openai) |
| Ollama | `http://127.0.0.1:11434/v1` | OpenAI-compatible; may return tool-call `arguments` as an object (handled) (TRAINING) |
| LM Studio | `http://127.0.0.1:1234/v1` | OpenAI-compatible (TRAINING) |
| llama.cpp `llama-server` | `http://127.0.0.1:8080/v1` | tools need `--jinja`; images need a multimodal projector (`--mmproj`) (TRAINING) |

Message mapping: system → `{"role":"system"}`; user text-only → string content; user with images → parts
`[{"type":"text"},{"type":"image_url","image_url":{"url":"data:…","detail":…}}]`; assistant →
`content` (null when empty) + `tool_calls[{id,type:"function",function:{name,arguments}}]`; tool →
`{"role":"tool","tool_call_id","content"}`.

Streaming: `delta.content` → `on_text`; `delta.tool_calls[index]` fragments are accumulated (id, name, argument
pieces); final usage chunk read when present. Arguments are parsed tolerantly (code fences, empty string,
invalid JSON → `{"_raw", "_error"}` so the agent can ask the model to retry).

**Graceful degradation.** If a server answers 400/404/415/422/500/501 mentioning `stream_options`, tools or
images, the request is retried without that feature and the provider remembers it
(`supports_tools`/`supports_vision` become False; images are replaced by a short note).

## Anthropic (`AnthropicChat`)

`POST https://api.anthropic.com/v1/messages`, headers `x-api-key`, `anthropic-version`, `content-type`.

* `anthropic-version`: default `2023-06-01` (long-supported). The prompt-caching docs on 2026-12-16 show newer dated
  versions (e.g. `2026-10-21`) in examples; configurable through `api_version` (CONFIRMED that the header is required).
* System messages are concatenated into top-level `system` (one text block).
* Turns must alternate; consecutive same-role messages are merged. `tool` messages become `tool_result`
  blocks in the user turn right after the assistant `tool_use` turn, with **tool_result blocks first**, followed by
  any screenshot text/image blocks from the next user message. A conversation starting with an assistant turn is
  prefixed with a minimal user turn.
* Images: `{"type":"image","source":{"type":"base64","media_type","data"}}`.
* Prompt caching (CONFIRMED: https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching): explicit
  breakpoints `cache_control: {"type": "ephemeral"}` on the system block and on the **last tool** definition,
  so the stable prefix (system + tools) is cached across agent steps. 5-minute default TTL; a 1-hour TTL
  (`"ttl": "1h"`) costs 2× base input on write.
* Streaming events handled: `message_start` (usage incl. `cache_read_input_tokens`,
  `cache_creation_input_tokens`), `content_block_start` (text / tool_use id+name), `content_block_delta`
  (`text_delta`, `input_json_delta`), `message_delta` (stop_reason, output_tokens), `message_stop`, `error`, `ping`.
* Usage mapping: `input_tokens` reported = uncached input + cache read + cache creation; `cached_input_tokens`
  = cache read.

## Gemini (`GeminiChat`)

Thin subclass of the OpenAI-compatible client with Gemini's base URL and `max_tokens`. Unsupported parameters
are dropped by the downgrade logic. **Future work:** native Gemini Live API client (bidirectional audio/video
over WebSocket) as a second speech-to-speech provider. Live API pricing on 2026-12-16 (CONFIRMED, pricing page):
audio input $2.50/1M tokens (≈25 audio tokens/s), text output $15.00/1M.

## Default roles per mode (`defaults.py`)

| Role | Cloud | Hybrid | Local |
|---|---|---|---|
| realtime | openai `gpt-realtime-2.1-mini` | — | — |
| tools / vision | openai `gpt-6.1-terra` | openai `gpt-6.1-terra` | llamacpp `qwen3-vl-8b-instruct`* |
| reasoning | openai `gpt-6.2-sol` (effort low) | openai `gpt-6.1-terra` | same local model |
| conversation | openai `gpt-6.1-terra` | openai `gpt-6-luna` | same local model |
| transcription | `openai:gpt-transcribe` | `local:faster-whisper:small` | `local:faster-whisper:small` |
| tts | realtime voice (fallback `windows:auto`) | `windows:auto` | `windows:auto` |

OpenAI and Anthropic model names were taken from the official pricing pages on 2026-12-16. Whether
`gpt-6.1-terra` accepts image input is INFERRED (flagship family) — PENDING live check.
\* Local model name is whatever the local server exposes; llama.cpp accepts any name for its loaded model.

## Prices (USD / 1M tokens, Standard, accessed 2026-12-16)

| Model | Input | Output | Cached input |
|---|---|---|---|
| gpt-6.3-astra | 8.00 | 40.00 | 0.40 |
| gpt-6.2-sol | 2.00 | 10.00 | 0.10 |
| gpt-6.1-terra | 1.00 | 5.00 | 0.05 |
| gpt-6-luna | 0.10 | 0.50 | 0.01 |
| claude-fable-5-2 | 8.00 | 40.00 | 0.20 (hit) |
| claude-opus-5-5 | 4.00 | 20.00 | 0.20 (hit) |
| claude-sonnet-5-5 | 2.00 | 10.00 | 0.10 (hit) |
| claude-haiku-5-5 | 0.10 (≤100k prompt) | 0.50 | 0.01 (hit) |
| gemini-3.8-flash | 0.75 (1.50 from 2027-01-01) | 3.75 | — |
| gemini-3.5-flash-lite | 0.30 | 2.50 | — |

Sources: https://platform.openai.com/docs/pricing · https://docs.anthropic.com/en/docs/about-claude/pricing ·
https://ai.google.dev/gemini-api/docs/pricing
