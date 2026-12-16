# ADR-0005: Provider-neutral roles and three operating modes

Status: accepted (2026-12-16)

## Decision
`providers/base.py` defines ChatProvider, SpeechToText, TextToSpeech and RealtimeSession. Each role (conversation,
reasoning, vision, tools, realtime, transcription, tts) points to any profile (OpenAI, Anthropic, Gemini via its
OpenAI-compatible endpoint, OpenRouter, Ollama, LM Studio, llama.cpp, any OpenAI-compatible server).
Modes: **cloud** (speech-to-speech realtime), **hybrid** (default: local VAD/STT/TTS + cloud text/vision model),
**local** (everything on device, e.g. llama.cpp + Qwen3-VL). Keys come only from environment variables or Windows
Credential Manager. Consumer-subscription sign-in is not used unless officially supported for third-party apps;
cookies and session tokens are never used.
