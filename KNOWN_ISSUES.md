# Known issues

* **Idle RAM with GPU speech recognition is ~800 MB** (CUDA runtime). Without voice: ~110 MB. Workaround: CPU Whisper.
* **No echo cancellation yet**: on open speakers barge-in uses a stricter profile (~290 ms) to avoid self-interruption.
* **First reply latency with local models** is 1–4 s depending on prompt-cache warmth; tool schemas make the first
  prompt ~3.8 k tokens.
* **Cloud providers untested live** (OpenAI, Anthropic, Gemini, OpenRouter, OpenAI Realtime): tested against mocked
  HTTP/WebSocket only.
* **Input to elevated (administrator) windows is dropped by Windows**; such windows are blocked by policy.
* **`PrintWindow` may return black** for some GPU-rendered windows; capture falls back to a screen crop (window must be visible).
* Large accessibility trees (browsers) are fetched fully before the element cap is applied.
* Settings dialog uses the native style; a few labels are English only.
* `sounddevice` emits a NumPy deprecation warning.
