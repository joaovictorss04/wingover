# Ecosystem research: voice, local inference, orchestration and desktop UI on Windows

Role: Voice Engineer / UI Engineer researcher
Project: open-source Windows alternative to OpenAI's Skydive (voice + screen computer-control agent)
Assumed core: Python 3.12 on Windows 11 (x64 first, ARM64 second)
Snapshot date: **2026-12-16**. GitHub data comes from `gh api repos/...` and `gh release list` (read-only). Package data comes from the PyPI JSON API. Model data comes from the Hugging Face model API. Docs pages were read on the same day.
Method rules followed: nothing was installed, no downloaded code was run, and web content was treated as data. Text is paraphrased.

## Evidence labels

| Tag | Meaning |
|---|---|
| **[C] CONFIRMED** | Stated in a primary source read today: an official doc, a LICENSE or README file, or an official model card. |
| **[O] OBSERVED** | Seen directly in machine metadata today (GitHub API, PyPI JSON, HF API). The snapshot is accurate, but the metadata itself can be imperfect (for example, a GitHub `NOASSERTION` license field). |
| **[I] INFERRED** | Reasoned from evidence (for example, VRAM from parameter count) or well-known platform behaviour that was not re-verified today. |
| **[H] HYPOTHESIS** | Plausible, but needs a benchmark or prototype to confirm. |
| **[U] UNKNOWN** | Could not be determined today. |

---

## 0. Executive summary

### Recommended stack

| Layer | Cloud mode | Local mode | Hybrid (default proposal) |
|---|---|---|---|
| Activation | Push-to-talk hotkey (default); optional wake word | Same | Same |
| Audio I/O | `sounddevice` (PortAudio, MIT) | same | same |
| Echo cancellation / noise suppression | WebRTC APM through the `livekit` rtc package (`AudioProcessingModule`), or Windows communications-mode capture | same, plus RNNoise (`pyrnnoise`) as an option | same |
| VAD / barge-in | Provider server VAD, plus local Silero VAD (ONNX) for gating and barge-in | Silero VAD (ONNX) | Silero VAD local |
| Speech in, speech out | **OpenAI Realtime** (`gpt-realtime-2.1` / `-mini`) or **Gemini Live** behind one `RealtimeProvider` interface | STT: **faster-whisper** (CUDA) or **whisper.cpp via pywhispercpp** (CPU/Vulkan), model large-v3-turbo. TTS: **Windows OneCore voices** (pt-BR Maria/Daniel) by default; **Piper** pt_BR (CC0-chain voices) as an out-of-process plugin | Local STT and VAD for privacy and latency; cloud text LLM for planning; TTS local or cloud depending on user setting |
| Reasoning + vision | Same realtime model, with screenshots sent on demand (Gemini audio+video sessions are capped at about 2 minutes, so avoid continuous video) | **llama.cpp server** (OpenAI-compatible) with **Qwen3-VL-8B / Qwen3.5-9B / Gemma 4 E4B-12B** (all Apache-2.0); grounding with **UI-TARS-1.5-7B** (Apache-2.0) or **Fara-7B / Fara1.5** (MIT) | Cloud planner, with an optional local grounding model so raw screenshots can stay local |
| Screen semantics | Windows UI Automation tree first, pixels second (outside this report's scope) | same | same |
| Orchestration | **Thin custom agent loop + MCP Python SDK (`mcp` 2.x)**; optional PydanticAI for model abstraction | same | same |
| Inference runtime | n/a | ONNX Runtime (CPU/CUDA) now; **Windows ML** for NPU/GPU EPs on 24H2+; no new DirectML dependency | same |
| UI | **PySide6 + QML** overlay, tray icon and settings (LGPL, dynamic linking, PyInstaller onedir) | same | same |
| Optional plugins | ElevenLabs TTS, Kokoro TTS, Ollama/LM Studio as user-installed backends, openWakeWord with self-trained models | same | same |

### License red flags (code licenses and model-weight licenses are listed separately)

| # | Item | Kind | Flag | Evidence |
|---|---|---|---|---|
| 1 | Piper engine (`OHF-Voice/piper1-gpl`, `piper-tts` on PyPI) | Code | **GPL-3.0-or-later**. The old MIT `rhasspy/piper` is **archived**. Embedding Piper in-process makes the combined work GPL. | [O] GitHub/PyPI; [C] docs/LICENSING.md |
| 2 | Piper voices | Weights / data | The project grants **no license over voices**. Each voice inherits its dataset chain; lessac-derived voices are **non-commercial**. pt_BR `faber`, `cadu` and `jeff` are listed as CC0 across the whole chain, but only for copies retrained in late 2026 (check the MODEL_CARD). | [C] docs/LICENSING.md, docs/COMMERCIAL_USE.md |
| 3 | espeak-ng and `phonemizer` (used by Kokoro for pt-BR G2P, and by `kokoro-onnx` as dependencies) | Code | **GPL-3.0** (both). `kokoro-onnx` depends on `phonemizer` (GPL-3.0) and `espeakng-loader` (ships the espeak-ng binary). Kokoro's pt-BR voice table names espeak-ng `pt-br`. | [O] PyPI requires_dist/licenses; [C] Kokoro VOICES.md |
| 4 | openWakeWord pre-trained models | Weights | **CC BY-NC-SA 4.0** (non-commercial, share-alike). Code is Apache-2.0. | [C] README |
| 5 | Porcupine | Service / engine | Proprietary engine gated by an AccessKey (online activation). Community reports say the **free tier was discontinued on 2026-06-30**; the pricing page is inconsistent. | [C] README (AccessKey); [O]/[H] community reports |
| 6 | LiveKit turn-detector models | Weights | **LiveKit Model License**: may be used only with LiveKit Agents, not standalone or with other frameworks. | [C] MODEL_LICENSE |
| 7 | OmniParser | Code + weights | Code requirements pin **`ultralytics==8.3.70` (AGPL-3.0)**. Older `icon_detect` weights are **AGPL**; the new `icon_detect_v3` (July 2026) and the caption models are MIT. The GitHub license field shows CC-BY-4.0 while the README badge says MIT. | [C] README, requirements.txt; [O] API |
| 8 | Qwen2.5-VL-3B / -72B; Qwen3.8-Flash-Next | Weights | **qwen-research** (non-commercial) for 3B; **qwen** license for 72B; **qwen-community-1.0** for Qwen3.8-Flash-Next. Most other Qwen3/3.5/3.8-27B/4 VL models are Apache-2.0. | [O] HF API |
| 9 | Gemma 3 / Gemma 3n | Weights | **Gemma Terms of Use** (use restrictions, gated download). **Gemma 4 is tagged Apache-2.0 and ungated.** | [O] HF API |
| 10 | Nuitka | Build tool | **AGPL-3.0** plus a runtime exception for compiled output. Usable, but any modification of Nuitka itself is copyleft. | [O] PyPI/GitHub; [I] runtime exception (secondary sources) |
| 11 | PySide6 / Qt | Code | **LGPL-3.0** (or GPL). Requires dynamic linking, a way for users to replace Qt, the license text, a Qt source offer, and no terms restricting relinking. Some Qt add-on modules are GPL/commercial only. | [O] PyPI; [C] Qt LGPL obligations page |
| 12 | LM Studio app | Proprietary | Closed source; **no redistribution or bundling**; reverse engineering prohibited. The SDK and CLI are MIT. | [C] app terms |
| 13 | Windows "natural" voices (Narrator) | Platform | Not exposed to third-party apps through SAPI or WinRT. The community adapter is unsupported and reported broken on the latest voices. | [C] support page lists them under Narrator; [O] adapter README via search |
| 14 | AutoGen | Code | **Archived**: no security fixes. Code is MIT; the repo license field shows CC-BY-4.0 (docs). | [C] README; [O] API |
| 15 | `speexdsp-python`, `python-webrtc-audio-processing` | Code | No LICENSE on GitHub, stale since 2018/2019, no Windows wheels. Avoid. | [O] API/PyPI |

---

## 1. Voice and audio

### 1.1 Cloud speech-to-speech APIs and client libraries

| Project | Official repo / docs | Code license | Lang | Windows | Last release (date) | Last push | Archived |
|---|---|---|---|---|---|---|---|
| OpenAI Realtime API: `openai` Python SDK | github.com/openai/openai-python | Apache-2.0 [O] | Python | Pure Python, py>=3.10 [O] | v3.70.0 (2026-12-16) [O] | 2026-12-16 | No |
| OpenAI Agents SDK (RealtimeAgent / voice pipeline) | github.com/openai/openai-agents-python | MIT [O] | Python | Yes. The local sandbox client is macOS/Linux only; Windows needs the Docker or hosted sandbox [C] | v0.27.0 (2026-12-09); v1.0.0-alpha.7 (2026-12-14) [O] | 2026-12-16 | No |
| openai-realtime-agents (demo) | github.com/openai/openai-realtime-agents | MIT [O] | TypeScript | Browser | none | 2026-01-07 | No |
| Gemini Live API: `google-genai` SDK | github.com/googleapis/python-genai | Apache-2.0 [O] | Python | Pure Python, py>=3.11 [O] | v3.10.0 (2026-12-15) [O] | 2026-12-15 | No |

Service facts:
- OpenAI Realtime: the guide's current example model is `gpt-realtime-2.1`; `gpt-realtime-2.1-mini` was released around July 2026 [C docs / O search]. Transports are WebRTC (browser, `/v1/realtime/calls`) and WebSocket (server) [C]. Beta integrations must migrate to the GA interface (drop the `OpenAI-Beta: realtime=v1` header, mint client secrets with `POST /v1/realtime/client_secrets`) [C]. Tools, handoffs, guardrails and MCP servers attach to a `RealtimeAgent` [C]. Reported pricing for the full model: text in $4 per 1M tokens, text out $24 per 1M, audio out $64 per 1M; 128k context [O, secondary source]. Image input for realtime models is [I] (not shown on the page read today).
- Gemini Live: stateful WebSocket; ephemeral tokens are recommended for client-side use [C]. Firebase docs name `gemini-3.8-live`, while the AI Studio page links `gemini-4-live`, so model names move fast; pin by configuration [O]. Status is **Preview** (no SLA) in the Firebase integration [C]. Limits: 128k context; audio-only sessions about 15 min; **audio+video about 2 min**; connections about 10 min, with a going-away notice and session resumption plus context compression [C]. **pt-BR is listed** for audio-generating models [C]. Image/video input is JPEG at up to 1 FPS [C].

| Project | Maturity | Docs | Key deps | Pros | Cons | Security risks | Reuse | Replaces component | Recommendation |
|---|---|---|---|---|---|---|---|---|---|
| OpenAI Realtime (openai SDK) | GA service; SDK very active [O] | Good [I] | httpx, websockets | Lowest-effort S2S, barge-in, tools, MCP | Cost; vendor lock; audio leaves the device | API key leakage (use ephemeral client secrets for any webview client); prompt injection via screen text | High | Whole STT+LLM+TTS loop (cloud mode) | **Adopt** (cloud provider #1) |
| OpenAI Agents SDK | 0.x stable line + 1.0 alpha (API churn) [O] | Good [I] | openai, pydantic | RealtimeAgent, handoffs, guardrails, MCP | Ties the loop to OpenAI abstractions; 1.0 migration pending | Same as above | Medium | Agent loop (cloud) | **Reference / optional**; use the raw SDK in core |
| Gemini Live (google-genai) | Live API Preview [C] | Good [I] | websockets, pydantic | pt-BR, native audio, video frames, low price tier [I] | 2-min A/V cap; Preview churn; model names change | Ephemeral tokens needed client-side; data to Google | High | Same as OpenAI Realtime | **Adopt** (cloud provider #2) |

### 1.2 Voice-agent frameworks

| Project | Repo | Code license | Lang | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|
| LiveKit Agents | github.com/livekit/agents | Apache-2.0 [O]; turn-detector models under the **LiveKit Model License** [C] | Python | Python package yes; needs a LiveKit server (Cloud or self-hosted); `console` mode for local testing [C] | livekit-agents 1.9.3 (2026-12-14) [O] | 2026-12-16 | No |
| LiveKit rtc SDK (`livekit` PyPI) | github.com/livekit/python-sdks | Apache-2.0 [O] | Python + Rust FFI | **win_amd64 and win_arm64 wheels** [O] | rtc v1.3.0 (2026-11-16) [O] | 2026-12-16 | No |
| Pipecat | github.com/pipecat-ai/pipecat | BSD-2-Clause [O] | Python | py>=3.11; local transport + SmallWebRTC, so no server is required [C README] | v1.18.0 (2026-12-05) [O] | 2026-12-15 | No |

| Project | Maturity | Docs | Key deps | Pros | Cons | Security | Reuse | Replaces | Rec. |
|---|---|---|---|---|---|---|---|---|---|
| LiveKit Agents | High, fast releases [O] | Good [I] | livekit-api, av, aiohttp, livekit-local-inference [O] | Semantic turn detection, MCP, many plugins | Room/server architecture is overkill for a single-user desktop agent; model license lock-in | Extra network service surface | Low–Medium | Voice pipeline | **Reference** |
| LiveKit rtc `AudioProcessingModule` | Stable [O] | API docstrings [C] | Rust FFI binary | WebRTC AEC + NS + HPF + AGC in Python with Windows wheels; 10 ms frames [C] | Pulls the full rtc FFI binary; the far-end reference must be fed correctly | Native binary blob (signed releases from LiveKit) | High | AEC/NS stage | **Adopt** (AEC) |
| Pipecat | High, very active [O] | Good [I] | aiohttp, numpy, pydantic, loguru [O] | Frame pipeline, many STT/TTS/LLM services, Silero, RNNoise, OTel | Framework weight; telephony/WebRTC-first design; py>=3.11 | Many optional vendor SDKs | Medium | Voice pipeline (local mode) | **Optional / reference**; borrow patterns, keep a thin loop |

### 1.3 Speech-to-text (local)

| Project | Repo | Code license | Weights license | Lang | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|---|
| OpenAI Whisper | github.com/openai/whisper | MIT [O] | MIT (e.g. large-v3-turbo, 0.81B) [O HF] | Python/PyTorch | Yes (sdist only on PyPI) [O] | v20250625 (2025-06-26) [O] | 2026-08-31 | No |
| faster-whisper | github.com/SYSTRAN/faster-whisper | MIT [O] | MIT (Systran CT2 conversions) [O] | Python + CTranslate2 | `ctranslate2` 4.9.3 has win_amd64/arm64 wheels [O]; GPU needs **CUDA 12 + cuDNN 9** DLLs on PATH [C] | 1.2.1 (2025-10-31) [O] | 2026-11-25 | No |
| whisper.cpp | github.com/ggml-org/whisper.cpp | MIT [O] | ggml conversions of MIT weights | C/C++ | Yes (CPU, CUDA, Vulkan builds) [I] | v1.9.6 (2026-11-23) [O] | 2026-12-11 | No |
| pywhispercpp | github.com/absadiki/pywhispercpp | MIT [O] | n/a | Python bindings | **CPU wheels cp310–cp312 win_amd64** on PyPI; CUDA/Vulkan builds from source [O/C] | GitHub v1.5.2 (2026-11-29); PyPI 1.5.1 (2026-08-22) [O] | 2026-11-29 | No |
| Qwen3-ASR (new option) | github.com/QwenLM/Qwen3-ASR | Apache-2.0 [O] | Apache-2.0, 0.6B/1.7B [O] | Python | [U] Windows packaging | n/a | 2026-06-26 | No |
| sherpa-onnx (runtime for many ASR/TTS/VAD/KWS ONNX models) | github.com/k2-fsa/sherpa-onnx | Apache-2.0 [O] | per model | C++/Python | win32/win_amd64/win_arm64 wheels [O] | 2.0.4 (2026-12-10) [O] | 2026-12-16 | No |

| Project | Maturity | Docs | Pros | Cons | Security | Reuse | Replaces | Rec. |
|---|---|---|---|---|---|---|---|---|
| openai-whisper | Reference implementation, slow cadence | Good | Canonical | PyTorch-heavy, slow on CPU | Pickle-format checkpoints (`torch.load`) | Low | STT | **Reference** |
| faster-whisper | Mature; release cadence slowed (last 2025-10) [O] | Good | About 4x faster, int8, built-in Silero VAD filter, word timestamps | CUDA/cuDNN DLL setup on Windows is a top support issue [C] | Low | High | STT (NVIDIA path) | **Adopt** (GPU) |
| whisper.cpp + pywhispercpp | Very active [O] | Good / OK | No Python ML stack; CPU, Vulkan and CUDA; small footprint | GPU wheels need a source build; small binding project (about 350 stars) | Low | High | STT (CPU/AMD/Intel path) | **Adopt** (CPU/Vulkan) |
| Qwen3-ASR | New (2026) | OK [I] | 52 languages/dialects, competitive accuracy [C card] | Young; Windows/runtime path unclear | Low | Medium | STT | **Optional plugin** (evaluate pt-BR WER) |
| sherpa-onnx | Very active [O] | OK | One runtime for STT, TTS, VAD and KWS, all ONNX | API breadth; C++ binary | Low | Medium | STT/TTS/KWS backend | **Optional** |

### 1.4 Voice activity detection

| Project | Repo | Code license | Model license / ONNX | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|
| Silero VAD | github.com/snakers4/silero-vad | MIT [O][C] | MIT; **ONNX model bundled**; `silero-vad[onnx-cpu]` extra runs with only onnxruntime + numpy; 8 kHz and 16 kHz; under 1 ms per 30 ms chunk on one CPU thread [C] | Yes (pure Python + ORT) | v6.3 (2026-11-23) [O] | 2026-11-26 | No |
| py-webrtcvad | github.com/wiseman/py-webrtcvad | MIT (PyPI) [O]; GitHub field NOASSERTION | n/a (GMM, no model file) | No wheels; 2.0.10 from 2017 [O] | none | 2024-07-04 | No (stale) |
| webrtcvad-wheels | github.com/daanzu/py-webrtcvad-wheels | MIT [O] | n/a | **cp310–cp312 win_amd64 wheels** [O] | 2.0.14.post1 (2026-10-02) [O] | 2026-10-05 | No |

Note: the Silero README badge alt text says "CC BY-NC 4.0" while the badge image and LICENSE say MIT. This looks like a cosmetic error, but cite the LICENSE file [O].

| Project | Pros | Cons | Security | Reuse | Replaces | Rec. |
|---|---|---|---|---|---|---|
| Silero VAD | Accurate, multilingual, tiny, ONNX, MIT | Needs onnxruntime (already a dependency) | Low | High | VAD / endpointing / barge-in | **Adopt** |
| webrtcvad-wheels | Zero-ML, microsecond latency, Windows wheels | Noisy-environment false positives | Low | Medium | Pre-gate before Silero | **Optional** |
| py-webrtcvad (original) | none extra | No wheels, unmaintained | Low | Low | none | **Avoid** (use the wheels fork) |

### 1.5 Text-to-speech

| Project | Repo | Code license | Weights / voice license | pt-BR | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|---|
| Kokoro (PyTorch) | github.com/hexgrad/kokoro; weights hf.co/hexgrad/Kokoro-82M | Apache-2.0 [O] | **Apache-2.0 weights** [O][C] | **Yes**: `lang_code='p'`, voices **pf_dora, pm_alex, pm_santa** (1F 2M); G2P through **espeak-ng `pt-br` (GPL-3.0)** [C VOICES.md] | Yes; needs espeak-ng installed (MSI) [C]; PyPI `kokoro` 0.9.4 requires py<3.13 [O] | PyPI 0.9.4 (2025-04-05) [O] | 2025-08-06 | No |
| kokoro-onnx | github.com/thewh1teagle/kokoro-onnx | MIT [O] | Apache-2.0 (Kokoro weights) | Same voices | Yes; depends on **phonemizer (GPL-3.0)** + **espeakng-loader** (ships espeak-ng) [O] | 0.6.1 (2026-08-19) [O] | 2026-12-15 | No |
| Piper (original) | github.com/rhasspy/piper | MIT [O] | per voice | Yes | Yes | 2023.11.14-2 | 2025-08-26 | **Yes (archived)** [O] |
| Piper (current) | github.com/OHF-Voice/piper1-gpl | **GPL-3.0-or-later** [O][C] | No grant from the project; per-voice dataset chain [C] | pt_BR voices: **cadu, edresson, faber, jeff** [O HF tree]; **cadu, jeff, faber are CC0 across the whole chain** (late-2026 retrained copies only) [C]; `edresson-low` lacks the nasal-vowel mark [C] | `piper-tts` 1.9.2 has a win_amd64 wheel; depends only on onnxruntime + pathvalidate (espeak-ng embedded) [O] | v1.9.2 (2026-12-15) [O] | 2026-12-15 | No; "looking for maintainers" [C] |
| ElevenLabs SDK | github.com/elevenlabs/elevenlabs-python | MIT [O] | Proprietary service | Yes (multilingual) [I] | Pure Python [O] | v2.83.0 (2026-12-14) [O] | 2026-12-15 | No |
| Qwen3-TTS (new option) | github.com/QwenLM/Qwen3-TTS | Apache-2.0 [O] | Apache-2.0 (0.6B/1.7B) [O] | **Portuguese among its 10 languages**; 3-second voice cloning [C card] | [U] | n/a | 2026-03-17 | No |
| Windows SAPI5 via pyttsx3 | github.com/nateshmbhat/pyttsx3 | MPL-2.0 [O] | OS voices | Only if a pt-BR SAPI voice is installed (Maria/Daniel desktop) [I] | Windows-native | v2.99 (2025-07-07) [O] | 2026-10-20 | No |
| comtypes (raw SAPI/COM) | github.com/enthought/comtypes | MIT [O] | n/a | n/a | Windows-native | 1.5.0 (2026-11-09) [O] | 2026-12-14 | No |
| OneCore/WinRT `Windows.Media.SpeechSynthesis` via PyWinRT | github.com/pywinrt/pywinrt | MIT [O] | OS voices | **Maria (F), Daniel (M)** standard pt-BR voices [C support page]; natural voices **Francisca, Antonio** are Narrator-only [C/O] | `winrt-Windows.Media.SpeechSynthesis` 10.0.28000.3231 (2026-12-12), py>=3.11 [O] | 2026-12-12 [O] | 2026-12-16 | No |

Heloisa (a pt-BR OneCore voice in older lists) does not appear on the current Microsoft support page [U].

| Project | Maturity | Pros | Cons | Security | Reuse | Replaces | Rec. |
|---|---|---|---|---|---|---|---|
| Windows OneCore TTS (PyWinRT) | OS component | Zero download, no license issues, offline, SSML, decent latency | Robotic compared with neural TTS; natural voices not exposed | Low | High | Default local TTS | **Adopt** (default) |
| pyttsx3 / SAPI5 | Mature but slow cadence | Simple | SAPI desktop voice set is limited; event-loop quirks [I] | Low | Medium | Fallback TTS | **Optional** |
| Piper (piper1-gpl) | Active, but maintainer call [C] | Fast CPU neural TTS; CC0 pt-BR voices | **GPL engine**; voice provenance work | Low (ONNX) | Medium | Local neural TTS | **Optional plugin, run out-of-process** (separate GPL executable over stdio/HTTP keeps the boundary clear [I]; get legal review) |
| Kokoro / kokoro-onnx | Model stable (v1.0), code quiet since 2025 [O] | Best quality per size; Apache weights | pt-BR relies on **GPL espeak-ng / phonemizer**; PyTorch variant capped at py<3.13 | Low | Medium | Local neural TTS | **Optional plugin**; to keep the core permissive, replace G2P with a permissive pt-BR lexicon/G2P, or run espeak-ng out-of-process [H] |
| ElevenLabs | Commercial SaaS | Top quality, streaming, pt-BR | Paid; voice data to vendor | API key handling; voice-clone consent | High | Cloud TTS | **Optional plugin** |
| Qwen3-TTS | New | Apache, Portuguese, cloning | GPU-hungry for real time [H]; immature Windows tooling | Voice-clone misuse | Medium | Local neural TTS | **Evaluate** |

### 1.6 Audio I/O and capture

| Project | Repo | License | Lang | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|
| PortAudio | github.com/PortAudio/portaudio | MIT-style (custom; API shows NOASSERTION) [O] | C | WMME, DirectSound, WASAPI, WDM-KS, ASIO (build-dependent) [I] | **v19.7.0 (2021-04-06)**, master active [O] | 2026-12-10 | No |
| python-sounddevice | github.com/spatialaudio/python-sounddevice | MIT [O] | Python (CFFI) | Wheels bundle PortAudio for Windows x86-64 and arm64 [O][C] | 0.5.6 (2026-08-17) [O] | 2026-12-14 | No |
| PyAudioWPatch | github.com/s0d3s/PyAudioWPatch | **Apache-2.0** (LICENSE.txt; API NOASSERTION) [C] | C/Python | **Windows-only**; WASAPI loopback devices exposed as virtual input devices [C] | v0.2.12.9 (2026-10-06) [O] | 2026-11-26 | No |
| capture-system-or-process-audio (same author, new) | github.com/s0d3s/capture-system-or-process-audio | Apache-2.0 [O] | Rust core + bindings | Per-app and system loopback on WASAPI [C README claim] | n/a | 2026-12-14 | No (very new, 6 stars) |
| NAudio | github.com/naudio/NAudio | MIT [O] | C# | Full WASAPI incl. `WasapiLoopbackCapture` [I] | 3.3.0 (2026-10-19) [O] | 2026-12-12 | No |

| Project | Pros | Cons | Security | Reuse | Replaces | Rec. |
|---|---|---|---|---|---|---|
| sounddevice | NumPy-native callbacks, wheels, MIT | No WASAPI loopback | Low | High | Mic capture + playback | **Adopt** |
| PyAudioWPatch | Simple loopback capture | Windows-only; PyAudio API | Low | Medium | System-audio capture (for example, "what is playing") | **Optional** |
| capture-system-or-process-audio | Per-process capture | Brand new | Unknown maturity | Low (watch) | Same | **Reference / watch** |
| NAudio | Best-in-class Windows audio for .NET | Only relevant if a C# helper or UI is chosen | Low | Medium | Audio layer in a .NET shell | **Reference** (adopt only with a C# UI) |

### 1.7 Echo cancellation and noise suppression on Windows from Python

| Option | Type | License | Python path | Windows notes | Rec. |
|---|---|---|---|---|---|
| **WebRTC APM through `livekit` rtc `AudioProcessingModule`** | Software AEC + NS + AGC + HPF | Apache-2.0 [O] | `rtc.AudioProcessingModule(echo_cancellation=True, noise_suppression=True, ...)`, 10 ms frames; process the far-end (render) stream as reference [C docstring] | Wheels for win_amd64/arm64 [O]; no LiveKit server needed for APM [I] | **Adopt** (primary, works with any device) |
| Windows communications-mode capture (system/OEM AEC APO) | OS signal processing | OS | Open the capture stream with the communications category / signal-processing mode through WASAPI (comtypes or a small C/C++/C# helper) [I] | **Voice Clarity** (Microsoft AI NS + AEC + dereverb) applies automatically to apps using Communications Signal Processing Mode when the OEM provides none; available beyond Surface since build 26040 [O secondary]. `IAcousticEchoCancellationControl` (build 22621+) lets an app set the AEC reference render endpoint [C] | **Optional** (good quality, but needs a native helper; behaviour varies by device) |
| Voice Capture DSP (`CWMAudioAEC` DMO) | Legacy COM DMO | OS | comtypes [I] | Old API; works but is Vista-era [I] | **Reference / avoid for new code** |
| speexdsp-python | Software AEC | No GitHub license; PyPI says BSD [O] | sdist only (2018) | No Windows wheels [O] | **Avoid** |
| python-webrtc-audio-processing | Software APM | No GitHub license; PyPI BSD [O] | 2019, linux_armv7l wheel only [O] | none | **Avoid** |
| RNNoise (`xiph/rnnoise`) + `pyrnnoise` | NS only | BSD-3 [O] / Apache-2.0 [O] | `pyrnnoise` 0.4.6 win_amd64 wheel (2026-11-19) [O] | RNNoise core last release v0.2 (2024) [O] | **Optional** NS stage |
| DeepFilterNet | NS (deep) | **MIT OR Apache-2.0 (code and weights)** [C] | `deepfilternet` 0.5.6 (2023) [O] | Heavier; releases stale since 2023 [O] | **Optional / reference** |

Practical guidance [I]: half-duplex (mute the mic or duck while TTS plays) plus Silero barge-in detection is the simplest robust baseline. Add the WebRTC APM for full duplex on laptop speakers. Recommend headsets in docs.

### 1.8 Windows built-in speech

**TTS voices for pt-BR on Windows 11** [C support page, Appendix A]: standard voices **Microsoft Maria** (female) and **Microsoft Daniel** (male). Narrator natural voices **Francisca** (F) and **Antonio** (M) are listed as Portuguese natural voices for Narrator only. No supported API exposes natural voices to third-party apps [O/I]. `NaturalVoiceSAPIAdapter` (community) is unsupported and reported broken on the latest voices. **Avoid**.

**Built-in speech recognition options:**

| Option | Status | pt-BR | Python path | Rec. |
|---|---|---|---|---|
| Windows Speech Recognition (WSR, SAPI desktop) | **Deprecated**; replaced by Voice Access on Win11 22H2+ since Sept 2024 [O secondary sources] | Historically not shipped for pt-BR [U] | comtypes / System.Speech | **Avoid** |
| Voice Access | End-user accessibility feature, no developer API [I] | pt-BR not found in published language lists [U] | none | **Avoid** (not an API) |
| `Windows.Media.SpeechRecognition` (WinRT) | Available; PyWinRT package `winrt-Windows.Media.SpeechRecognition` 10.0.28000.3231 [O] | Depends on the installed speech language pack [U]; free-form dictation uses an **online** Microsoft service when that privacy setting is on [I] | PyWinRT | **Reference / fallback** (Whisper-class accuracy is far better [I]) |
| Foundry Local / Windows AI APIs | Microsoft on-device model platform [C overview] | [U] | REST/SDK | **Watch** |

### 1.9 Wake word (local, open)

| Project | Repo | Code license | Model license | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|
| openWakeWord | github.com/dscripka/openWakeWord | Apache-2.0 [O][C] | Pre-trained: **CC BY-NC-SA 4.0** [C]; shared embedding backbone from Google (Apache-2.0) [C] | ONNX on Windows (tflite runtime is Linux-only) [O requires_dist] | v0.6.0 (**2024-02-11**) [O] | 2025-12-30 | No (slow) |
| Porcupine | github.com/Picovoice/porcupine | Apache-2.0 for repo code [O]; engine is proprietary and needs an **AccessKey** from Picovoice Console [C] | Proprietary `.ppn` models | Yes (pvporcupine 4.0.3, 2026-06-25) [O] | v4.0 (2025-12-11) [O] | 2026-12-15 | No |
| sherpa-onnx KWS | (see 1.3) | Apache-2.0 | per model | Yes | 2.0.4 | | No |

Recommendation: **push-to-talk hotkey as the default**. openWakeWord as an **optional plugin with project-trained models** (train custom pt-BR/English phrases on licensed or synthetic data so the released models are not NC). **Avoid Porcupine** in an open-source default: the proprietary key, network activation, and free-tier status that is uncertain or ended [H].

---

## 2. Local models and inference on Windows

### 2.1 Runtimes

| Project | Repo | License | Lang | Windows | Last release | Last push | Archived |
|---|---|---|---|---|---|---|---|
| Ollama | github.com/ollama/ollama | MIT [O] | Go | Native Windows app/installer [C README] | v0.40.22 (2026-12-05); v0.40.23-rc0 (2026-12-14) [O] | 2026-12-16 | No |
| `ollama` Python client | (PyPI) | MIT [O] | Python | yes | 0.6.5 (2026-12-03) [O] | | |
| LM Studio app | lmstudio.ai | **Proprietary** [C terms] | n/a | Windows app | n/a | n/a | n/a |
| lmstudio-python SDK / `lms` CLI | github.com/lmstudio-ai/lmstudio-python, /lms | MIT [O] | Python / TS | yes | SDK 1.5.0 (2025-08-22); 1.6.0b1 (pre) [O] | SDK 2025-10-27; lms 2026-12-03 | No |
| llama.cpp | github.com/ggml-org/llama.cpp | MIT [O] | C/C++ | Prebuilt Windows builds (CPU, CUDA, Vulkan, HIP, SYCL) [I]; multimodal via `libmtmd` / `llama-server` [I]; v1.0.0 milestone announced [O README link] | b13358 (2026-12-15) [O] | 2026-12-16 | No |
| llama-cpp-python | github.com/abetlen/llama-cpp-python | MIT [O] | Python | **PyPI ships sdist only** (needs a compiler); prebuilt variants on GitHub releases [O] | v0.3.38 (2026-11-23) [O] | 2026-12-06 | No |
| ONNX Runtime | github.com/microsoft/onnxruntime | MIT [O] | C++ | `onnxruntime` 1.32.0 win_amd64/arm64, py>=3.11; `onnxruntime-gpu` 1.32.0 (CUDA) [O]; separate CUDA/WebGPU **plugin EP** releases [O] | v1.32.0 (2026-11-13) [O] | 2026-12-16 | No |
| ORT DirectML EP (`onnxruntime-directml`) | same | MIT | | **Lags: 1.24.4 (2026-03-17) vs 1.32 core** [O] | | | |
| DirectML | github.com/microsoft/DirectML | MIT [O] | C++ | **"DirectML is in maintenance mode"** (repo description and README); points 24H2+ users to Windows ML [C]. ORT docs describe it as sustained engineering, not deprecated [O secondary] | torch-directml 0.2.4.dev (2024-08) [O] | 2026-04-27 | No |
| Windows ML (new) | learn.microsoft.com/windows/ai/new-windows-ml; github.com/microsoft/WindowsAppSDK | MIT (SDK) [O] | C++/C#/Python | A Windows-maintained copy of ORT (system-wide or self-contained) with **dynamically acquired vendor EPs**; NPU/GPU vendor EPs need **Win11 24H2 (26100)+**; CPU and GPU-via-DirectML on all supported versions [C]. Python: `onnxruntime-windowsml` 1.30.1.x and `wasdk-Microsoft.Windows.AI.MachineLearning` 2.3.0 [O] | WinAppSDK 2.7.2 (2026-12-08) [O] | 2026-12-16 | No |
| ONNX Runtime GenAI | github.com/microsoft/onnxruntime-genai | MIT [O] | C++/Python | win_amd64/arm64 wheels [O] | 0.20.0 (2026-11-14) [O] | 2026-12-16 | No |
| OpenVINO (+GenAI) | github.com/openvinotoolkit/openvino | Apache-2.0 [O] | C++/Python | win_amd64 wheels, py>=3.11; Intel CPU/iGPU/NPU [O/I] | 2026.5.1 (2026-12-09) [O] | 2026-12-16 | No |
| CUDA (NVIDIA) | developer.nvidia.com | Proprietary EULA (redistributable DLLs allowed under NVIDIA terms [I]) | n/a | Fastest on NVIDIA; ctranslate2 needs CUDA 12 / cuDNN 9 [C] | n/a | n/a | n/a |

The GitHub API returned unusually low star counts for `microsoft/onnxruntime` (192) and `microsoft/onnxruntime-genai` (9), which do not reflect real adoption [O]. The cause is [U] (possibly a repo transfer or a metadata artifact).

| Runtime | Pros | Cons | Security risks | Reuse | Replaces | Rec. |
|---|---|---|---|---|---|---|
| llama.cpp (`llama-server`) | MIT; OpenAI-compatible HTTP; Vulkan works on AMD/Intel/NVIDIA; GGUF VLMs (Qwen-VL, Gemma); tiny footprint | Shipping per-backend binaries; flags churn | Unauthenticated HTTP by default (bind 127.0.0.1, set `--api-key`) [I]; **malicious GGUF parsing bugs**, so load only trusted model hashes [I] | High | Local LLM/VLM server | **Adopt** (bundled or downloaded on first run) |
| Ollama | Easiest UX; Windows installer; model library | Own model registry; extra daemon; cloud features | **CVE-2026-7482 "Bleeding Llama"** (unauthenticated heap OOB read via `/api/create`, fixed in 0.17.1) and **CVE-2025-63389** (missing auth on model-management endpoints) [O secondary]; no built-in auth; never expose beyond localhost | High (as backend) | Local LLM backend | **Optional plugin** (detect a user-installed Ollama; do not bundle) |
| LM Studio | Polished GUI, OpenAI-compatible server | **Proprietary; cannot redistribute** [C] | Closed binary | Medium | Local backend | **Optional** (user-installed, via the OpenAI-compatible endpoint) |
| llama-cpp-python | In-process | No Windows wheels on PyPI; lags upstream | Same GGUF risk | Low | none | **Avoid** in core (use the server) |
| ONNX Runtime | MIT; CPU everywhere; CUDA; plugin EPs | Python wheel requires py>=3.11 (fine for 3.12) | Low | High | VAD/TTS/vision small models | **Adopt** |
| Windows ML | OS-maintained ORT; vendor NPU/GPU EPs without bundling | 24H2+ for vendor EPs; WinAppSDK dependency; young Python story [I] | Low | High (later) | Accelerated ORT on NPU/GPU | **Adopt progressively** (feature-flag) |
| DirectML (direct or `onnxruntime-directml`) | Works on any DX12 GPU today | **Maintenance mode**; ORT DML wheel lags 8 minor versions [C/O] | Low | Low | none | **Avoid for new work** (only via Windows ML fallback) |
| OpenVINO | Best on Intel CPU/iGPU/NPU | Intel-centric | Low | Medium | Intel acceleration | **Optional** (or through the Windows ML OpenVINO EP) |
| ORT GenAI | LLM generation on ORT, NPU-ready (e.g. Fara-7B-onnx) | Fewer VLMs than GGUF | Low | Medium | Local LLM on NPU | **Optional / watch** |

### 2.2 Open multimodal and GUI-grounding models for screen understanding

VRAM estimates are **[I]**: Q4 GGUF ≈ 0.55–0.65 GB per billion parameters, plus vision tower/mmproj (0.5–1.5 GB), plus KV cache for 1–2 screenshots at 8–16k context (1–3 GB). bf16 ≈ 2 GB per billion parameters. Parameter counts are [O] (HF safetensors totals).

| Model (HF id) | Params [O] | Weights license [O] | Released [O] | Est. VRAM Q4 / bf16 [I] | GGUF / runtime | Role | Rec. |
|---|---|---|---|---|---|---|---|
| Qwen/Qwen3-VL-2B-Instruct | 2.1B | Apache-2.0 | 2025-10 | ~2–3 / ~5 GB | Official GGUF repos [O] | Light VLM | Optional (low-end) |
| Qwen/Qwen3-VL-4B-Instruct | 4.4B | Apache-2.0 | 2025-10 | ~3.5–5 / ~10 GB | GGUF [O] | Default local VLM on 6–8 GB GPUs | **Adopt** |
| Qwen/Qwen3-VL-8B-Instruct | 8.8B | Apache-2.0 | 2025-10 | ~6–8 / ~18 GB | GGUF [O] | Default local VLM on 8–12 GB GPUs | **Adopt** |
| Qwen/Qwen3-VL-30B-A3B-Instruct | 31B (3B active) | Apache-2.0 | 2025-09 | ~18–22 / ~62 GB; MoE experts can offload to CPU RAM [I] | GGUF [O] | High-end | Optional |
| Qwen/Qwen3-VL-32B-Instruct | 33B | Apache-2.0 | 2025-10 | ~20–24 / ~66 GB | GGUF [O] | High-end | Optional |
| Qwen/Qwen2.5-VL-3B-Instruct | 3.8B | **qwen-research (non-commercial)** | 2025-01 | ~3–4 GB | GGUF | Legacy | **Avoid** |
| Qwen/Qwen2.5-VL-7B / -32B | 8.3B / 33B | Apache-2.0 | 2025 | ~6–7 / ~20–24 GB | GGUF | Base of many GUI agents | Reference |
| Qwen/Qwen2.5-VL-72B | 73B | **qwen license** | 2025-01 | too large | | | Avoid |
| Qwen/Qwen3.5-4B / -9B / -27B / -35B-A3B (natively image-text-to-text) | 4.7B / 9.7B / 27.8B / 36B | Apache-2.0 | 2026-02 | ~3.5–5 / ~7–9 / ~17–20 / ~20–24 GB | [U] official GGUF; GPTQ/FP8 available [O] | Newer generalist VLMs | **Evaluate** (likely better than Qwen3-VL) |
| Qwen/Qwen3.8-27B | 27.8B | Apache-2.0 | 2026-08 | ~17–20 GB | [U] | High-end | Evaluate |
| Qwen/Qwen3.8-Flash-Next | ~180B | **qwen-community-1.0** | 2026-08 | n/a | | | Avoid (license + size) |
| Qwen/Qwen4-35B-A3B | 56.8B reported (MoE) | Apache-2.0 | **2026-12-03** | ~30+ GB [I] | [U] | Bleeding edge | Watch |
| google/gemma-3-4b/12b/27b-it, gemma-3n-E4B-it | 4.3B / 12.2B / 27.4B / 7.8B | **Gemma Terms (gated)** | 2025 | ~3–5 / ~8–10 / ~17–20 GB | GGUF | Generalist | **Avoid** (use Gemma 4) |
| google/gemma-4-E2B-it / E4B-it (any-to-any) | 5.1B / 8.0B total (effective 2B/4B) | **Apache-2.0, ungated** | 2026-03 | ~3–4 / ~4–6 GB | Official QAT q4_0 and w4a16 variants [O] | Small multimodal (incl. audio in "any-to-any" [I]) | **Adopt (evaluate pt-BR)** |
| google/gemma-4-12B-it / 26B-A4B-it / 31B-it | 12.0B / 25.8B (4B active) / 31.3B | Apache-2.0 | 2026-03/05 | ~8–10 / ~16–18 / ~19–22 GB | Official QAT GGUF for 12B [O] | Generalist VLM | Optional |
| ByteDance-Seed/UI-TARS-1.5-7B | 8.3B (Qwen2.5-VL-7B architecture [O]) | Apache-2.0 | 2025-04 | ~6–7 / ~17 GB | Community GGUF [I] | **GUI grounding + actions** | **Adopt as grounding option**; note **repos archived** [O] (UI-TARS-2 announced; open-weight status [U]) |
| microsoft/Fara-7B (+ Fara-7B-onnx) | 8.3B (qwen2_5_vl) | **MIT** | 2025-10 | ~6–7 / ~17 GB | ONNX build for ORT/NPU [O] | Computer-use agent model (web-focused [I]) | **Adopt as grounding option** |
| microsoft/Fara1.5-4B / -9B / -27B | 4.5B / 9.4B (base Qwen3.5-9B [O]) / 27.4B | **MIT** | 2026-05/07 | ~3.5–4.5 / ~7–8 / ~17–20 GB | [U] | Newer CUA models | **Evaluate (top candidate)** |
| xlangai/OpenCUA-7B | 8.3B | MIT | 2025-07 | ~6–7 GB | | CUA model | Reference |
| Hcompany/Holo1.5-7B | 8.3B | Apache-2.0 | 2025-09 | ~6–7 GB | | GUI localization | Reference / evaluate |
| microsoft/OmniParser-v2.0 | YOLO detector + Florence-2-base captioner | MIT on HF; **icon_detect_v3 MIT since 2026-07; older detectors AGPL** [C] | 2025-02 (updated 2026-09) | ~2–4 GB; CPU possible [I] | PyTorch `.pt` weights | Screen-to-element parser (set-of-marks) | **Reference**; reimplement inference without `ultralytics` (AGPL) and avoid pickle `.pt` loading of untrusted files |
| microsoft/Florence-2-base / -large | 0.23B / 0.77B | MIT | 2024-06 | <1 / ~2 GB; CPU OK | ONNX exports exist [I] | OCR / captioning / region grounding | **Optional** (lightweight helper) |
| microsoft/Phi-4-multimodal-instruct | 5.6B | MIT | 2025-02 | ~4–5 GB | ONNX [I] | Vision + speech + text | Optional |

Key takeaways [I]:
- The strongest permissive local options as of Dec 2026 are **Qwen3-VL / Qwen3.5 (Apache-2.0)**, **Gemma 4 (Apache-2.0)**, and **Fara / Fara1.5 (MIT)** for computer-use grounding.
- A 7–9B grounding model at Q4 fits **8 GB VRAM**. 4B-class models run on 6 GB and on NPU-class hardware only with ONNX/Windows ML builds.
- Always prefer the **UI Automation accessibility tree** over pixels when available. Use VLM grounding as a fallback, which reduces both latency and VRAM needs.

---

## 3. Orchestration

| Project | Repo | License | Lang | Last release | Last push | Archived | Status notes |
|---|---|---|---|---|---|---|---|
| MCP specification | github.com/modelcontextprotocol/modelcontextprotocol; modelcontextprotocol.io/specification/latest | Repo license field NOASSERTION [O] | Spec (TS schema) | **2026-07-28** (RC 2026-05-29); previous 2025-11-25 [O][C] | 2026-12-15 | No | The 2026-07-28 spec describes stateless, self-contained requests, per-request capability negotiation, `server/discover`, elicitation, and opt-in extensions (Tasks, Skills over MCP, MCP Apps) [C] |
| MCP Python SDK (`mcp`) | github.com/modelcontextprotocol/python-sdk | MIT [O] | Python | **v2.3.0 (2026-10-02)**; v1.30.0 maintenance line (2026-09-07) [O] | 2026-12-15 | No | README says Python 3.11+; stdio, Streamable HTTP, SSE [C] |
| OpenAI Agents SDK | github.com/openai/openai-agents-python | MIT | Python | 0.27.0; 1.0 alpha [O] | 2026-12-16 | No | Realtime agents with `gpt-realtime-2.1`; MCP tools [C] |
| LangGraph | github.com/langchain-ai/langgraph | MIT [O] | Python | langgraph 1.3.3 (2026-12-12) [O] | 2026-12-15 | No | Durable execution, human-in-the-loop interrupts [C] |
| Semantic Kernel | github.com/microsoft/semantic-kernel | MIT [O] | C#/Python | python-1.48.0 (2026-12-08) [O] | 2026-12-15 | No | README: **"Semantic Kernel is now Microsoft Agent Framework"**; MAF is the successor [C] |
| AutoGen | github.com/microsoft/autogen | Code MIT (PyPI); repo field CC-BY-4.0 [O] | Python | python-v0.7.5 (2025-09-30) [O] | 2026-11-12 | **Yes** | **Archived; no bug or security fixes; migrate to MAF** [C] |
| Microsoft Agent Framework | github.com/microsoft/agent-framework | MIT [O] | Python/.NET | python-1.28.0 (2026-12-15) [O] | 2026-12-16 | No | **1.0 GA on 2026-04-03** (Python and .NET) [O secondary; Microsoft devblog]; successor to SK and AutoGen [C] |
| PydanticAI | github.com/pydantic/pydantic-ai | MIT [O] | Python | v2.81.0 (2026-12-11) [O] | 2026-12-16 | No | Typed agent loop, model fallback, realtime/voice, Temporal durability, MCP [C] |

| Framework | Pros | Cons | Security | Reuse | Rec. |
|---|---|---|---|---|---|
| `mcp` SDK | Standard tool interop; lets the agent expose and consume tools (UIA, filesystem, browser) | v1 to v2 migration happened in 2026 [O]; spec moves fast | **Tool poisoning / untrusted servers**: the spec requires user consent before tool invocation and treats tool annotations as untrusted [C] | High | **Adopt** |
| Thin custom loop | Full control over latency-critical voice turn-taking, interruption, safety gates and action confirmation; small dependency graph | You own retries, tracing and memory | Smaller attack surface | n/a | **Adopt (core)** |
| PydanticAI | Typed, provider-agnostic, light; MCP client | Very fast release cadence (v2.81) [O]: pin versions | Low | Medium | **Optional** (model/provider abstraction inside the thin loop) |
| OpenAI Agents SDK | Best fit for OpenAI Realtime | OpenAI-centric; 1.0 alpha churn | Low | Medium | **Optional** (cloud-OpenAI adapter only) |
| LangGraph | Durable graphs, checkpoints, HITL | Heavy abstractions for a realtime desktop loop | Low | Low–Medium | **Reference** |
| Microsoft Agent Framework | GA, A2A + MCP, .NET parity | Azure/Foundry-leaning; heavier | Low | Low–Medium | **Reference** (consider if a .NET shell is chosen) |
| Semantic Kernel | Mature | Superseded by MAF [C] | Low | Low | **Avoid for new work** |
| AutoGen | none | **Archived** [C] | Unpatched vulnerabilities possible [C] | Low | **Avoid** |

**Recommendation:** keep a **thin custom loop** (perceive → plan → confirm → act → verify) built on asyncio, with **MCP as the tool boundary** and a provider interface (`RealtimeProvider`, `ChatProvider`, `STT`, `TTS`, `Grounder`). Frameworks add latency, abstractions and churn in exactly the realtime path where control matters most. Borrow patterns (LangGraph checkpoints, Pipecat frame pipeline, Agents SDK guardrails) without depending on them.

---

## 4. Desktop UI

### 4.1 Facts

| Framework | Repo | License | Lang | Latest stable (date) [O] | Last push | Archived |
|---|---|---|---|---|---|---|
| Tauri 2 | github.com/tauri-apps/tauri | Apache-2.0 per API; dual MIT/Apache-2.0 per project [I] | Rust + web | **v2.13.1 (2026-12-12)**; v3.0.0-alpha.7 in progress (2026-12-13) | 2026-12-16 | No |
| Electron | github.com/electron/electron | MIT | C++/JS | **v45.7.0 (2026-12-09)**; v46 beta | 2026-12-16 | No |
| WinUI 3 (WinAppSDK) | github.com/microsoft/microsoft-ui-xaml | MIT | C++/C# | WinAppSDK **2.7.2 (2026-12-08)** | 2026-12-16 | No |
| WPF | github.com/dotnet/wpf | MIT | C# | .NET 10.0.16 (2026-12-08) | 2026-12-16 | No |
| Avalonia | github.com/AvaloniaUI/Avalonia | MIT (Avalonia XPF is separate, commercial) [I] | C# | **12.2.2 (2026-12-15)** | 2026-12-15 | No |
| Flutter Desktop | github.com/flutter/flutter | BSD-3-Clause | Dart | Stable releases are tags, not GitHub releases [U] | 2026-12-16 | No |
| Qt for Python (PySide6) | PyPI PySide6; code.qt.io (GitHub mirror pyside/pyside-setup) | **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** [O] | Python/C++ | **6.12.1 (2026-12-01)**, py 3.10–3.15, win_amd64/arm64 [O] | 2026-12-15 | No |
| pywebview (lightweight alternative) | github.com/r0x0r/pywebview | BSD-3 | Python | 6.2.1 (2026-04-15) | 2026-12-14 | No |

### 4.2 Comparison for an always-on-top voice/agent overlay

RAM figures are **[H]** order-of-magnitude estimates for an idle overlay plus tray. They must be benchmarked on the target machine. Local models will dominate memory (GBs) anyway, so the UI delta is secondary.

| Criterion | PySide6 / QML | Tauri 2 (+ Python sidecar) | Electron (+ Python sidecar) | WinUI 3 | WPF | Avalonia | Flutter Desktop |
|---|---|---|---|---|---|---|---|
| Idle RAM [H] | ~70–150 MB incl. Python | ~70–150 MB (small Rust core + WebView2 processes) + sidecar | ~150–300 MB + sidecar | ~40–90 MB + sidecar | ~40–80 MB + sidecar | ~50–100 MB + sidecar | ~40–90 MB + sidecar |
| Transparent frameless overlay | Yes: frameless hint + transparent QML window [I] | Yes (`transparent`, `decorations: false`) [I] | Yes (`transparent`, `frame: false`) [I] | **Hard**: needs Win32 interop (layered window); WebView2/SwapChainPanel cannot be transparent [O Q&A/docs] | Yes (`AllowsTransparency`, layered window; perf cost) [I] | Yes (`TransparencyLevelHint`; Windows supports all levels) [O docs] | Via plugins (`flutter_acrylic`, `window_manager`) [O] |
| Click-through | `Qt::WindowTransparentForInput` (whole window) or input masks [I] | `setIgnoreCursorEvents` is whole-window; selective needs native hit-testing; a Win10 bug was reported [O issues] | `setIgnoreMouseEvents(true, {forward:true})` for selective pass-through [I] | `WS_EX_TRANSPARENT` via interop; use a separate overlay window [O] | `WS_EX_TRANSPARENT` via interop [I] | Via native handle + Win32 style (no first-class API; discussion #11911) [O] | Plugin / native code [I] |
| Tray icon | `QSystemTrayIcon` [I] | Built-in tray API [I] | Built-in `Tray` [I] | No built-in; community `H.NotifyIcon` [I] | WinForms NotifyIcon / H.NotifyIcon [I] | Built-in `TrayIcon` [I] | Plugin (`tray_manager`) [I] |
| 60 fps animations | QML scene graph (RHI/D3D11) [I] | CSS/WebGL in WebView2 [I] | Chromium [I] | Composition APIs [I] | Storyboards OK; layered windows slower [I] | Compositor animations [I] | Skia/Impeller [I] |
| Packaging | PyInstaller onedir or Nuitka; ~100–250 MB | MSI/NSIS, small shell (~5–15 MB) + Python sidecar bundle [I] | electron-builder, ~150 MB+ [I] | MSIX or unpackaged; WinAppSDK runtime | .NET single-file / MSIX | .NET single-file | MSIX/exe |
| Single-process with Python core | **Yes** | No (IPC: stdio/WebSocket/named pipe) | No | No | No | No | No |
| Contributor friendliness | Python devs; QML is a moderate learning curve | Huge web pool + some Rust | Huge web pool | Narrow (C#/C++, Windows-only) | C# devs, mature | C# devs, cross-platform | Dart pool, smaller desktop niche |
| Licensing | **LGPL obligations** (see 4.3) | MIT/Apache | MIT | MIT | MIT | MIT | BSD-3 |
| Security notes | Avoid `QtWebEngine` unless needed (Chromium patch cadence) [I] | Strict capabilities/allowlist for IPC to the agent; XSS in UI becomes agent control [I] | Same XSS-to-RCE class; must track Chromium updates [I] | Low | Low | Low | Low |
| **Recommendation** | **Adopt** | **Optional alternative** (if the team is web-first) | **Avoid** | **Avoid** | Reference (only if a C# shell is chosen) | Optional (if a C# shell is chosen) | Avoid |

### 4.3 PySide6 / Qt LGPL obligations when distributing with PyInstaller or Nuitka

From the Qt LGPL obligations page [C], with packaging implications [I]:
1. **Dynamic linking.** Ship Qt as separate DLLs. PyInstaller **onedir** keeps `Qt6*.dll` replaceable. **Onefile** extracts to a temp dir at runtime, so replacement is technically possible but impractical; prefer onedir. Nuitka standalone keeps Qt DLLs separate, but **do not statically link** Qt.
2. **User must be able to replace or relink Qt** and run the result. Document how to swap the DLLs (and the PySide6 `.pyd` modules). Do not use signing or integrity checks that block a modified Qt (LGPLv3 "installation information").
3. **Provide Qt (and PySide6) source** for the exact versions shipped, including any modifications, or a written offer. Linking to the exact upstream tarballs plus a mirror is common practice [I].
4. **Ship the LGPL-3.0 text and a prominent notice** that Qt/PySide6 are used (an About dialog plus a `THIRD_PARTY_NOTICES` file).
5. **No EULA terms that forbid reverse engineering** needed for relinking [C].
6. **Avoid GPL-only Qt modules** (some add-ons are GPL/commercial only) [C]. Prefer the `PySide6-Essentials` wheel and audit any `PySide6-Addons` modules used [I].
7. Some **app stores** may impose terms incompatible with LGPL [C]. Check before Microsoft Store distribution (an MSIX sideload or a winget manifest is fine [I]).

Packagers:
- **PyInstaller** 6.22.3 (2026-09-12): GPL-2.0-or-later **with a bootloader exception**, so bundled apps may use any license [O PyPI]. Known AV false positives are mitigated with code signing [I].
- **Nuitka** 4.4.3 (2026-12-12): **AGPL-3.0 plus a runtime exception** covering compiled output [O/I]. A commercial edition exists. Larger build times; often fewer AV flags [H].

---

## 5. Cross-cutting security risks

| Risk | Where | Mitigation [I] |
|---|---|---|
| Prompt injection from screen text, web pages or documents driving actions | Every VLM/LLM path | Treat screen content as untrusted data; action allowlists; confirmation for destructive or financial actions; per-app policies |
| API key exposure | OpenAI Realtime, Gemini Live, ElevenLabs | Windows Credential Manager (DPAPI); ephemeral client secrets/tokens for any webview client [C] |
| Unauthenticated local inference servers | Ollama (CVE-2026-7482, CVE-2025-63389) [O], llama-server | Bind to 127.0.0.1; random port + API key; refuse remote binding; version floor |
| Malicious model files | GGUF parsing bugs; PyTorch pickle (`.pt`) checkpoints (OmniParser, Whisper) | Pin SHA-256 of downloaded models; prefer safetensors/ONNX/GGUF from official orgs; never `torch.load` untrusted files |
| Archived or stale dependencies | AutoGen, UI-TARS repos, rhasspy/piper, py-webrtcvad, speexdsp bindings, DeepFilterNet releases | Avoid or isolate; track advisories |
| Always-on microphone privacy | Wake word, VAD | PTT default; visible mic indicator; local-only wake processing |
| Data egress | Cloud mode (audio + screenshots) | Explicit mode indicator; redaction (blur password fields via UIA); hybrid mode keeps raw pixels local |
| MCP tool poisoning | Third-party MCP servers | Consent per tool [C]; signed or allowlisted servers; least privilege |
| Web-UI to agent bridge | Tauri/Electron variants | Strict CSP; capability-scoped IPC; no remote content |
| Binary blobs | livekit FFI, ctranslate2, CUDA DLLs | Pin versions; verify wheel hashes (`pip --require-hashes`) |

---

## 6. Component mapping (what replaces what in the Skydive-like architecture)

| Component | Primary choice | Alternatives / plugins |
|---|---|---|
| Activation | Global hotkey (PTT) | openWakeWord (custom-trained), sherpa-onnx KWS |
| Mic capture / playback | sounddevice | PyAudioWPatch (loopback), NAudio (C# shell) |
| AEC / NS | livekit rtc APM | Windows communications mode + Voice Clarity; pyrnnoise; DeepFilterNet |
| VAD / barge-in | Silero VAD (ONNX) | webrtcvad-wheels pre-gate |
| STT | faster-whisper (CUDA) / pywhispercpp (CPU/Vulkan) | Qwen3-ASR, sherpa-onnx, cloud realtime |
| Speech-to-speech | OpenAI Realtime / Gemini Live | LiveKit Agents / Pipecat (reference) |
| LLM / VLM local | llama.cpp server + Qwen3-VL / Qwen3.5 / Gemma 4 | Ollama, LM Studio (user-installed), ORT GenAI, OpenVINO GenAI |
| GUI grounding | UIA tree → Fara / Fara1.5 or UI-TARS-1.5 | OmniParser-style parser (re-implemented), Florence-2 |
| TTS | Windows OneCore (Maria/Daniel) | Piper (out-of-process, CC0 pt-BR voices), Kokoro (GPL G2P caveat), ElevenLabs, Qwen3-TTS |
| Orchestration | Thin loop + `mcp` | PydanticAI, Agents SDK adapters |
| Acceleration | ONNX Runtime → Windows ML | CUDA, OpenVINO |
| UI | PySide6/QML | Tauri 2 + sidecar |
| Packaging | PyInstaller onedir + code signing | Nuitka |

---

## 7. Open questions / UNKNOWNs to resolve with prototypes

1. **[H]** Real idle RAM, CPU and GPU of a PySide6 QML overlay with click-through vs Tauri 2 on Windows 11 24H2/25H2. Benchmark task needed.
2. **[U]** Whether `Windows.Media.SpeechRecognition` offers offline pt-BR dictation on a stock pt-BR Windows 11 install.
3. **[U]** Gemini Live current GA model name (`gemini-3.8-live` vs `gemini-4-live`) and pricing; realtime image-input support details for `gpt-realtime-2.1`.
4. **[H]** pt-BR WER: faster-whisper large-v3-turbo vs Qwen3-ASR-1.7B on the project's own test set.
5. **[U]** Licensing of Fara1.5 training data and any usage-policy addenda beyond MIT (read the full model cards before shipping).
6. **[U]** Whether UI-TARS-2 weights are open; the UI-TARS repos were archived without a visible notice [O].
7. **[H]** Whether a permissive pt-BR G2P can replace espeak-ng for Kokoro without quality loss.
8. **[U]** Exact Porcupine free-tier status (official confirmation).
9. **[U]** Cause of the anomalous GitHub star counts for `microsoft/onnxruntime`, `onnxruntime-genai` and `agent-framework` (irrelevant to the decision, but noted).

---

## 8. Sources (all accessed 2026-12-16)

GitHub repositories (metadata via `gh api repos/...`, releases via `gh release list`, READMEs/licenses via the contents API):
- https://github.com/openai/openai-python
- https://github.com/openai/openai-agents-python
- https://github.com/openai/openai-realtime-agents
- https://github.com/googleapis/python-genai
- https://github.com/livekit/agents (README, MODEL_LICENSE)
- https://github.com/livekit/python-sdks (livekit-rtc/livekit/rtc/apm.py)
- https://github.com/pipecat-ai/pipecat
- https://github.com/openai/whisper
- https://github.com/SYSTRAN/faster-whisper
- https://github.com/ggml-org/whisper.cpp
- https://github.com/absadiki/pywhispercpp
- https://github.com/snakers4/silero-vad
- https://github.com/wiseman/py-webrtcvad
- https://github.com/daanzu/py-webrtcvad-wheels
- https://github.com/hexgrad/kokoro
- https://github.com/thewh1teagle/kokoro-onnx
- https://github.com/thewh1teagle/espeakng-loader
- https://github.com/espeak-ng/espeak-ng
- https://github.com/rhasspy/piper
- https://github.com/OHF-Voice/piper1-gpl (README, docs/LICENSING.md, docs/COMMERCIAL_USE.md, docs/VOICES.md)
- https://github.com/elevenlabs/elevenlabs-python
- https://github.com/PortAudio/portaudio
- https://github.com/spatialaudio/python-sounddevice
- https://github.com/s0d3s/PyAudioWPatch (README, LICENSE.txt)
- https://github.com/s0d3s/capture-system-or-process-audio
- https://github.com/naudio/NAudio
- https://github.com/xiongyihui/speexdsp-python
- https://github.com/xiongyihui/python-webrtc-audio-processing
- https://github.com/xiph/rnnoise
- https://github.com/pengzhendong/pyrnnoise
- https://github.com/Rikorose/DeepFilterNet
- https://github.com/nateshmbhat/pyttsx3
- https://github.com/enthought/comtypes
- https://github.com/pywinrt/pywinrt
- https://github.com/dscripka/openWakeWord
- https://github.com/Picovoice/porcupine
- https://github.com/k2-fsa/sherpa-onnx
- https://github.com/QwenLM/Qwen3-ASR
- https://github.com/QwenLM/Qwen3-TTS
- https://github.com/ollama/ollama
- https://github.com/lmstudio-ai/lmstudio-python
- https://github.com/lmstudio-ai/lms
- https://github.com/ggml-org/llama.cpp
- https://github.com/abetlen/llama-cpp-python
- https://github.com/microsoft/onnxruntime
- https://github.com/microsoft/onnxruntime-genai
- https://github.com/microsoft/DirectML
- https://github.com/microsoft/WindowsAppSDK
- https://github.com/microsoft/Windows-Machine-Learning
- https://github.com/openvinotoolkit/openvino
- https://github.com/QwenLM/Qwen3-VL (Qwen2.5-VL redirects here)
- https://github.com/google-deepmind/gemma
- https://github.com/bytedance/UI-TARS
- https://github.com/bytedance/UI-TARS-desktop
- https://github.com/microsoft/OmniParser (README, requirements.txt)
- https://github.com/microsoft/fara
- https://github.com/microsoft/foundry-local
- https://github.com/modelcontextprotocol/modelcontextprotocol
- https://github.com/modelcontextprotocol/python-sdk
- https://github.com/langchain-ai/langgraph
- https://github.com/microsoft/semantic-kernel
- https://github.com/microsoft/autogen
- https://github.com/microsoft/agent-framework
- https://github.com/pydantic/pydantic-ai
- https://github.com/tauri-apps/tauri
- https://github.com/electron/electron
- https://github.com/microsoft/microsoft-ui-xaml
- https://github.com/dotnet/wpf
- https://github.com/AvaloniaUI/Avalonia
- https://github.com/flutter/flutter
- https://github.com/pyinstaller/pyinstaller
- https://github.com/Nuitka/Nuitka
- https://github.com/pyside/pyside-setup
- https://github.com/r0x0r/pywebview

PyPI JSON API (`https://pypi.org/pypi/<name>/json`) for: openai, google-genai, livekit-agents, livekit, pipecat-ai, openai-whisper, faster-whisper, ctranslate2, pywhispercpp, silero-vad, webrtcvad, webrtcvad-wheels, kokoro, kokoro-onnx, misaki, espeakng-loader, phonemizer, piper-tts, elevenlabs, sounddevice, PyAudioWPatch, pyaudio, speexdsp, webrtc-audio-processing, deepfilternet, pyrnnoise, pyttsx3, comtypes, winrt-Windows.Media.SpeechSynthesis, winrt-Windows.Media.SpeechRecognition, winrt-runtime, openwakeword, pvporcupine, ollama, lmstudio, llama-cpp-python, onnxruntime, onnxruntime-gpu, onnxruntime-directml, onnxruntime-genai, onnxruntime-windowsml, wasdk-Microsoft.Windows.AI.MachineLearning, openvino, openvino-genai, sherpa-onnx, mcp, openai-agents, langgraph, semantic-kernel, autogen-agentchat, agent-framework, pydantic-ai, PySide6, PySide6-Essentials, pyinstaller, nuitka, pywebview.

Hugging Face model API (`https://huggingface.co/api/models/<id>`) and model cards:
- Qwen/Qwen2.5-VL-3B/7B/32B/72B-Instruct; Qwen/Qwen3-VL-2B/4B/8B/30B-A3B/32B-Instruct; Qwen/Qwen3.5-4B/9B/27B/35B-A3B; Qwen/Qwen3.8-27B; Qwen/Qwen3.8-Flash-Next; Qwen/Qwen4-35B-A3B; Qwen/Qwen3-ASR-0.6B-hf, Qwen/Qwen3-ASR-1.7B (card); Qwen/Qwen3-TTS-12Hz-0.6B-Base (card)
- google/gemma-3-4b-it, gemma-3-12b-it, gemma-3-27b-it, gemma-3n-E4B-it; google/gemma-4-E2B-it, gemma-4-E4B-it, gemma-4-12B-it, gemma-4-26B-A4B-it, gemma-4-31B-it
- ByteDance-Seed/UI-TARS-1.5-7B; microsoft/Fara-7B, Fara-7B-onnx, Fara1.5-4B/9B/27B; xlangai/OpenCUA-7B; Hcompany/Holo1.5-7B
- microsoft/OmniParser-v2.0; microsoft/Florence-2-base, Florence-2-large; microsoft/Phi-4-multimodal-instruct
- hexgrad/Kokoro-82M (README.md, VOICES.md); onnx-community/Kokoro-82M-v1.0-ONNX; rhasspy/piper-voices (pt/pt_BR tree)
- openai/whisper-large-v3-turbo; Systran/faster-whisper-large-v3

Documentation and articles:
- https://developers.openai.com/api/docs/guides/realtime (redirect target of platform.openai.com/docs/guides/realtime)
- https://developers.openai.com/api/docs/models/gpt-realtime-2.1 (via search results)
- https://community.openai.com/t/new-realtime-models-on-the-api-gpt-realtime-2-1-and-gpt-realtime-2-1-mini/1385896 (via search results)
- https://www.marktechpost.com/2026/07/06/openai-gpt-realtime-2-1-mini-reasoning-realtime-api/ (via search results)
- https://aistudio.google.com/docs/live-api (redirect target of ai.google.dev/gemini-api/docs/live)
- https://firebase.google.com/docs/ai-logic/live-api/limits-and-specs
- https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/2-5-flash-live-api (via search results)
- https://modelcontextprotocol.io/specification/latest
- https://www.qt.io/licensing/open-source-lgpl-obligations
- https://lmstudio.ai/app-terms
- https://learn.microsoft.com/en-us/windows/ai/new-windows-ml/overview
- https://learn.microsoft.com/en-in/windows/ai/new-windows-ml/supported-execution-providers (via search results)
- https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html (via search results)
- https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nn-audioclient-iacousticechocancellationcontrol
- https://support.microsoft.com/en-us/windows/appendix-a-supported-languages-and-voices-4486e345-7730-53da-fcfe-55cc64300f01
- https://github.com/gexgd0419/NaturalVoiceSAPIAdapter (via search results)
- https://support.microsoft.com/en-US/accessibility/windows/voice-access/history-of-voice-access-updates (via search results)
- https://www.windowscentral.com/software-apps/windows-11/microsoft-moves-on-from-speech-recognition-on-windows-11 (via search results)
- https://www.windowscentral.com/software-apps/windows-11/all-windows-11-pcs-will-soon-support-this-ai-feature-once-exclusive-to-surface-no-npu-required (via search results)
- https://picovoice.ai/pricing (via search results; the direct fetch returned empty content)
- https://community.home-assistant.io/t/fyi-picovoice-confirmed-free-tier-accesskeys-will-stop-working-after-june-30-2026/1012744 (via search results)
- https://picovoice.ai/docs/terms-of-use/ (via search results)
- https://nvd.nist.gov/vuln/detail/CVE-2025-63389 (via search results)
- https://www.tenable.com/cve/CVE-2026-7482 (via search results)
- https://thehackernews.com/2026/05/ollama-out-of-bounds-read-vulnerability.html (via search results)
- https://www.securityweek.com/critical-bug-could-expose-300000-ollama-deployments-to-information-theft/ (via search results)
- https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/ (via search results)
- https://visualstudiomagazine.com/articles/2026/04/06/microsoft-ships-production-ready-agent-framework-1-0-for-net-and-python.aspx (via search results)
- https://pypi.org/project/Nuitka (user manual, license section; via search results)
- https://nuitka.net/doc/commercial-license.html (via search results)
- https://github.com/tauri-apps/tauri/issues/11461 and https://github.com/tauri-apps/tauri/issues/9250 (via search results)
- https://learn.microsoft.com/en-us/answers/questions/1418063/(winui3)-semi-transparent-window-click-through-win (via search results)
- https://learn.microsoft.com/en-us/windows/apps/windows-app-sdk/composition (via search results)
- https://microsoft.github.io/microsoft-ui-reactor/main/windowing-advanced/ (via search results)
- https://docs.avaloniaui.net/docs/platform-specific-guides/windows (via search results)
- https://avaloniaui.net/blog/avalonia-12 (via search results)
- https://github.com/AvaloniaUI/Avalonia/discussions/11911 (via search results)
- https://flutter.dev/blog/desktop-windowing-apis (via search results)
- https://pub.dev/documentation/flutter_acrylic/latest/ (via search results)
