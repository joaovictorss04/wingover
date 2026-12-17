# Known issues

* **Idle RAM with GPU speech recognition is ~800 MB** (CUDA runtime). Without voice: ~110 MB. Workaround: CPU Whisper.
* **No echo cancellation yet**: on open speakers barge-in uses a stricter profile (~290 ms) to avoid self-interruption;
  a text-level echo filter drops transcripts that repeat the assistant's own words, but a real AEC is still missing.
* **First reply latency with local models**: the prompt cache is warmed at start (~0.15 s to the first word for a
  short answer); after a screenshot turn or a model restart the first reply can take 1–4 s again (~3.5 k-token prompt).
* **Speech recognition takes 13–35 s to load on a cold start** (CUDA + model from disk); voice commands are not
  heard until it is ready. Later loads in the same Windows session are faster.
* **Instant commands are measured in parts, not yet end to end with a microphone**: ~220 ms end-of-speech wait +
  ~80 ms GPU transcription + ~50 ms launch on the reference PC; the app's own start-up comes on top (File Explorer
  ~180 ms, Calculator ~700 ms). Prediction needs GPU speech recognition; on CPU the 550 ms pause applies.
* **"Abre o teste um" style requests (files by name) still go to the model**; a fast file search is planned.
* **Cloud providers untested live** (OpenAI, Anthropic, Gemini, OpenRouter, OpenAI Realtime): tested against mocked
  HTTP/WebSocket only.
* **Input to elevated (administrator) windows is dropped by Windows**; such windows are blocked by policy.
* **`PrintWindow` may return black** for some GPU-rendered windows; capture falls back to a screen crop (window must be visible).
* Large accessibility trees (browsers) are fetched fully before the element cap is applied.
* Settings dialog uses the native style; a few labels are English only.
* `sounddevice` emits a NumPy deprecation warning.
