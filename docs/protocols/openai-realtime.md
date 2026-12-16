# OpenAI Realtime API (GA) — how Wingover uses it

Implementation: [`src/wingover/providers/openai_realtime.py`](../../src/wingover/providers/openai_realtime.py)
Protocol test (local test double, not the real API): [`tests/unit/test_realtime_protocol.py`](../../tests/unit/test_realtime_protocol.py)

Sources (accessed 2026-12-16):
* Server/client event reference — https://platform.openai.com/docs/api-reference/realtime-server-events
* Conversations guide — https://platform.openai.com/docs/guides/realtime-conversations
* Realtime guide — https://developers.openai.com/api/docs/guides/realtime
* Pricing — https://platform.openai.com/docs/pricing

Evidence labels: **CONFIRMED** = read in the official reference on the access date; **INFERRED** = our reading;
**PENDING** = needs a live session with a real key.

## Transport and session

| Item | Value | Evidence |
|---|---|---|
| Transport | WebSocket `wss://api.openai.com/v1/realtime?model=<model>` with `Authorization: Bearer <key>` | CONFIRMED (WebRTC and SIP also exist; Wingover uses WebSocket — see transport comparison) |
| Session type | `session.update` → `session: {type: "realtime", model, instructions, output_modalities, audio, tools, tool_choice}` | CONFIRMED |
| Audio format | `{type: "audio/pcm", rate: 24000}` both ways (also `audio/pcmu`, `audio/pcma`); 24 kHz is the only PCM rate | CONFIRMED |
| Output modalities | `["audio"]` (audio + transcript) or `["text"]`, not both | CONFIRMED |
| Voices | alloy, ash, ballad, coral, echo, sage, shimmer, verse, marin, cedar (marin/cedar recommended) | CONFIRMED |
| Output speed | 0.25–1.5, changeable only between turns | CONFIRMED |
| Noise reduction | `audio.input.noise_reduction: {type: near_field | far_field, strength 0..1}` or null | CONFIRMED |
| Input transcription | `audio.input.transcription: {model, language}`; models include `gpt-transcribe`, `gpt-live-transcribe`, `gpt-realtime-whisper`; `whisper-1`/`gpt-4o-*-transcribe` announced for shutdown 2027-02-26 | CONFIRMED |

### Models (as listed in the reference on 2026-12-16)

`gpt-realtime-2.1`, `gpt-realtime-2.1-mini`, `gpt-realtime-2`, `gpt-realtime-1.5`. The original `gpt-realtime`,
`gpt-realtime-mini` and their dated snapshots are deprecated with an announced shutdown on **2027-01-20** — do not
use them as defaults. `parallel_tool_calls` and `reasoning.effort` apply only to reasoning realtime models such as
`gpt-realtime-2`. Wingover default: `gpt-realtime-2.1-mini` (cost); `gpt-realtime-2.1` for best quality.

### Turn detection (`audio.input.turn_detection`)

| Mode | Parameters (defaults) | Evidence |
|---|---|---|
| `server_vad` | `threshold` 0.5, `prefix_padding_ms` 300, `silence_duration_ms` 500, `idle_timeout_ms` (5000–30000, optional), `create_response` true, `interrupt_response` true | CONFIRMED |
| `semantic_vad` | `eagerness` low/medium/high/auto (max timeouts 8 s / 4 s / 2 s; auto = medium), `create_response`, `interrupt_response` | CONFIRMED |
| `null` | client commits the buffer and calls `response.create` itself | CONFIRMED |

Wingover default: `semantic_vad`, eagerness `auto`, `interrupt_response: true`.

## Events used

Client → server

| Event | Use |
|---|---|
| `session.update` | initial configuration (sent right after connect and after every reconnect) |
| `input_audio_buffer.append` | `{audio: base64 pcm16}` mic frames at 24 kHz |
| `conversation.item.create` | user `input_text`; user `input_image` (`image_url` = data URI, PNG/JPEG, `detail` low/high/auto) for screen frames; `function_call_output {call_id, output}` after a tool runs |
| `response.create` | after `send_text`, and once after all tool outputs of a response are posted |
| `response.cancel` | barge-in / user stop |
| `conversation.item.truncate` | `{item_id, content_index: 0, audio_end_ms}` — trims the assistant audio item (and its server-side transcript) to what the user actually heard |

Server → client (GA names; beta names in parentheses are still accepted on receive)

| Event | Handling |
|---|---|
| `session.created`, `session.updated` | mark session ready |
| `input_audio_buffer.speech_started` / `speech_stopped` | `on_speech_started` → orchestrator stops playback (barge-in) and calls `cancel_response(played_ms)` |
| `conversation.item.input_audio_transcription.delta` / `.completed` | user transcript |
| `response.created` | track active response |
| `response.output_audio.delta` (`response.audio.delta`) | base64 pcm16 → `on_audio`; client counts received ms per item for truncation |
| `response.output_audio_transcript.delta` / `.done` (`response.audio_transcript.*`) | assistant transcript |
| `response.output_text.delta` / `.done` | assistant text (text modality) |
| `response.function_call_arguments.done` | `{call_id, name, arguments}` → `on_tool_call` (runs through Wingover's policy/approval pipeline) |
| `response.done` | usage (`input_tokens`, `output_tokens`, `input_token_details.{audio_tokens,cached_tokens}`, `output_token_details.{audio_tokens,text_tokens}`); triggers `response.create` if tools ran |
| `error` | surfaced via `on_error` (a "no active response" error after a late cancel is ignored) |

## Barge-in sequence

1. Server VAD sees speech → `input_audio_buffer.speech_started`. With `interrupt_response: true` the server
   also cancels the in-flight response by itself.
2. Wingover flushes local playback immediately (target < 150 ms from detection) and measures how many ms of the
   current assistant item were actually played.
3. `cancel_response(played_ms)` sends `response.cancel` (if a response is active) and
   `conversation.item.truncate` with `audio_end_ms = min(played_ms, received_ms)` — the reference says an
   `audio_end_ms` beyond the item's audio length is an error, hence the clamp.

## Reconnection

If the socket drops unexpectedly the client reconnects with exponential backoff (max 3 attempts) and re-sends
`session.update`. **Server-side conversation context is lost** on reconnect; the orchestrator is told through
`on_error` and can re-seed context. (INFERRED: sessions also have a maximum duration; PENDING live check.)

## Pricing (USD per 1M tokens, Standard, accessed 2026-12-16)

| Model | Audio in / out / cached | Text in / out / cached | Image in / cached |
|---|---|---|---|
| gpt-realtime-2.1 | 32.00 / 64.00 / 0.40 | 4.00 / 24.00 / 0.40 | 5.00 / 0.50 |
| gpt-realtime-2.1-mini | 10.00 / 20.00 / 0.30 | 0.60 / 2.40 / 0.06 | 0.80 / 0.08 |

## Still to validate with a live key (PENDING)

* End-to-end latency (speech end → first audio delta) on a real connection from Brazil.
* Exact image-token accounting for `input_image` items in `response.done` usage (our cost model folds image
  tokens into text input, slightly under-estimating at the image rate).
* Behaviour of `semantic_vad` with pt-BR speech and the `gpt-transcribe` language hint.
* Session maximum duration and server-initiated close semantics.
