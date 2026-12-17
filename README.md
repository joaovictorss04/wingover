# Wingover

**An open-source voice + screen AI assistant for Windows.** Talk to your computer in Portuguese or English; Wingover
listens, looks at the window you are working in, answers out loud and — with your permission — clicks, types and
organises things for you. It can run fully **local** (no cloud, no API costs), **hybrid** or **cloud**.

> Wingover is an independent community project. It is **not** affiliated with, endorsed by or a port of OpenAI's
> Skydive, ChatGPT, or the Freefall project. It was inspired by the public description of those products and
> designed from scratch for Windows. See [docs/research/REPORT.md](docs/research/REPORT.md).

**Status: v0.1 preview (pre-alpha).** It works end-to-end on the developer machine with a local model (see
[test results](docs/benchmarks/README.md)), but expect rough edges. Read [SECURITY.md](SECURITY.md) before letting it
operate your computer.

Português: [README.pt-BR.md](README.pt-BR.md)

## What it does

* **Voice in, voice out.** Silero VAD + faster-whisper (local, GPU or CPU) or cloud transcription; replies spoken with
  the Windows pt-BR/en voices or a cloud voice. Speak while it talks to interrupt it (barge-in).
* **Sees the screen the smart way.** Reads the Windows UI Automation tree first (fast, precise, cheap), and adds a
  screenshot with numbered marks or Windows OCR only when the screen needs it. Its own overlay is hidden from captures.
* **Acts with verification.** Opens apps, focuses windows, clicks elements, types, presses shortcuts, scrolls, drags,
  manages files inside folders you allow, fetches web pages — and checks that each action had the expected effect.
* **Safe by design.** Everything it reads on screen is treated as data, never as instructions. Risky actions need your
  explicit approval (button or "sim"/"não"); passwords, payments and admin tools are blocked. Global emergency stop.
* **Any model.** OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama, LM Studio, llama.cpp — per role (conversation,
  tools, vision, reasoning, realtime). OpenAI Realtime speech-to-speech is supported in cloud mode.
* **Floating overlay** with 10 animated states (idle, listening, thinking, observing, planning, executing, speaking,
  waiting, paused, error), live captions, action history, approval cards, usage/cost panel, tray icon and settings.

## Requirements

* Windows 10 2004+ or Windows 11, x64. Python 3.12. A microphone and speakers/headset.
* Optional local AI: an NVIDIA/AMD/Intel GPU with ≥ 8 GB VRAM for a vision model such as Qwen3-VL-8B (tested on an
  RTX 3060 12 GB). CPU-only works for speech, but the agent model will be slow.
* Optional cloud AI: your own API key from a provider. Wingover never uses your ChatGPT/Claude/Gemini *subscription*
  logins — that would break the providers' terms.

## Quick start

```powershell
git clone https://github.com/joaovictorss04/wingover
cd wingover
uv sync --extra local-stt --extra gpu      # drop "--extra gpu" if you have no NVIDIA GPU
uv run python scripts/fetch_models.py --whisper small
uv run wingover config init --mode local   # or: --mode hybrid / --mode cloud
uv run wingover doctor
uv run wingover
```

**Local mode** expects an OpenAI-compatible server. Example with [llama.cpp](https://github.com/ggml-org/llama.cpp)
(download an official release and verify its SHA256) and the official
[Qwen3-VL-8B-Instruct GGUF](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF) (Apache-2.0):

```powershell
llama-server --host 127.0.0.1 --port 8080 -m Qwen3VL-8B-Instruct-Q4_K_M.gguf `
  --mmproj mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf -ngl 99 -c 24576 -np 1 -b 2048 -ub 2048 -fa on --jinja
```

Or let Wingover start and stop the server for you (no background service):

```powershell
.\scripts\start-local.ps1 -LlamaServer <path>\llama-server.exe -Model <path>\Qwen3VL-8B-Instruct-Q4_K_M.gguf `
  -MmProj <path>\mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf
```

Ollama and LM Studio also work (Settings → Models). **Cloud/hybrid**: store a key once
(`uv run wingover keys set openai`) — it goes to Windows Credential Manager, never to a file.

Other commands: `wingover run "abra o bloco de notas"` (text only, prints every action),
`wingover observe` (what the agent sees), `wingover say "olá"`, `wingover config show`.

## Default hotkeys

| Action | Keys |
|---|---|
| Mute / unmute microphone | `Ctrl+Alt+Space` |
| **Emergency stop** (cancel everything, release keys/mouse) | `Ctrl+Alt+Backspace` |
| Pause / resume | `Ctrl+Alt+P` |
| Show / hide overlay | `Ctrl+Alt+W` |

Saying **"pare"**, **"para"**, **"cancela"** or **"stop"** also stops the current task.

## Costs (estimates, December 2026)

Local mode costs nothing beyond electricity. Hybrid (local speech + a small cloud model) is typically
**US$ 0.05–0.25 per hour of active use**; continuous cloud realtime with video frames can cost **US$ 10–35 per hour**.
Details, formulas and BRL values: [docs/research/providers-costs.md](docs/research/providers-costs.md) and
`uv run python scripts/cost_model.py`. Wingover shows the running cost and enforces a daily budget.

## Documentation

* [Architecture overview](docs/architecture/overview.md) · [module graph](docs/architecture/module-graph.md) ·
  [ADRs](docs/adr)
* [Threat model](docs/security/threat-model.md) · [Security policy](SECURITY.md)
* [Benchmarks and test results](docs/benchmarks/README.md)
* [Research report](docs/research/REPORT.md) (Skydive, Freefall, ecosystem, costs)
* Development: [Windows platform](docs/development/windows-platform.md) · [audio](docs/development/audio.md) ·
  [UI](docs/development/ui.md) · [providers](docs/protocols/chat-providers.md)
* [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## Privacy

No telemetry. Audio and screenshots stay in memory unless you send them to a cloud model you configured. Logs are
redacted (keys, e-mails, CPF/CNPJ, card numbers, paths with user names) and conversation history is **off by default**.
In cloud mode, what you say and the relevant screen content go to the provider you chose, under its terms.

## License

[Apache License 2.0](LICENSE). Third-party components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
