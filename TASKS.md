# Tasks

## Next (v0.2–v0.3)
- [ ] Read taskbar icons (Shell_TrayWnd) so "the green icon with a phone" can be answered as WhatsApp.
- [ ] Better intent prompt for the local model: infer apps from casual descriptions; never claim admin rights it
      does not need.
- [ ] End-to-end latency measurement with a real microphone (end of speech → window on screen), logged per command.
- [ ] Fast file open by name ("abre o teste um" → recent/Downloads/Documents search, ask when ambiguous).
- [ ] Live test of cloud providers with the maintainer's own keys (OpenAI, Anthropic, Gemini, OpenRouter) and realtime voice.
- [ ] Real Notepad scenario (04) and a browser navigation scenario (05) in a clean test user session.
- [ ] Live barge-in session with a person on speakers; add echo cancellation (WebRTC APM with player reference).
- [ ] Headset / speakers barge-in presets in Settings.
- [ ] Tune the merge window (5 s) and VAD end-of-speech (550 ms) from real conversations; expose them in Settings.
- [ ] Live screen: show a discreet "watching" indicator in the overlay and a toggle in Settings.
- [ ] Low-memory profile: CPU Whisper `base`/`small`, or STT in a separate process that can be unloaded.
- [ ] Frame-time measurement for the overlay (60 FPS target).
- [ ] MCP client tools (optional extra).
- [ ] Settings dialog themed like the overlay; full pt-BR labels; keyboard navigation and accessible names.
- [ ] Installer (MSIX/MSI), code signing, update channel.
