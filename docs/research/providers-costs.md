# Providers and costs: voice + screen computer-control agent for Windows

Role: Cost Analyst / Provider researcher. Access date for every source: **2026-12-16** (unless stated otherwise).
Evidence labels: **CONFIRMED** (official page), **INFERRED** (derived from official info), **HYPOTHESIS** (assumption), **UNKNOWN**. Every computed number is an **ESTIMATE**: its inputs are listed next to it.

> Prices change often. Re-check the pricing pages before you publish any figure. Some official pages contradict each other, and those conflicts are marked.

---

## 0. TL;DR

- **The main cost driver is screen frames plus re-billing of the context, not voice.** Realtime APIs bill the whole session context again on every response or turn. That is CONFIRMED for both OpenAI and Gemini. Streaming 1 fps 720p frames into `gpt-realtime-2.1` costs about **US$34/active hour** (ESTIMATE). The same experience on a hybrid design costs about **US$0.05–1.00/active hour**.
- **Cheapest viable cloud configuration:** local Silero VAD, local faster-whisper, local Kokoro/Piper/Windows TTS, plus a small cloud vision LLM (`gpt-6-luna` or `claude-haiku-5-5`, each US$0.10 input / US$0.50 output per MTok). Calls happen only on turns or events, with adaptive screenshots and accessibility-tree text. ESTIMATE: **about US$0.05/active hour, about US$0.007 per 15-step task**. At 1 h/day that is about **US$1.6/month (R$9)**.
- **Recommended default:** a hybrid router that sends about 80% of steps to `gpt-6-luna` or `claude-haiku-5-5` and escalates hard steps to `claude-sonnet-5-5` or `gpt-6.1-terra`. ESTIMATE: about **US$0.24/active hour**, or US$7/month at 1 h/day (R$42). Local mode stays a selectable option at zero API cost. Full speech-to-speech (`gpt-realtime-2.1-mini` with frame-on-turn, or `gemini-4-live`) should be an opt-in "premium voice" mode.
- **Subscriptions:**
  - **OpenAI (CONFIRMED):** "Sign in with ChatGPT" with plan usage is officially open to *open-source and locally hosted apps*. It uses the Responses API and supports text and images. Audio, video, native computer use and hosted tools are not supported.
  - **Anthropic (CONFIRMED):** third-party apps may **not** offer claude.ai login or use Pro/Max/Ultra credentials. However, Max, Ultra and Team plans include **US$100, US$200 and up to US$500 per month of API credits** that the user can put in their own API key.
  - **Google (CONFIRMED):** Gemini CLI or Antigravity OAuth must not be reused by third-party software. Google AI Pro and Ultra include **US$10 and US$100 per month of Google Cloud credits**, usable with a Gemini API key.
- **Exchange rate:** USD→BRL **5.7868**, the official BCB PTAX sell rate for 2026-12-15. It was the latest published rate at access time; the 16 Dec PTAX was not yet published. Card payments in Brazil add IOF of about 3.5% (INFERRED from secondary sources) plus the bank spread.

---

## 1. Context: OpenAI Skydive (the product we are replicating)

- **What it is (CONFIRMED, openai.com "Meet Skydive"):** announced and rolling out on 2026-12-14. It is part of the ChatGPT desktop app and runs on **macOS only** for now. OpenAI says "Windows is coming soon".
- **Availability:** Pro users outside the EEA, UK and Switzerland, and all Business Premium users.
- **Model:** the page credits the GPT‑6 model family.
- **Speed claims:** 17× faster response time on the Default tier and 26× on the Fastest tier, compared with existing ChatGPT computer use (GPT‑6.1 Terra). On OSWorld 2.1, average task time is about 2 minutes versus 11.
- **Usage limits (CONFIRMED):** Skydive draws from ChatGPT and Codex usage limits. The maximum weekly use, if the whole allowance went to Skydive, is:
  - Pro 100: 5 h
  - Pro 200: 10 h
  - Pro 500 Default: 25 h
  - Pro 500 Fastest: 2.7 h
  - Business Premium: 5 h
- **API (CONFIRMED absent):** no Skydive API or model is exposed. Neither the announcement nor the developer-forum post mentions API access.
- **Privacy (CONFIRMED):** OpenAI does not store screen images, video or microphone audio. It may keep transcripts, screen text summaries and action records when safety checks flag a concern.
- **Closest API building blocks:**
  - `gpt-live-1.1`: a full-duplex voice model that delegates work to a backend.
  - `gpt-6.1-terra`: supports computer use. INFERRED to be the Skydive baseline family.
  - The Responses `computer` tool.

---

## 2. PART 1: Provider APIs

### 2.1 OpenAI

**Realtime speech-to-speech models.** All are CONFIRMED from the pricing page and model pages. Prices are US$ per 1M tokens.

| Model | Text in / cached / out | Audio in / cached / out | Image in / cached | Context / max out |
|---|---|---|---|---|
| `gpt-realtime-2.1` (latest; reasoning) | 4.00 / 0.40 / 24.00 | 32.00 / 0.40 / 64.00 | 5.00 / 0.50 | 128k / 32k |
| `gpt-realtime-2.1-mini` | 0.60 / 0.06 / 2.40 | 10.00 / 0.30 / 20.00 | 0.80 / 0.08 | 128k / 32k |
| `gpt-realtime-2` | 4.00 / 0.40 / 24.00 | 32 / 0.40 / 64 | 5.00 / 0.50 | – |
| `gpt-realtime-1.5`, `gpt-realtime` | 4.00 / 0.40 / 16.00 | 32 / 0.40 / 64 | 5.00 / 0.50 | – |
| `gpt-realtime-mini` | 0.60 / 0.06 / 2.40 | 10 / 0.30 / 20 | 0.80 / 0.08 | – |

**Realtime technical details:**

- **Modalities (CONFIRMED):** input is text, audio and image; output is text and audio. Function calling and prompt caching are supported.
  - Function flow: define tools in `session.tools`, receive the arguments in `response.done`, send `conversation.item.create` with a `function_call_output`, then send `response.create`.
  - Rate limits on the Build tier: 400 RPM and 200k TPM. The Free tier is not supported.
- **Transport:**
  - CONFIRMED: WebRTC (browser or client, via `/v1/realtime/calls`) and WebSocket (server side) on `v1/realtime`.
  - SIP: CONFIRMED in the "Telephony and SIP" guide. A sideband WebSocket `wss://api.openai.com/v1/realtime?call_id=...` handles server control, and the same pattern works with WebRTC.
  - Recommendation (INFERRED): use WebRTC for client media and WebSocket when the server already has raw PCM.
- **Audio formats:**
  - CONFIRMED: `{"type":"audio/pcm","rate":24000}`, i.e. 24 kHz mono PCM16, for input and output.
  - Mentioned in examples: `audio/pcmu`. G.711 μ-law and A-law are INFERRED to exist; the details are UNKNOWN on the page read.
  - CONFIRMED: base64 chunks of at most 15 MB per `input_audio_buffer.append`.
- **Session limit (CONFIRMED):** a Realtime session lasts at most **60 minutes**.
- **Voices (CONFIRMED):** alloy, ash, ballad, coral, echo, sage, shimmer, verse, marin and cedar. Marin and cedar are recommended. The voice cannot change after the first audio output.
- **VAD (CONFIRMED):**
  - `turn_detection.type`: `server_vad` (the default) or `semantic_vad`.
  - `server_vad` parameters: `threshold` (0–1; the example uses 0.5), `prefix_padding_ms` (example 300) and `silence_duration_ms` (example 500). The page states no defaults.
  - `semantic_vad` parameter: `eagerness` with values `low`, `medium`, `high` or `auto`. `auto` is the default and equals `medium`.
  - `create_response` and `interrupt_response` sit inside `turn_detection` and apply to speech-to-speech sessions. Their defaults are UNKNOWN on the page read.
  - `idle_timeout_ms`: UNKNOWN on the page read.
  - VAD can be disabled; you then commit the buffer manually.
- **Image input (CONFIRMED):** send `input_image` as a base64 data URL (PNG or JPEG) inside `conversation.item.create`.
  - **Image tokens per frame for realtime models: UNKNOWN.** The vision guide's formulas give about 1,104–1,105 tokens for 1280×720 (patch 1.2× or tile 85+170/tile). This model therefore assumes **1,100 tokens per 1280×720 frame** (HYPOTHESIS).
- **Audio tokens (CONFIRMED, realtime-costs guide):**
  - User audio: 1 token per 100 ms, so about **600 tokens/min**.
  - Assistant audio: 1 token per 50 ms, so about **1,200 tokens/min**.
  - That works out to user speech ≈ US$0.019/min and assistant speech ≈ US$0.077/min on `gpt-realtime-2.1` (INFERRED).
- **Billing semantics (CONFIRMED):**
  - "The entire conversation is sent to the model for each Response," so later turns cost more.
  - VAD-filtered silence is not billed.
  - Caching is automatic and works on prefixes. Changing instructions or tools, or deleting old items, lowers the cache hit rate.
  - Truncation can be controlled with `retention_ratio` or `token_limits.post_instructions`, and old items can be removed with `conversation.item.delete`.
  - Consequence (INFERRED): frames are billed only if they are in the conversation when a response is created.

**GPT-Live** (full-duplex voice with a delegated backend):
- **Pricing (CONFIRMED):** `gpt-live-1.1` costs **US$0.05/min active** and US$0.02/min standby. Standby applies to WebRTC sessions while inference is paused. Billing is per second, and backend model and tool usage is billed separately.
- **Endpoint and modalities (CONFIRMED):** endpoint `v1/live/sessions`. Input is audio and text only, **no image input**. Function calling is supported.
- **Deprecation (CONFIRMED):** `gpt-live-1` is deprecated and shuts down on 2027-06-01.
- This is architecturally closest to Skydive's "conversation layer plus delegation layer" (INFERRED).

**Text and vision models for agent steps** (CONFIRMED; input / cached / output per 1M tokens):

| Model | Price | Notes |
|---|---|---|
| `gpt-6.1-terra` | 1.00 / 0.05 / 5.00 | Cache write 1.25 (30-min retention) or 2.50 (12 h). 1.05M context. Computer use supported. Fast mode 2× price. |
| `gpt-6-luna` | 0.10 / 0.01 / 0.50 | Cache write 0.125. Image input supported. Supports the `computer_use` tool and function calling. |
| `gpt-6.2-sol` | 2.00 / 0.10 / 10.00 | – |
| `gpt-6.3-astra` | 8.00 / 0.40 / 40.00 | – |
| `gpt-5.4-mini` | 0.75 / 0.075 / 4.50 | – |
| `gpt-5.4-nano` | 0.20 / 0.02 / 1.25 | – |

**Image tokens for GPT-5.4+ and GPT-6 models (CONFIRMED formula):**
- Tokens = `ceil(w/32) × ceil(h/32)` patches × 1.2.
  - 1280×720 → 1,104 tokens.
  - 1024×576 → 692 tokens.
  - Note: the 1.2 multiplier is listed for gpt-6-astra and gpt-5.x. Applying it to terra and luna is INFERRED.
- `detail` takes `low`, `high`, `original` or `auto`.

**Computer use tool (CONFIRMED):**
- Responses tool `{type:"computer"}` with items `computer_call`, `computer_call_output` and `computer_screenshot`. Return screenshots as base64 PNG with `detail:"original"`.
- Actions: click, double_click, drag, move, scroll, keypress, type, wait and screenshot.
- No separate tool fee: screenshots are billed as image input.
- `computer-use-preview` appears only as a migration link.
- The definition-token overhead of the computer tool is UNKNOWN.

**Transcription and TTS (CONFIRMED):**

| Model | Use | Price |
|---|---|---|
| `gpt-transcribe` | Transcription | US$0.0045/min |
| `gpt-4o-transcribe` | Transcription | US$0.006/min (audio in US$6/M) |
| `gpt-4o-mini-transcribe` | Transcription | US$0.003/min |
| `gpt-4o-transcribe-diarize` | Transcription + diarization | US$0.006/min |
| Whisper | Transcription | US$0.006/min |
| `gpt-live-transcribe`, `gpt-realtime-whisper` | Live transcription | US$0.017/min |
| `gpt-realtime-translate` | Live translation | US$0.034/min |
| `gpt-4o-mini-tts` | TTS | Text in US$0.60/M; audio out US$12/M. Per-minute: UNKNOWN. |
| `tts-1` | TTS | US$15 per 1M characters |
| `tts-1-hd` | TTS | US$30 per 1M characters |

### 2.2 Anthropic (Claude)

**Models and prices (CONFIRMED; US$ per MTok: input / 5-min cache write / 1-h cache write / cache read / output):**

| Model (API ID) | Price | Notes |
|---|---|---|
| `claude-fable-5-2` | 8 / 10 / 16 / 0.20 / 40 | Top tier |
| `claude-opus-5-5` | 4 / 5 / 8 / 0.20 / 20 | Recommended default by Anthropic. Cache read 0.05× base. |
| `claude-sonnet-5-5` | 2 / 2.50 / 4 / 0.10 / 10 | "Best speed and intelligence". Cache read 0.05× base. |
| `claude-haiku-5-5` | 0.10 / 0.125 / 0.20 / 0.01 / 0.50 | For prompts of 100k tokens or less. Above 100k: 0.50 / 0.625 / 1 / 0.05 / 2.50. |
| `claude-haiku-4-5` | 1 / 1.25 / 2 / 0.10 / 5 | Legacy |

**Platform and pricing details (CONFIRMED):**
- All current models: 1M-token context, 128k max output, vision and tool use.
- Price modifiers:
  - Batch API: −50%. Not relevant here.
  - Fast mode: Opus 5.5 at 8/40.
  - `inference_geo:"us"`: 1.1×.
- Claude 4.7+ uses a new tokenizer that produces about 30% more tokens for the same text.
- **There is no free tier.** The minimum credit purchase is US$5.

**Computer use (CONFIRMED):**
- Current tool version: `computer_toolset_20260801` (stable, no beta header). It supports Fable, Mythos, Opus 5/5.5, Sonnet 5/5.5 and Haiku 5.5. The legacy `computer_20251124` (beta header `computer-use-2025-11-24`) is for Opus 4.5–4.8 and Sonnet 4.6.
- The toolset has 17 member tools, including `zoom`.
- Overhead is about **4,520 input tokens** (about 4,590 on Sonnet 5). Disabling `zoom` saves about 410.
- Recommended display: 1024×768 or 1280×720; avoid going above 1920×1080. Screenshots cost about 1,000–1,800 tokens.
- The API **does not downscale** `tool_result` screenshots; it rejects oversized ones. Prune old screenshots in batches (for example, keep the last 3) to keep the cache stable.

**Image token formula (CONFIRMED):** tokens = `⌈w/28⌉ × ⌈h/28⌉`.
- Claude 4.7+ limits: 2,576 px long edge and 4,784 tokens. Earlier models: 1,568 px and 1,568 tokens.
- Examples:
  - 1280×720 → 46×26 = **1,196 tokens** (INFERRED by formula).
  - 1024×576 → **777 tokens**.
  - 1920×1080 → 2,691 tokens (CONFIRMED in the table).

**Prompt caching (CONFIRMED):**
- 5-minute write costs 1.25× base input; 1-hour write costs 2×.
- Read costs 0.1× base, but 0.05× on Opus 5.5 and Sonnet 5.5.
- Automatic caching is enabled with a top-level `cache_control`.
- Tool-use system prompt: 286 tokens on Opus, Sonnet and Haiku 5.5.

### 2.3 Google (Gemini)

**Live API models** (CONFIRMED; paid tier, US$ per 1M tokens):

| Model | Input | Output |
|---|---|---|
| `gemini-4-live` (stable; Dec 2026) | text 0.75; **audio 3.00 (≈ $0.005/min)**; image/video 1.00 (≈ $0.002/min) | text 4.50; **audio 12.00 (≈ $0.018/min)** |
| `gemini-3.8-live`, `gemini-3.8-live-extended-thinking`, `gemini-3.1-flash-live-preview` | Same as above | Same as above |
| `gemini-2.5-flash-native-audio-preview-12-2025` | text 0.50; audio/video 3.00 | text 2.00; audio 12.00 |

**Live API technical details:**
- **Free tier (CONFIRMED):** input and output are free of charge, but data may be used to improve products.
- **`gemini-4-live` (CONFIRMED):**
  - Input limit 131,072 tokens; output limit 65,536.
  - Function calling: NON_BLOCKING and BLOCKING, with scheduling, in MINIMAL thinking mode.
  - `thinkingLevel`: MINIMAL (the default), LOW, MEDIUM or HIGH.
  - **Context caching is not supported.**
- **Formats (CONFIRMED):** input is raw 16-bit PCM, **16 kHz**, little-endian (`audio/pcm;rate=16000`); the API resamples other rates. Output is **24 kHz** PCM.
  - Video is sent as JPEG or PNG frames at **at most 1 FPS**. 2 fps is not possible; at most 1 fps is counted.
  - Transport is a stateful **WebSocket** (WSS). WebRTC is available only through partners. Ephemeral tokens are recommended for client-to-server connections.
- **Session limits (CONFIRMED):**
  - Without compression, audio-only sessions last 15 min and **audio+video sessions only 2 min**.
  - A WebSocket connection lasts about 10 min, which needs session resumption. Resumption handles are valid for 2 h.
  - The client inactivity timeout is 120 s.
  - `contextWindowCompression` with a sliding window removes the time cap.
- **VAD (CONFIRMED):** `realtimeInputConfig.automaticActivityDetection` with:
  - `disabled`, `start_of_speech_sensitivity`, `end_of_speech_sensitivity`, `prefix_padding_ms` and `silence_duration_ms`.
  - For `silence_duration_ms`, the recommended range is 500–800 ms and the server default is about 800 ms.
  - Default `turn_coverage` is `TURN_INCLUDES_AUDIO_ACTIVITY_AND_ALL_VIDEO`, which means **all video frames enter the turn**.
  - `proactive_audio` is always on in 4/3.8 Live. `proactive_video` is available only on `gemini-4-live`.
- **Billing semantics (CONFIRMED, Live best practices):**
  - Billing quote: "The API charges you per turn for all tokens present in the session context window."
  - Audio accumulates at about 25 tokens/s.
  - Use `contextWindowCompression` to cap cost.
  - The per-minute figures on the pricing page therefore **understate** real cost in multi-turn sessions (INFERRED).
- **Frame tokens (CONFIRMED media-resolution page, Gemini 3/4):** video frame = **70 tokens** (default, low or medium) or **280** (high). Image = 1,120 by default (280 low, 560 medium, 1,120 high, 2,240 ultra_high).
  - Whether Live frames use the video or the image tokenization is INFERRED: video.
  - The listed US$0.002/min for video implies about 33 tokens/frame, which does not reconcile with these counts. UNKNOWN.

**Text and vision models (CONFIRMED; input / output per 1M tokens):**

| Model | Price | Notes |
|---|---|---|
| `gemini-3.8-flash` | 0.75 / 3.75 through 2026-12-31; **1.50 / 7.50 from 2027-01-01** | Cache 0.075, rising to 0.15 |
| `gemini-3.6-flash` | Same as 3.8 Flash | – |
| `gemini-3.5-flash-lite` | 0.30 / 2.50 | Cache 0.03 |
| `gemini-3.1-flash-lite` | 0.25 / 1.50 | – |
| `gemini-2.5-flash-lite` | 0.10 / 0.40 | – |
| `gemini-3.1-pro-preview` | 2 / 12 (up to 200k context) | – |
| `gemini-4-neon` | 3 / 15 | – |
| `gemini-4-carbon` | 4 / 20 | – |

- **Free tier (CONFIRMED):** Flash and Flash-Lite are free of charge on the free tier, with rate limits UNKNOWN here.
- **Computer use:** a tool "charged as regular tokens"; the free tier is not available (CONFIRMED).
  - Supported models conflict across pages. The newest page lists gemini-4-carbon, gemini-4-argon, gemini-3.8-flash, gemini-3.5-flash-lite and gemini-3-flash-preview.
  - `gemini-2.5-computer-use-preview-10-2025` is shut down (INFERRED from the models index).
- **Gemini API terms (CONFIRMED):**
  - On unpaid services, Google uses prompts and responses to improve products, and human reviewers may read them. Do not send sensitive data.
  - **In the EEA, CH and UK, only Paid Services may be used** in apps offered to users.
  - Users must be 18 or older.
  - The services are "not for consumer use"; they are for developers building professional or business products.
  - Implication (INFERRED): a screen-reading agent should **not** default to the free tier, because screens contain personal data.

### 2.4 OpenRouter (CONFIRMED)

- **Pricing model:** inference is a pass-through of provider prices ("no markup on inference pricing").
- **Fees on buying credits:**
  - Card: **5.5% (minimum US$0.80)**.
  - Crypto: 5%.
  - BYOK: free up to US$25,000 per month of list-price usage, then 5%.
- **Free models:** 50 requests/day, or 1,000/day after buying US$10 or more in credits.
- **API:** OpenAI-compatible at `https://openrouter.ai/api/v1` (`/chat/completions`, `/responses`, `/completions`). The `Authorization: Bearer` header is required. `HTTP-Referer` and `X-OpenRouter-Title` are optional.
- **Models and routing:** model slugs look like `provider/model`, and fallback routing is automatic.
- **Use here (INFERRED):** a single key for many models, with about 5.5% overhead. Realtime audio is not covered (UNKNOWN for OpenRouter).

### 2.5 Local OpenAI-compatible servers

- **Ollama (CONFIRMED, docs.ollama.com):**
  - Base URL `http://localhost:11434/v1/`; the API key is ignored.
  - Endpoints: `/v1/chat/completions`, `/v1/completions`, `/v1/responses` (stateless), `/v1/embeddings`, `/v1/models`, `/v1/audio/speech` and `/v1/audio/transcriptions`.
  - **Tools:** supported. `tool_choice` is not supported.
  - **Vision:** supported via `image_url` with **base64 data URIs only**.
  - Streaming and `response_format` are supported.
  - Known issues (INFERRED from GitHub issues, mixed age): images inside tool results on `/v1` can return a misleading 400 error, and tool calls may be dropped when streaming. Treat these as risks to test.
- **LM Studio (CONFIRMED):**
  - Base URL `http://localhost:1234/v1`.
  - Endpoints: `/v1/models`, `/v1/responses`, `/v1/chat/completions` (text and images), `/v1/embeddings` and `/v1/completions`.
  - **Tool calling** works on `/v1/chat/completions` and `/v1/responses`. Support is "native" for Qwen2.5, Llama 3.1/3.2 and Ministral, and default (prompt-injected) for other models.
  - Headless operation via the `llmster` daemon (`lms daemon up`, `lms server start`). Authentication is off by default, with an optional bearer token.

### 2.6 Optional cloud speech components (CONFIRMED)

- **Deepgram:**
  - Streaming STT, pay-as-you-go:
    - Nova-3 monolingual **US$0.0048/min**; multilingual US$0.0058.
    - Flux English US$0.0065; multilingual US$0.0078.
    - Prices are labelled promotional; the "was" prices are about 60% higher.
  - TTS Aura-2: US$0.030 per 1K characters.
  - Voice Agent API: US$0.075/min (standard).
  - Free credit: **US$200**, no card required.
- **ElevenLabs:**
  - TTS: Flash/Turbo **US$0.04 per 1K characters**; Multilingual v2/v3 and v4 US$0.08 per 1K characters.
  - Plans: Free 10k characters; Starter US$6; Creator US$22 (275k characters); Pro US$99.
  - Scribe realtime STT: US$0.22/h.
  - Agents: US$0.08/min plus LLM.

---

## 3. PART 2: Subscriptions vs API billing

**Key distinction:**
- **App subscriptions** (ChatGPT Plus/Pro, Claude Pro/Max/Ultra, Google AI Pro/Ultra) pay for the vendor's own apps under consumer terms, with usage *allowances*.
- **API billing** is pay-per-token under developer or commercial terms, through an API key.
- A third-party app can use a subscription **only** through a mechanism the vendor publishes. Never use cookies, scraped session tokens, or reused CLI OAuth tokens.

| Vendor | Official way to use a consumer plan in a third-party desktop app? | Constraints (CONFIRMED unless marked) |
|---|---|---|
| **OpenAI** | **Yes (preview): "Sign in with ChatGPT" (SIWC) with ChatGPT plan usage**, documented for **open-source and locally hosted apps**. Commercial or remotely hosted apps must apply through an interest form ("limited set of partners"). The older Codex CLI "Sign in with ChatGPT" is separate and official for Codex itself. | <ul><li>Plans: Go, Plus, Pro and Business. Requests draw from the ChatGPT Work and Codex allowance.</li><li>Users set a per-app weekly cap. Optional paid credits after the limit, if the user opts in.</li><li>Flow: browser OAuth with PKCE, loopback redirect, per-user client ID.</li><li>Inference: `POST https://api.openai.com/v1/responses` with `store:false` and `stream:true`. Never point at `backend-api`.</li><li>**Supported:** text, images and files.</li><li>**Not supported:** audio/video input, the transcription API, Files upload, **native computer use**, image generation, file search, Code Interpreter and hosted MCP.</li><li>Consequence (INFERRED): SIWC can drive the *text+vision brain* of our hybrid with our own client-side action executor, but not Realtime voice.</li><li>Apps receive only name, email and avatar; no chats.</li></ul> |
| **Anthropic** | **No for claude.ai login.** "Anthropic does not permit third-party developers to offer Claude.ai login into their own applications, or to route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users." The Agent SDK must use API keys. **But:** Max, Ultra and Team plans include monthly **API credits** (US$100, US$200, up to US$500 pooled). The user claims them in their own Console organization and pastes their own API key into our app. | <ul><li>Credits cover the Claude API, the Agent SDK and Managed Agents. They do not cover Claude Code.</li><li>Credits expire each cycle, with no rollover. Pro is not eligible. Users can claim after 7 days on the plan.</li><li>Grey area (INFERRED, ask Anthropic before relying on it): an end user may sign in to the **unmodified Claude Code binary** with their own subscription, even where a platform hosts it. Wrapping it as our agent's brain is not recommended, because of latency and the "ordinary, individual usage" clause.</li></ul> |
| **Google** | **No for consumer OAuth.** Quote: "Directly accessing the services powering Gemini CLI … using third-party software … is a violation" and can lead to suspension. Antigravity CLI terms (Section 6) are similar (INFERRED from forum summaries). **But:** Google AI Pro and Ultra include monthly **Google Cloud credits: US$10 (Pro) and US$100 (Ultra)** (blog.google, 2026-01-27). After activation through the Google Developer Program, they are usable for the Gemini API via AI Studio or Vertex with the user's own API key. | <ul><li>Gemini CLI was replaced by the Antigravity CLI for unpaid and Google One users on 2026-06-18.</li><li>Paid API data is not used for training; free-tier data is.</li><li>A US$5 Cloud prepayment may be needed (INFERRED from secondary sources).</li></ul> |

**Recommendation:**
- Offer **"Bring your own API key"** for OpenAI, Anthropic, Google and OpenRouter. In onboarding, point Max/Ultra/Team and Google AI Pro/Ultra subscribers to the API credits their plan already includes.
- Implement **SIWC with plan usage** as an optional login for the hybrid text+vision brain, while the project stays open source and runs locally. Respect the preview limitations and UI/UX guidelines.
- Never scrape cookies or session tokens, and never reuse CLI OAuth tokens.

**Consumer plan prices, for reference (CONFIRMED):**
- **Claude:** Pro US$20/month (US$17/month on annual billing); Max US$100; Ultra US$200.
- **ChatGPT (BRL page as served):** Go R$39.99; Plus R$99.90; Pro "from R$525". The Pro tiers appear as R$525, R$999.90 and R$2,600; mapping these to Pro 100/200/500 is INFERRED. Skydive is listed under Pro.

---

## 4. PART 3: Cost model

### 4.1 Exchange rate
- **USD→BRL = 5.7868.** This is the Banco Central do Brasil PTAX sell rate for **2026-12-15**, from the BCB Olinda PTAX OData API, accessed 2026-12-16. The PTAX for 2026-12-16 was not yet published; the API returned an empty result.
  - Recent context (CONFIRMED, same API): 12-10 5.7344; 12-11 5.7407; 12-14 5.7686; 12-15 5.7868.
- A Brazilian card adds IOF of about **3.5%** (INFERRED from several secondary sources; the decree was not read) plus the issuer's spread. Effective rate ≈ 5.79 × 1.035 ≈ **5.99** before spread.

### 4.2 Formulas and assumptions

**General:** monthly cost = (cost per active minute) × (active minutes/day) × 30. The "24 h" column assumes continuous *active* use; it is an upper bound.

**(a) OpenAI Realtime.** The cost per active minute is:

```
cost/min = R × [ C_text·(h·p_tc + (1−h)·p_t) + C_aud·(h·p_ac + (1−h)·p_a) + C_img·(h_img·p_ic + (1−h_img)·p_i) ]   (context re-billed per response)
         + (600·d_u)·p_a + N_frames·I·p_i + R·100·p_t                                                          (new input)
         + (1200·d_a)·p_ao + R·80·p_to                                                                         (output)
```

where:

- `C_aud = W_a · (600·d_u + 1200·d_a)` is the audio kept in context.
- `C_img = frames retained × I`, capped at a 120k-token context.
- In **streamed** mode, `N_frames = 60·fps` (every frame ends up in at least one response) and the app keeps frames from the last `W_img` seconds.
- In **frame-on-turn** mode, `N_frames = R`: one fresh frame is attached per response and the previous 2 are kept.

| Parameter | Base case | Always-streaming worst case |
|---|---|---|
| d_u, user speaks (CONFIRMED that silence is not billed when VAD is on) | 0.30 | **1.00** (VAD off, noisy room or open mic) |
| d_a, assistant speaks | 0.30 | 0.50 |
| R, responses/min (turns + tool-call follow-ups) | 4 | 6 |
| C_text (instructions + tool schemas + transcript) | 3,000 | 6,000 |
| W_a, audio history window | 2 min | 10 min |
| W_img, frame retention (streamed) | 10 s | 60 s |
| h, cache hit rate for text/audio | 0.8 | 0.5 |
| h_img, cache hit rate for images (sliding frames break prefix caching) | 0.3 | 0.1 |
| I, tokens per 1280×720 frame | 1,100 | 1,100 |

All parameters are HYPOTHESES except the token rates and prices.

**(a) Gemini Live.** No caching (CONFIRMED). Every turn bills the whole context:

```
cost/min = R × [ C_text·p_t + W·(25·60·d_u + 25·60·d_a)·p_a + W·(60·fps·T_v)·p_i ] + (1500·d_a)·p_ao + R·80·p_to
```

- fps is capped at 1.
- T_v = 70 tokens/frame (default) or 280 (high, better for reading UI text).
- W = the retained history window set through compression: base 2 min; worst case 5 min with d_u = 1 and R = 6.
- A "LIST per-min only" row shows the naive figure from the pricing page, without re-billing, for comparison.

**GPT-Live-1.1:** US$0.05/min for connected time plus backend calls, priced as in (b).

**(b) Hybrid** (local Silero VAD, faster-whisper, Kokoro/Piper/Windows TTS; cloud LLM only on turns or events).

Per call:

```
cost/call = 5,000·p_cache_read + (800 + 0.4·I_img)·p_cache_write + (120 + 100)·p_out
```

- Cached prefix: 5,000 tokens (system 1.5k + tools 2k + history 1.5k).
- New input: 800 text tokens (accessibility-tree diff + transcript + tool result).
- A screenshot is attached on 40% of calls (adaptive capture). The 1024×576 downscale costs 692 tokens (OpenAI), 777 (Claude) or 560 (Gemini medium).
- Output: 120 tokens plus 100 reasoning tokens. Keep effort low or minimal.
- Gemini uses implicit caching, so the write rate equals the base rate. Gemini 3.8 Flash uses the **2027 price**, because a month that starts now runs mostly into 2027.
- Base load is L = 3 calls per active minute; heavy agentic load is L = 8. All of these parameters are HYPOTHESES.

**Per task:** a 2-minute desktop task with 15 steps and one 1280×720 screenshot per step.
- The cached prefix is 5,520 tokens (Claude toolset overhead 4,520 + system 1,000); the same value is used for OpenAI, where the tool overhead is UNKNOWN.
- The last 3 screenshots stay in context as cached tokens. Each new screenshot is billed as a cache write.
- Each step adds 150 tokens of history and outputs 300 tokens (including thinking).
- Realtime variants add 2 minutes of voice at a 30/30 duty cycle.

### 4.3 Results (ESTIMATES)

**(a) Cloud speech-to-speech, base duty cycle: USD per month (30 days)**

| Configuration | $/active min | $/active h | 15 min /day | 30 min /day | 1 h /day | 4 h /day | 8 h /day | 24 h /day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-realtime-2.1, 0.2 fps streamed, duty 30/30 | 0.1787 | 10.72 | 80.4 | 161 | 322 | 1,286 | 2,573 | 7,719 |
| gpt-realtime-2.1, 1 fps streamed, duty 30/30 | 0.5712 | 34.27 | 257 | 514 | 1,028 | 4,112 | 8,225 | 24,674 |
| gpt-realtime-2.1, 2 fps streamed, duty 30/30 | 1.0618 | 63.71 | 478 | 956 | 1,911 | 7,645 | 15,289 | 45,868 |
| gpt-realtime-2.1, frame-on-turn (any fps), duty 30/30 | 0.1347 | 8.08 | 60.6 | 121 | 242 | 970 | 1,939 | 5,818 |
| gpt-realtime-2.1-mini, 0.2 fps streamed, duty 30/30 | 0.0374 | 2.24 | 16.8 | 33.7 | 67.3 | 269 | 539 | 1,616 |
| gpt-realtime-2.1-mini, 1 fps streamed, duty 30/30 | 0.1002 | 6.01 | 45.1 | 90.2 | 180 | 721 | 1,443 | 4,329 |
| gpt-realtime-2.1-mini, 2 fps streamed, duty 30/30 | 0.1787 | 10.72 | 80.4 | 161 | 322 | 1,287 | 2,573 | 7,720 |
| gpt-realtime-2.1-mini, frame-on-turn (any fps), duty 30/30 | 0.0304 | 1.82 | 13.7 | 27.3 | 54.6 | 219 | 437 | 1,312 |
| gemini-4-live, 0.2 fps, 70 tok/frame, duty 30/30 | 0.0442 | 2.65 | 19.9 | 39.7 | 79.5 | 318 | 636 | 1,908 |
| gemini-4-live, 1 fps, 70 tok/frame, duty 30/30 | 0.0710 | 4.26 | 32.0 | 63.9 | 128 | 511 | 1,023 | 3,069 |
| gemini-4-live, 0.2 fps, 280 tok/frame, duty 30/30 | 0.0643 | 3.86 | 28.9 | 57.9 | 116 | 463 | 926 | 2,779 |
| gemini-4-live, 1 fps, 280 tok/frame, duty 30/30 | 0.1718 | 10.31 | 77.3 | 155 | 309 | 1,237 | 2,474 | 7,423 |
| gemini-4-live, 2 fps -> capped at 1 fps (API max) | 0.0710 | 4.26 | 32.0 | 63.9 | 128 | 511 | 1,023 | 3,069 |
| gemini-4-live LIST per-min only (no re-billing), 0.2 fps | 0.0089 | 0.53 | 4.00 | 8.01 | 16.0 | 64.1 | 128 | 384 |
| gemini-4-live LIST per-min only (no re-billing), 1 fps | 0.0089 | 0.53 | 4.00 | 8.01 | 16.0 | 64.1 | 128 | 384 |
| gpt-live-1.1 voice + gpt-6.1-terra backend (3 calls/min) | 0.0581 | 3.49 | 26.1 | 52.3 | 105 | 418 | 836 | 2,509 |
| gpt-live-1.1 voice + gpt-6-luna backend (3 calls/min) | 0.0509 | 3.05 | 22.9 | 45.8 | 91.6 | 366 | 733 | 2,198 |

**(a) Cloud speech-to-speech, base duty cycle: BRL per month (30 days, x 5.7868)**

| Configuration | R$/active min | R$/active h | 15 min /day | 30 min /day | 1 h /day | 4 h /day | 8 h /day | 24 h /day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-realtime-2.1, 0.2 fps streamed, duty 30/30 | 1.0339 | 62.04 | 465 | 931 | 1,861 | 7,444 | 14,889 | 44,666 |
| gpt-realtime-2.1, 1 fps streamed, duty 30/30 | 3.3051 | 198.31 | 1,487 | 2,975 | 5,949 | 23,797 | 47,594 | 142,782 |
| gpt-realtime-2.1, 2 fps streamed, duty 30/30 | 6.1441 | 368.65 | 2,765 | 5,530 | 11,059 | 44,238 | 88,476 | 265,427 |
| gpt-realtime-2.1, frame-on-turn (any fps), duty 30/30 | 0.7793 | 46.76 | 351 | 701 | 1,403 | 5,611 | 11,222 | 33,666 |
| gpt-realtime-2.1-mini, 0.2 fps streamed, duty 30/30 | 0.2164 | 12.99 | 97.4 | 195 | 390 | 1,558 | 3,117 | 9,350 |
| gpt-realtime-2.1-mini, 1 fps streamed, duty 30/30 | 0.5798 | 34.79 | 261 | 522 | 1,044 | 4,175 | 8,349 | 25,048 |
| gpt-realtime-2.1-mini, 2 fps streamed, duty 30/30 | 1.0341 | 62.04 | 465 | 931 | 1,861 | 7,445 | 14,890 | 44,671 |
| gpt-realtime-2.1-mini, frame-on-turn (any fps), duty 30/30 | 0.1757 | 10.54 | 79.1 | 158 | 316 | 1,265 | 2,530 | 7,590 |
| gemini-4-live, 0.2 fps, 70 tok/frame, duty 30/30 | 0.2555 | 15.33 | 115 | 230 | 460 | 1,840 | 3,680 | 11,040 |
| gemini-4-live, 1 fps, 70 tok/frame, duty 30/30 | 0.4111 | 24.67 | 185 | 370 | 740 | 2,960 | 5,920 | 17,759 |
| gemini-4-live, 0.2 fps, 280 tok/frame, duty 30/30 | 0.3722 | 22.33 | 167 | 335 | 670 | 2,680 | 5,360 | 16,079 |
| gemini-4-live, 1 fps, 280 tok/frame, duty 30/30 | 0.9944 | 59.66 | 447 | 895 | 1,790 | 7,160 | 14,319 | 42,958 |
| gemini-4-live, 2 fps -> capped at 1 fps (API max) | 0.4111 | 24.67 | 185 | 370 | 740 | 2,960 | 5,920 | 17,759 |
| gemini-4-live LIST per-min only (no re-billing), 0.2 fps | 0.0515 | 3.09 | 23.2 | 46.4 | 92.7 | 371 | 742 | 2,225 |
| gemini-4-live LIST per-min only (no re-billing), 1 fps | 0.0515 | 3.09 | 23.2 | 46.4 | 92.7 | 371 | 742 | 2,225 |
| gpt-live-1.1 voice + gpt-6.1-terra backend (3 calls/min) | 0.3361 | 20.17 | 151 | 303 | 605 | 2,420 | 4,840 | 14,521 |
| gpt-live-1.1 voice + gpt-6-luna backend (3 calls/min) | 0.2945 | 17.67 | 133 | 265 | 530 | 2,120 | 4,240 | 12,720 |

**(a) Cloud speech-to-speech, always-streaming worst case: USD per month (30 days)**

| Configuration | $/active min | $/active h | 15 min /day | 30 min /day | 1 h /day | 4 h /day | 8 h /day | 24 h /day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-realtime-2.1, 0.2 fps, always-streaming | 1.7435 | 104.61 | 785 | 1,569 | 3,138 | 12,553 | 25,106 | 75,318 |
| gpt-realtime-2.1, 1 fps, always-streaming | 3.4489 | 206.94 | 1,552 | 3,104 | 6,208 | 24,832 | 49,664 | 148,993 |
| gpt-realtime-2.1, 2 fps, always-streaming | 4.7617 | 285.70 | 2,143 | 4,286 | 8,571 | 34,284 | 68,569 | 205,706 |
| gpt-realtime-2.1-mini, 0.2 fps, always-streaming | 0.4704 | 28.22 | 212 | 423 | 847 | 3,387 | 6,774 | 20,322 |
| gpt-realtime-2.1-mini, 1 fps, always-streaming | 0.7433 | 44.60 | 334 | 669 | 1,338 | 5,352 | 10,703 | 32,110 |
| gpt-realtime-2.1-mini, 2 fps, always-streaming | 0.9533 | 57.20 | 429 | 858 | 1,716 | 6,864 | 13,728 | 41,184 |
| gemini-4-live, 0.2 fps, always-streaming, 280 tok/frame | 0.3415 | 20.49 | 154 | 307 | 615 | 2,459 | 4,917 | 14,751 |
| gemini-4-live, 1 fps, always-streaming, 280 tok/frame | 0.7447 | 44.68 | 335 | 670 | 1,340 | 5,362 | 10,723 | 32,169 |
| gemini-4-live, 2 fps requested -> capped 1 fps | 0.7447 | 44.68 | 335 | 670 | 1,340 | 5,362 | 10,723 | 32,169 |

**(a) Cloud speech-to-speech, always-streaming worst case: BRL per month (30 days, x 5.7868)**

| Configuration | R$/active min | R$/active h | 15 min /day | 30 min /day | 1 h /day | 4 h /day | 8 h /day | 24 h /day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-realtime-2.1, 0.2 fps, always-streaming | 10.0892 | 605.35 | 4,540 | 9,080 | 18,161 | 72,642 | 145,284 | 435,852 |
| gpt-realtime-2.1, 1 fps, always-streaming | 19.9582 | 1197.49 | 8,981 | 17,962 | 35,925 | 143,699 | 287,398 | 862,195 |
| gpt-realtime-2.1, 2 fps, always-streaming | 27.5551 | 1653.31 | 12,400 | 24,800 | 49,599 | 198,397 | 396,794 | 1,190,381 |
| gpt-realtime-2.1-mini, 0.2 fps, always-streaming | 2.7222 | 163.33 | 1,225 | 2,450 | 4,900 | 19,600 | 39,199 | 117,598 |
| gpt-realtime-2.1-mini, 1 fps, always-streaming | 4.3012 | 258.07 | 1,936 | 3,871 | 7,742 | 30,969 | 61,937 | 185,812 |
| gpt-realtime-2.1-mini, 2 fps, always-streaming | 5.5167 | 331.00 | 2,483 | 4,965 | 9,930 | 39,720 | 79,441 | 238,322 |
| gemini-4-live, 0.2 fps, always-streaming, 280 tok/frame | 1.9760 | 118.56 | 889 | 1,778 | 3,557 | 14,227 | 28,454 | 85,362 |
| gemini-4-live, 1 fps, always-streaming, 280 tok/frame | 4.3092 | 258.55 | 1,939 | 3,878 | 7,757 | 31,026 | 62,052 | 186,157 |
| gemini-4-live, 2 fps requested -> capped 1 fps | 4.3092 | 258.55 | 1,939 | 3,878 | 7,757 | 31,026 | 62,052 | 186,157 |

**(b) Hybrid: local VAD/STT/TTS + cloud LLM on turns: USD per month (30 days)**

| Configuration | $/active min | $/active h | 15 min /day | 30 min /day | 1 h /day | 4 h /day | 8 h /day | 24 h /day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6.1-terra, 3 calls/min | 0.0081 | 0.49 | 3.64 | 7.28 | 14.6 | 58.2 | 116 | 349 |
| gpt-6-luna, 3 calls/min | 0.0009 | 0.05 | 0.40 | 0.80 | 1.59 | 6.36 | 12.7 | 38.2 |
| claude-haiku-5-5, 3 calls/min | 0.0009 | 0.05 | 0.40 | 0.81 | 1.61 | 6.46 | 12.9 | 38.7 |
| claude-sonnet-5-5, 3 calls/min | 0.0164 | 0.99 | 7.39 | 14.8 | 29.6 | 118 | 237 | 710 |
| gemini-3.8-flash (2027 price), 3 calls/min | 0.0118 | 0.71 | 5.31 | 10.6 | 21.3 | 85.0 | 170 | 510 |
| gemini-3.5-flash-lite, 3 calls/min | 0.0030 | 0.18 | 1.36 | 2.72 | 5.44 | 21.8 | 43.5 | 131 |
| gpt-6-luna, heavy agentic 8 calls/min | 0.0024 | 0.14 | 1.06 | 2.12 | 4.24 | 17.0 | 33.9 | 102 |
| claude-haiku-5-5, heavy agentic 8 calls/min | 0.0024 | 0.14 | 1.08 | 2.15 | 4.30 | 17.2 | 34.4 | 103 |
| gpt-6.1-terra, heavy agentic 8 calls/min | 0.0216 | 1.29 | 9.71 | 19.4 | 38.8 | 155 | 311 | 932 |
| claude-sonnet-5-5, heavy agentic 8 calls/min | 0.0438 | 2.63 | 19.7 | 39.4 | 78.9 | 315 | 631 | 1,893 |
| router: 80% gpt-6-luna + 20% claude-sonnet-5-5, 3 calls/min | 0.0040 | 0.24 | 1.80 | 3.59 | 7.19 | 28.8 | 57.5 | 173 |
| add-on: Deepgram Nova-3 STT (speech-gated 30%) | 0.0014 | 0.09 | 0.65 | 1.30 | 2.59 | 10.4 | 20.7 | 62.2 |
| add-on: ElevenLabs Flash TTS (30% speaking) | 0.0120 | 0.72 | 5.40 | 10.8 | 21.6 | 86.4 | 173 | 518 |

**(b) Hybrid: local VAD/STT/TTS + cloud LLM on turns: BRL per month (30 days, x 5.7868)**

| Configuration | R$/active min | R$/active h | 15 min /day | 30 min /day | 1 h /day | 4 h /day | 8 h /day | 24 h /day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6.1-terra, 3 calls/min | 0.0468 | 2.81 | 21.1 | 42.1 | 84.2 | 337 | 674 | 2,022 |
| gpt-6-luna, 3 calls/min | 0.0051 | 0.31 | 2.30 | 4.60 | 9.21 | 36.8 | 73.6 | 221 |
| claude-haiku-5-5, 3 calls/min | 0.0052 | 0.31 | 2.33 | 4.67 | 9.34 | 37.4 | 74.7 | 224 |
| claude-sonnet-5-5, 3 calls/min | 0.0951 | 5.70 | 42.8 | 85.6 | 171 | 685 | 1,369 | 4,108 |
| gemini-3.8-flash (2027 price), 3 calls/min | 0.0683 | 4.10 | 30.7 | 61.5 | 123 | 492 | 984 | 2,952 |
| gemini-3.5-flash-lite, 3 calls/min | 0.0175 | 1.05 | 7.87 | 15.7 | 31.5 | 126 | 252 | 755 |
| gpt-6-luna, heavy agentic 8 calls/min | 0.0136 | 0.82 | 6.14 | 12.3 | 24.5 | 98.2 | 196 | 589 |
| claude-haiku-5-5, heavy agentic 8 calls/min | 0.0138 | 0.83 | 6.23 | 12.5 | 24.9 | 99.6 | 199 | 598 |
| gpt-6.1-terra, heavy agentic 8 calls/min | 0.1248 | 7.49 | 56.2 | 112 | 225 | 899 | 1,797 | 5,392 |
| claude-sonnet-5-5, heavy agentic 8 calls/min | 0.2536 | 15.21 | 114 | 228 | 456 | 1,826 | 3,651 | 10,954 |
| router: 80% gpt-6-luna + 20% claude-sonnet-5-5, 3 calls/min | 0.0231 | 1.39 | 10.4 | 20.8 | 41.6 | 166 | 333 | 998 |
| add-on: Deepgram Nova-3 STT (speech-gated 30%) | 0.0083 | 0.50 | 3.75 | 7.50 | 15.0 | 60.0 | 120 | 360 |
| add-on: ElevenLabs Flash TTS (30% speaking) | 0.0694 | 4.17 | 31.2 | 62.5 | 125 | 500 | 1000 | 3,000 |

**(b) per-call cost**

| Model | cost per call (USD) | per 1,000 calls (USD) |
|---|---:|---:|
| gpt-6.1-terra | 0.002696 | 2.70 |
| gpt-6-luna | 0.000295 | 0.29 |
| claude-haiku-5-5 | 0.000299 | 0.30 |
| claude-sonnet-5-5 | 0.005477 | 5.48 |
| claude-opus-5-5 | 0.010954 | 10.95 |
| gemini-3.8-flash (2027 price) | 0.003936 | 3.94 |
| gemini-3.5-flash-lite | 0.001007 | 1.01 |

**Per-task cost (2-minute task, ~15 screenshots)**

| Configuration | USD per task | BRL per task | tasks per US$10 |
|---|---:|---:|---:|
| Hybrid, claude-haiku-5-5, 15 steps x 1280x720 | 0.0068 | 0.0392 | 1,478 |
| Hybrid, claude-sonnet-5-5, 15 steps x 1280x720 | 0.1214 | 0.7023 | 82 |
| Hybrid, claude-opus-5-5, 15 steps x 1280x720 | 0.2427 | 1.4047 | 41 |
| Hybrid, gpt-6-luna, 15 steps x 1280x720 | 0.0066 | 0.0380 | 1,525 |
| Hybrid, gpt-6.1-terra, 15 steps x 1280x720 | 0.0588 | 0.3401 | 170 |
| Hybrid, gemini-3.8-flash (2027 price), 15 steps x 1280x720 | 0.0900 | 0.5207 | 111 |
| Hybrid, gemini-3.5-flash-lite, 15 steps x 1280x720 | 0.0225 | 0.1302 | 444 |
| Hybrid, claude-haiku-5-5, 15 steps x 1024x576 | 0.0058 | 0.0337 | 1,719 |
| Hybrid, claude-sonnet-5-5, 15 steps x 1024x576 | 0.1040 | 0.6019 | 96 |
| Hybrid, gpt-6.1-terra, 15 steps x 1024x576 | 0.0503 | 0.2908 | 199 |
| Realtime S2S, gpt-realtime-2.1, 2 min voice + 15 frames on turns | 0.3845 | 2.2251 | 26 |
| Realtime S2S, gpt-realtime-2.1-mini, 2 min voice + 15 frames on turns | 0.0768 | 0.4445 | 130 |
| Realtime S2S, gemini-4-live, 2 min voice + 15 frames (280 tok) | 0.1268 | 0.7335 | 79 |
| gpt-live-1.1 (2 min) + gpt-6.1-terra computer use backend | 0.1588 | 0.9188 | 63 |
| Fully local | 0 | 0 | unlimited |

**(c) Local electricity (incremental)**

| Daily use | kWh/month @120 W | BRL/month @R$1.10/kWh | USD/month |
|---|---:|---:|---:|
| 15 min | 0.9 | 0.99 | 0.17 |
| 30 min | 1.8 | 1.98 | 0.34 |
| 1 h | 3.6 | 3.96 | 0.68 |
| 4 h | 14.4 | 15.84 | 2.74 |
| 8 h | 28.8 | 31.68 | 5.47 |
| 24 h | 86.4 | 95.04 | 16.42 |

**Breakdown $/active minute**

| Config (1 fps, base) | context re-bill | new input | of which new frames | output |
|---|---:|---:|---:|---:|
| gpt-realtime-2.1 stream | 0.2031 | 0.3374 | 0.3300 | 0.0307 |
| gpt-realtime-2.1 turn | 0.0746 | 0.0294 | 0.0220 | 0.0307 |
| gpt-realtime-2.1-mini stream | 0.0374 | 0.0548 | 0.0528 | 0.0080 |
| gpt-realtime-2.1-mini turn | 0.0168 | 0.0056 | 0.0035 | 0.0080 |

**Reading the tables:**

1. On `gpt-realtime-2.1` with 1 fps streamed frames, the **new frames alone cost about US$0.33/min, or US$19.8/h**, and the frames re-billed in context add about US$0.20/min.
   - Frame-on-turn (one frame per response) cuts the 1 fps cost from about US$34/h to **about US$8/h** on the full model, and from about US$6/h to **about US$1.8/h** on mini.
   - Because OpenAI bills per response (INFERRED from the CONFIRMED semantics), fps beyond "one frame per response" buys freshness, not understanding.
2. Gemini 4 Live looks very cheap per minute on the list price (about US$0.53/h). With per-turn re-billing of retained context it comes to about **US$2.7–10/h**, depending on resolution. Audio+video needs compression, because sessions are otherwise limited to 2 minutes.
3. The hybrid design is **1–3 orders of magnitude cheaper**:
   - Small models (`gpt-6-luna`, `claude-haiku-5-5`): about **US$0.05/active hour**.
   - Mid-tier models: about US$0.5–1/h.
   - Even 8 h/day of heavy agentic use on a small model costs about US$34/month.
4. Optional cloud speech in the hybrid design:
   - Deepgram STT adds about US$0.09/h.
   - ElevenLabs TTS adds about **US$0.72/h**, which is more than the LLM itself on small models. Prefer local TTS.
5. **Per-task cost** (15-step, 2-minute task):

   | Configuration | Cost per task | Tasks per US$10 |
   |---|---|---|
   | Hybrid, small model | ≈ US$0.006–0.007 | ≈ 1,500 |
   | Hybrid, `gpt-6.1-terra` | ≈ US$0.06 | – |
   | Hybrid, `claude-sonnet-5-5` | ≈ US$0.12 | – |
   | `gemini-4-live` | ≈ US$0.13 | – |
   | GPT-Live + terra backend | ≈ US$0.16 | – |
   | `gpt-realtime-2.1` | ≈ US$0.38 | – |

   For comparison: at Pro 200's 10 h/week Skydive cap, a full month is about 40 h of Skydive.

### 4.4 Main cost drivers (ranked)
1. **Image tokens × how often they are re-sent.** This covers screen frames per response and frames kept in the context window.
2. **Context re-billing per turn or response** in realtime APIs. It is CONFIRMED for both OpenAI and Gemini.
3. **Realtime audio output.** On gpt-realtime-2.1 it costs US$64/M, about US$0.077 per minute of assistant speech.
4. **Model tier.** About a 20–40× spread between luna/haiku and sonnet/terra/opus.
5. **Reasoning or thinking tokens and verbose outputs.**
6. **Session length without truncation or compression.**

### 4.5 Cost-reduction strategies (with expected effect)
- **Change detection plus event-driven capture.** Hash or SSIM-diff frames, and capture on a turn, an action completion, or a UI-Automation event. ESTIMATE: 60–95% fewer images.
- **Accessibility tree (Windows UI Automation) text instead of screenshots** for most steps. About 300–1,500 text tokens replace a 700–1,200-token image, and text grounds clicks better. Use screenshots only when the UIA tree is empty or ambiguous, for example in canvas or game apps.
- **Downscale and crop.** 1280×720 → 1024×576 saves about 35–37% of tokens (Claude 1,196 → 777; OpenAI 1,104 → 692). Crop to the active window or region of interest, or use Claude `zoom` and Gemini media_resolution. Compress before upload; the Claude API will not resize tool-result images.
- **Prompt caching.** Keep the system prompt and tool schemas byte-stable and append-only. Prune screenshots in batches (Claude recommends keeping about 3). Use 1-hour caches only if the gaps between calls exceed 5 minutes.
- **Model routing.** Send routine steps to luna or haiku and escalate to sonnet, terra or opus on failure, low confidence or a planning step. The router row in the tables comes to about US$0.24/h versus US$1/h for all-Sonnet.
- **Realtime-specific savings:**
  - Use frame-on-turn and keep at most 2 frames.
  - Delete old images with `conversation.item.delete`, or summarize them to text.
  - Use `retention_ratio` below 1 and `semantic_vad`.
  - Prefer the mini model, or GPT-Live with standby.
  - Gemini: use `contextWindowCompression`, video at 70 tokens/frame, and fps ≤ 0.2 unless the user is watching motion.
- **Local STT, TTS and VAD.** These remove all audio-token cost and are the biggest structural saving. Keep cloud voice as opt-in.
- **Spend guards.** Show a per-session cost meter and enforce daily caps. Use provider spend limits and SIWC per-app caps.

### 4.6 (c) Fully local
- **API cost:** US$0.
- **Optional electricity estimate** (assumption 120 W incremental average draw under intermittent inference, HYPOTHESIS):
  - Tariff assumption: about **R$1.10/kWh** including taxes (HYPOTHESIS). This is based on ANEEL's projected average residential tariff of about R$0.851/kWh for Dec 2026, which is pre-tax (INFERRED from a news report). The December 2026 tariff flag is green.
  - Results: about R$4/month at 1 h/day and about R$32/month at 8 h/day. See the table above.
- **Hardware amortization (HYPOTHESIS):** an RTX 3060 12 GB at about R$1,800–2,200, spread over 36 months, is about R$50–60/month if bought only for this.

---

## 5. PART 4: Hardware for local mode (Windows, 16 GB system RAM)

**Component footprints:**

- **VAD:** Silero VAD (MIT; about 2 MB; CONFIRMED to process a chunk of 30 ms or more in under 1 ms on one CPU thread; 8 or 16 kHz). Negligible.
- **STT, faster-whisper (CONFIRMED benchmark: RTX 3070 Ti 8 GB, 13-minute audio):**
  - GPU, large-v2 int8: 59 s and **2.9 GB VRAM**. fp16: 4.5 GB.
  - CPU (i7-12700K, 8 threads), small int8: 1 min 42 s and **1.5 GB RAM**. That is about 0.13× real time, so the "small" model on CPU is viable for streaming turns (INFERRED).
  - On Windows, CUDA 12 and cuDNN 9 libraries come from Purfview's archive, since pip covers Linux only.
  - Models: large-v3, turbo, distil-large-v3. Turbo int8 is INFERRED at about 1.5–2.5 GB VRAM.
- **TTS:**
  - **Windows built-in** (SAPI/WinRT; zero install; pt-BR voices available) is INFERRED.
  - **Kokoro-82M** (Apache-2.0; 24 kHz; CONFIRMED to include **pt-BR voices** pf_dora, pm_alex and pm_santa; runs on CPU, INFERRED).
  - **Piper:** the original repo is archived (MIT). Development moved to `OHF-Voice/piper1-gpl`, which is **GPL-3.0**. Check license compatibility before bundling.
- **Vision-language models (Ollama library, CONFIRMED sizes):**
  - `qwen3-vl`: 2b 1.9 GB, 4b 3.3 GB, 8b 6.2 GB, 30b 20 GB. Capabilities: vision, tools, thinking; 256K context.
  - `gemma4`: e2b 4.6–7.5 GB, e4b 6.6–9.5 GB, 12b 7.7–8.0 GB, 26b 16–19 GB. Vision and tools; e2b and e4b also take audio input.
  - `microsoft/Fara-7B` (MIT; a computer-use agent model): vLLM needs about 24 GB or more (CONFIRMED, README). GGUF quantizations are available for lower VRAM, with requirements UNKNOWN; about 7–8 GB at 4-bit (HYPOTHESIS, third-party source).

**Hardware tiers (VRAM figures are ESTIMATES: weights + KV cache + vision encoder overhead of about 1–2.5 GB):**

| Tier | What fits | Expected experience |
|---|---|---|
| **CPU-only, 16 GB RAM** (minimum) | Silero VAD; faster-whisper small/base int8 (about 1.5 GB RAM); Windows TTS or Kokoro on CPU; qwen3-vl:2b or 4b Q4 (about 3–5 GB RAM) | Voice works. Local vision is slow (HYPOTHESIS: several to tens of seconds per screenshot), so **use hybrid cloud vision**. A local text-only model with the accessibility tree is feasible for simple steps. |
| **8 GB GPU** (e.g. RTX 3060 Ti/4060 8 GB) + 16 GB RAM | faster-whisper turbo or small int8 on GPU (about 1–2.5 GB) + qwen3-vl:4b Q4 (about 3.3 GB + 1–1.5 GB) ≈ 6–7 GB | Usable local mode for simple tasks; whisper can move to CPU to free VRAM. qwen3-vl:8b (6.2 GB) does not fit alongside STT with headroom. |
| **RTX 3060 12 GB** (recommended local) + 16 GB RAM (32 GB preferred) | faster-whisper large-v3-turbo int8 (about 2–2.5 GB) + **qwen3-vl:8b Q4 (6.2 GB + about 1.5–2.5 GB)** ≈ 10–11 GB; or gemma4:12b (about 8 GB) with whisper on CPU | Good local mode. Grounding accuracy on dense UIs is still below frontier cloud models (HYPOTHESIS), so keep "escalate to cloud" as an option. |
| **16–24 GB GPU** | qwen3-vl:30b or gemma4:26b Q4 (16–20 GB), or Fara-7B at higher precision | Best local quality. |

Notes:
- 16 GB of system RAM is tight when the model spills off the GPU, together with the browser and Office (INFERRED). 32 GB is recommended for comfort.
- Validate tool calling with images through Ollama or LM Studio early, because of the known Ollama `/v1` issues with images in tool results.

---

## 6. Recommended default configuration

1. **Default mode, "Hybrid Economy":**
   - Local components: Silero VAD, faster-whisper (GPU turbo, or CPU small fallback), and Kokoro pt-BR or Windows TTS.
   - Screen understanding: UI Automation tree first, adaptive 1024-px screenshots second.
   - Cloud brain: router with `gpt-6-luna` or `claude-haiku-5-5`, escalating to `claude-sonnet-5-5`, `gpt-6.1-terra` or `gemini-3.8-flash`.
   - Provider access: BYOK (OpenAI, Anthropic, Google, OpenRouter) or SIWC plan usage.
   - ESTIMATE: about US$0.05–0.25 per active hour; about US$1.6–7/month at 1 h/day (R$9–42).
2. **Local mode:** Ollama or LM Studio with `qwen3-vl:8b` on 12 GB GPUs or `qwen3-vl:4b` on 8 GB GPUs. US$0 in API cost.
3. **Premium voice mode (opt-in):**
   - `gpt-realtime-2.1-mini` with frame-on-turn: about US$1.8/h.
   - Or `gemini-4-live` with compression and 0.2–1 fps at 70 tokens/frame: about US$2.7–4.3/h.
   - Or GPT-Live-1.1 plus a backend: about US$3–3.5/h.
   - Show a live cost meter and caps.
4. **Avoid:** streaming 1–2 fps frames into `gpt-realtime-2.1`. ESTIMATE: US$34–64/h base, and up to about US$290/h in the worst case.

---

## 7. Sources (all accessed 2026-12-16)

OpenAI
- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/guides/realtime
- https://developers.openai.com/api/docs/guides/realtime-vad
- https://developers.openai.com/api/docs/guides/realtime-costs
- https://developers.openai.com/api/docs/guides/realtime-conversations
- https://developers.openai.com/api/docs/models/gpt-realtime-2.1
- https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini
- https://developers.openai.com/api/docs/models/gpt-live-1.1 and the search summary for gpt-live-1
- https://developers.openai.com/api/docs/guides/voice-sip (search result summary)
- https://developers.openai.com/api/docs/guides/images-vision
- https://developers.openai.com/api/docs/guides/tools-computer-use
- https://developers.openai.com/api/docs/models/gpt-6.1-terra
- https://developers.openai.com/api/docs/models/gpt-6-luna
- https://openai.com/index/meet-skydive/
- https://community.openai.com/t/meet-skydive-use-your-computer-at-the-speed-of-thought/1431315
- https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites
- https://developers.openai.com/siwc
- https://developers.openai.com/siwc/token-sharing-open-source
- https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations
- https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference
- https://chatgpt.com/pricing (BRL-localized)
- Secondary context only: alphasignal.ai (GPT-Live desktop), techcrunch/cnbc/yahoo Skydive coverage (search results)

Anthropic
- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/about-claude/models/overview
- https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool
- https://platform.claude.com/docs/en/build-with-claude/vision
- https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers
- https://code.claude.com/docs/en/agent-sdk/overview
- https://code.claude.com/docs/en/legal-and-compliance
- https://claude.com/pricing

Google
- https://aistudio.google.com/docs/pricing
- https://aistudio.google.com/docs/live-api
- https://aistudio.google.com/docs/live-api/capabilities
- https://aistudio.google.com/docs/live-api/session-management
- https://aistudio.google.com/docs/live-api/best-practices
- https://aistudio.google.com/docs/models/gemini-4-live
- https://aistudio.google.com/docs/media-resolution
- https://aistudio.google.com/docs/tokens
- https://aistudio.google.com/docs/terms
- https://ai.google.dev/gemini-api/docs/computer-use (search result summary; conflicting model lists)
- https://geminicli.com/docs/resources/tos-privacy
- https://blog.google/innovation-and-ai/technology/developers-tools/gdp-premium-ai-pro-ultra/ (dated 2026-01-27)
- Forum and news (secondary): discuss.ai.google.dev Antigravity threads; infoworld.com/article/4255695

Others
- https://openrouter.ai/docs/faq
- https://openrouter.ai/docs/quickstart
- https://docs.ollama.com/api/openai-compatibility
- https://lmstudio.ai/docs/developer/openai-compat
- https://lmstudio.ai/docs/developer/openai-compat/tools
- lmstudio.ai headless docs (search summary)
- https://elevenlabs.io/pricing/api
- https://deepgram.com/pricing
- https://github.com/SYSTRAN/faster-whisper
- https://github.com/snakers4/silero-vad
- https://github.com/rhasspy/piper (archived)
- https://github.com/OHF-Voice/piper1-gpl
- https://huggingface.co/hexgrad/Kokoro-82M (and VOICES.md)
- https://ollama.com/library/qwen3-vl
- https://ollama.com/library/gemma4
- https://github.com/microsoft/fara and https://huggingface.co/microsoft/Fara-7B (search summary)
- Ollama GitHub issues #19479 and #13374 (secondary, known issues)

Exchange rate, taxes and energy
- BCB PTAX OData API: https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoDolarPeriodo (12-10 to 12-16-2026; 2026-12-15 sell 5.7868)
- IOF 3.5% on international card purchases: secondary sources (jb.com.br 2026-12-04, arqfinance, infomoney); INFERRED
- ANEEL tariff projection (R$851/MWh, Dec 2026), via movimentoeconomico.com.br (2026-06-12); December 2026 green flag via agenciagov.ebc.com.br; INFERRED

The model script (parameters editable) was used to compute all tables. Its results are reproduced verbatim above.
