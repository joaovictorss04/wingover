# Known issues

* **Idle RAM with GPU speech recognition is ~800 MB** (CUDA runtime). Without voice: ~110 MB. Workaround: CPU Whisper.
* **No echo cancellation yet**: on open speakers barge-in uses a stricter profile (~290 ms) to avoid self-interruption;
  a text-level echo filter drops transcripts that repeat the assistant's own words, but a real AEC is still missing.
* **First reply latency with local models**: the prompt cache is warmed at start (~0.15 s to the first word for a
  short answer); after a screenshot turn or a model restart the first reply can take 1–4 s again (~3.5 k-token prompt).
* **Cloud providers untested live** (OpenAI, Anthropic, Gemini, OpenRouter, OpenAI Realtime): tested against mocked
  HTTP/WebSocket only.
* **Input to elevated (administrator) windows is dropped by Windows**; such windows are blocked by policy.
* **`PrintWindow` may return black** for some GPU-rendered windows; capture falls back to a screen crop (window must be visible).
* Large accessibility trees (browsers) are fetched fully before the element cap is applied.
* Settings dialog uses the native style; a few labels are English only.
* `sounddevice` emits a NumPy deprecation warning.
