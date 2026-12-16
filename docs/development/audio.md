# Audio and speech layer

Modules: `wingover.audio.{devices,stream,playback,resample,vad,frontend,speaker}` and the speech
providers `wingover.providers.{windows_tts,local_stt,openai_audio}`.

```
mic (WASAPI) ─► MicStream ─► VoiceFrontend ─► Silero VAD ─► Segmenter ─► SpeechToText ─► UserUtterance
                                   │                              └► SpeechStarted / SpeechEnded / BargeIn
model text deltas ─► Speaker ─► sentence splitter ─► TextToSpeech ─► Player (WASAPI) ─► speakers
                        ▲ interrupt() on BargeIn / stop
```

## Parameters and why

| Parameter | Value | Rationale |
|---|---|---|
| Capture rate | 16 kHz mono int16 | Native rate of Silero VAD and Whisper; a third of the bandwidth of 48 kHz. WASAPI shared mode converts for us (`WasapiSettings(auto_convert=True)`); if a driver refuses, we open the native rate and resample with `StreamResampler`. |
| Frame | 32 ms (512 samples) | Silero VAD's fixed window at 16 kHz. Also the granularity of barge-in detection. |
| Playback | device native rate (usually 48 kHz), float32, 10 ms blocks, `latency="low"` | The callback pulls from an in-memory queue; `interrupt()` empties it, so the next block is silent. |
| Resampling | Kaiser-windowed sinc, 8 zero crossings, cutoff 0.95 × lower Nyquist | Pure numpy; > 37 dB alias rejection in tests; the streaming version matches the batch one to within 1 LSB. |
| VAD | Silero VAD v6.3 ONNX (MIT), threshold 0.5, negative threshold = threshold − 0.15 | Same hysteresis as the official `get_speech_timestamps`. Energy VAD is a dependency-free fallback. |
| min_speech_ms | 160 ms | Rejects clicks and keyboard noise. |
| min_silence_ms | 550 ms | End of turn. Shorter values cut users who pause mid-sentence; a semantic end-of-turn model is on the roadmap. |
| speech_pad_ms | 200 ms | Pre-roll and tail kept around the segment so STT sees the first phoneme. |
| Barge-in (default) | threshold 0.75, 260 ms of speech | Conservative for laptop speakers, where the mic hears the assistant. |
| Barge-in (headset) | threshold ≈ 0.6, ≈ 96 ms | Use with headphones: no echo, so the user can interrupt almost instantly. |
| STT | faster-whisper `small`; CUDA float16 when a GPU and cuBLAS 12 are loadable, otherwise CPU int8 | `small` transcribed the test sentence correctly where `base` did not ("olá mundo" became "o Lamundo"). With the GPU, `small` is fast enough for every turn. On CPU-only machines `base` is the latency-oriented choice. |
| Local TTS | Windows OneCore voices (pt-BR: Maria, Daniel) via WinRT | Free, offline, about 10–100 ms per sentence. |

## Measurements (dev machine: 6-core desktop CPU, RTX 3060 12 GB, Windows 11, WASAPI headphones)

Numbers come from `tests/integration/test_speech_pipeline.py` (`-s` prints them). They depend on the
hardware and are not guarantees.

| Metric | Measured |
|---|---|
| Silero VAD inference | mean 0.12 ms / 32 ms frame (p95 0.15 ms), 1 CPU thread |
| Windows TTS synthesis | 9–95 ms for a 42–46 character sentence (4.3–4.6 s of audio) |
| Barge-in detection, headset profile | 96 ms after VAD onset (81 ms of audio after the true onset) |
| Barge-in detection, default speaker profile | 288 ms after VAD onset (401 ms after the true onset) |
| `Player.interrupt()` | 0.1 ms call; silence reaches the device in ~24 ms (including 22 ms of reported WASAPI output latency) |
| Mic stream | opens directly at 16 kHz through WASAPI auto-convert, with no dropped frames |
| faster-whisper `small`, CUDA float16 | load 0.8–2.3 s; 145 ms median for 4.3 s of speech (RTF 0.034); 164–289 ms per segment in the pipeline test |
| faster-whisper `base`, CUDA float16 | load 1.5 s; 63 ms median (RTF 0.015), but it misrecognised "olá mundo" |
| faster-whisper `small`, CPU int8 (6 threads) | load 2.5 s; 1.52 s median (RTF 0.35) |
| faster-whisper `base`, CPU int8 | load 3.2–4.8 s; 0.51 s median (RTF 0.12) |

The ≤ 150 ms barge-in target is met only with the headset profile. With open speakers, the
default profile trades latency for fewer false interruptions until we have echo cancellation.

## CUDA notes

CTranslate2 reports a CUDA device even when `cublas64_12.dll` is missing; the failure only shows up on
the first decode. Worse, a second CUDA attempt in the same process can hang or abort. So
`local_stt.cuda_usable()` first checks that cuBLAS can be loaded, and a CUDA failure is remembered for
the whole process, so later loads go straight to CPU. NVIDIA runtime DLLs installed through pip
(`nvidia-*` wheels) are added to the DLL search path for this process only.

## Echo and the AEC path

Without acoustic echo cancellation, the microphone hears the assistant's own voice:

1. **Today:** a stricter barge-in profile while `Speaker.is_speaking` (higher threshold, longer
   minimum speech), plus a half-duplex option (`AudioSettings.barge_in = False`) that ignores the mic
   while the assistant talks. Headphones avoid the problem entirely.
2. **Next:** use the far-end reference we already have (the `Player` queue) with WebRTC
   AudioProcessing (AEC3 + noise suppression) through a maintained Python binding, applied between
   `MicStream` and `VoiceFrontend`.
3. **Alternative:** open the capture endpoint in Windows *communications* mode, where the driver or
   OS applies the communications AEC. Quality varies between drivers, so it will stay optional.

## Privacy

Microphone audio is held in memory only for the current segment and is never written to disk. Tests
synthesise speech with Windows TTS instead of recording a person. The OpenAI audio providers send
audio only when the user selects them and an API key is configured.
