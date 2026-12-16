# Ecosystem research: computer-use agents and Windows platform APIs

Role: Windows Engineer / Automation Engineer
Project context: open-source Windows alternative to OpenAI Skydive (voice + screen computer-control agent). Target core language: Python 3.12, with optional native helpers (Rust/C#).
Research date: 2026-12-16. All GitHub numbers come from read-only `gh api repos/OWNER/REPO` and `gh release list` calls made that day. PyPI numbers come from the PyPI JSON API the same day.

## Evidence labels

| Label | Meaning |
|---|---|
| **[C] CONFIRMED** | Stated in primary documentation (Microsoft Learn, official README, API metadata) or by several independent reputable sources |
| **[O] OBSERVED** | Seen directly in repository metadata, code, release lists or PyPI data, but not independently verified by running it |
| **[I] INFERRED** | Reasoned from documented facts or common practice; likely but not verified |
| **[H] HYPOTHESIS** | Plausible; must be tested in a spike before relying on it |
| **[U] UNKNOWN** | Could not determine |

Star counts are rounded (order of magnitude in brackets). "Pushed" = last `pushed_at`.

---

## 0. Context: what Skydive is, and what exists on Windows today

- **OpenAI Skydive** launched 2026-12-14 as a feature of the ChatGPT desktop app: voice-driven, real-time computer use. [C: TechCrunch, Al Jazeera, Decrypt, Quartz]
  - **macOS only at launch.** OpenAI says a Windows version is in development, with no date. [C: Al Jazeera, ContextBolt]
  - It streams the screen as continuous video to the model while it listens to the microphone. [O: news summaries; TechCrunch does not describe the perception method]
  - Its fastest mode is reported at about 300 clicks per minute. [O: TechCrunch]
  - OpenAI reports about 2 minutes per task on OSWorld 2.1, against 11 minutes for its earlier computer use, with similar accuracy. [O: secondary reports]
  - Safety has two stages. An activation probe flags possible misbehavior, then a reasoning reviewer checks the flagged cases. [O: TechCrunch]
  - Availability: Pro and Business Premium. It is compute-heavy, with roughly 5 h/week on the $100 plan. [O: TechCrunch]
- **ChatGPT for Windows already has "Computer Use"** (not Skydive). It is screenshot-based, asks for approval per app, and runs in the foreground, so it takes over your pointer and keyboard. [O: ContextBolt guide, less authoritative]
- **ChatGPT Voice on desktop** (2026-07-23, macOS and Windows) runs on GPT-Live, a full-duplex voice model. Codex can see, click and type in Windows apps. [O: AlphaSignal]
- **Claude computer use** is available in Claude Desktop for Windows, inside Cowork and Claude Code. It is screenshot-based and asks before opening apps. [O: ContextBolt]
- **Windows platform direction:**
  - "MCP on Windows" gives agents an On-device Agent Registry (ODR) with the `odr.exe` CLI, plus agent connectors (MCP servers packaged as MSIX or MCPB). [C: Microsoft Learn MCP overview]
  - "Agent workspace" runs each agent in a separate Windows session under its own agent account, with per-agent folder permissions. It is a private preview for Insiders, off by default, and enabling it needs an admin. [C: Microsoft Support]
  - Whether third-party agents can use the agent workspace in Dec 2026 is [U].
- **Dec 14–16 2026 wave of "open Skydive" clones.** Many repos appeared within 48 h; see table A7. All are days old. Only a few target Windows seriously.

---

## TASK A: Computer-use / agent projects

### A1. Full-stack desktop agents: facts

| Project | Official repo | License | Primary lang | Windows | Last release | Pushed | Archived | Stars |
|---|---|---|---|---|---|---|---|---|
| Open Interpreter | github.com/openinterpreter/openinterpreter (renamed from open-interpreter) | Apache-2.0 [O] | Rust (now) [O] | PowerShell installer [O] | rust-v0.0.71, 2026-12-07 [O]; legacy PyPI `open-interpreter` 0.4.3, 2024-10-26 [O] | 2026-12-14 | No | ~69k (10^4) |
| Interpreter Workstation (OI's desktop agent shell) | github.com/openinterpreter/interpreter-workstation | Apache-2.0 [O] | TypeScript | Desktop app [O] | none listed | 2026-12-16 | No | ~60 (10^1) |
| Microsoft UFO (UFO² / UFO³ Galaxy) | github.com/microsoft/UFO | MIT [O] | Python 3.10/3.11 [O badge] | Native, Windows-first [C] | v3.0.10, 2026-09-22 [O] | 2026-10-30 | No | ~10k (10^4) |
| Magentic-One (in AutoGen) | github.com/microsoft/autogen | Code MIT (PyPI) / repo license field CC-BY-4.0 (docs) [O] | Python | Cross-platform; browser-centric [I] | python-v0.7.5, 2025-09-30; `magentic-one-cli` 0.2.4, 2025-04-03 [O] | 2026-11-12 | **Yes**; README points to Microsoft Agent Framework [C] | ~62k (10^4) |
| Magentic-UI, now "MagenticLite" | github.com/microsoft/magentic-ui | MIT | Python | Browser + filesystem [O] | v0.2.1, 2026-05-21 | 2026-12-09 | No | ~10k (10^4) |
| OpenHands | github.com/OpenHands/OpenHands (moved from All-Hands-AI) | MIT [O] | TypeScript/Python | PowerShell quickstart, optional Docker [O] | v1.54.0, 2026-12-12 | 2026-12-16 | No | ~96k (10^4) |
| Agent S (Simular) incl. Agent S3/S4 | github.com/simular-ai/Agent-S | Apache-2.0 | Swift (app) + Python (`gui-agents`) [O] | Windows x64 installer and portable zip in v0.3.20 [O]; lib supports Windows [C] | v0.3.20, 2026-12-13 (app); PyPI `gui-agents` 0.3.2, 2025-12-16, Python <3.13 [O] | 2026-12-14 | No | ~13k (10^4) |
| UI-TARS-desktop / Agent TARS | github.com/bytedance/UI-TARS-desktop | Apache-2.0 | TypeScript (Electron) | Windows/macOS app [I] | v0.3.1, 2026-10-08 | 2026-10-09 | **Yes** (reason [U]) | ~40k (10^4) |
| Bytebot | github.com/bytebot-ai/bytebot | Apache-2.0 | TypeScript | No; drives a Linux container desktop [C] | none listed | 2025-09-12 | **Yes** | ~11k (10^4) |
| Windows-Use | github.com/Jeomon/Windows-Use (moved from CursorTouch) | MIT | Python ≥3.10 | Native (Win 7–11 claimed) [O] | v0.8.1, 2026-04-30 | 2026-11-24 | No | ~750 (10^2) |
| Self-Operating Computer | github.com/OthersideAI/self-operating-computer | MIT | Python | Cross-platform, pixel-based [I] | v1.5.8, 2025-02-28 | 2026-10-19 | No | ~10k (10^4) |
| computer_use_ootb (showlab) | github.com/showlab/computer_use_ootb | Apache-2.0 | Python | Windows/macOS [O] | none | 2025-05-21 | No (stale) | ~2k (10^3) |
| Open-Interface | github.com/AmberSahdev/Open-Interface | GPL-3.0 | Python | Cross-platform [I] | [U] | 2026-11-18 | No | ~2.8k (10^3) |
| OpenAdapt | github.com/OpenAdaptAI/OpenAdapt | MIT | Python | Desktop app [O] | openadapt-desktop-v0.35.6, 2026-12-12 | 2026-12-15 | No | ~1.9k (10^3) |

### A1. Full-stack desktop agents: assessment

| Project | Maturity / docs | Key deps | Pros | Cons | Security risks | Reuse potential → our component | Recommendation |
|---|---|---|---|---|---|---|---|
| Open Interpreter | Now a Codex-fork **coding agent** in Rust [O]. The classic Python "OS mode" is stale (PyPI 0.4.3, 2024) [O]. Docs: good (site). | Rust runtime; computer use goes through `interpreter-cua`, a fork of cua-driver [O] | Big brand; ACP/Codex-protocol compatible | No longer a Python computer-control library; computer use moved into separate young repos | Runs shell/code; installed via `irm … \| iex` | Low. Informs the harness/ACP integration idea | **Reference only** (avoid the legacy Python OS mode) |
| Microsoft UFO² / UFO³ | Research-grade but long-lived since 2024. UFO² marked LTS; UFO³ adds multi-device DAG orchestration [C]. Docs: very good (microsoft.github.io/UFO). | pywinauto 0.6.8, uiautomation 2.0.18, pyautogui, pywin32, comtypes 1.2.0, langchain, faiss, sentence-transformers, pandas 1.4.3, numpy 1.26.4 [O requirements.txt] | Deepest Windows design: UIA + Win32 + COM (Office) actions; hybrid visual + UIA control detection; speculative multi-action that it says cuts LLM calls by ~51% [C README]; MCP tooling | Heavy, old pins; Python 3.10/3.11 only per badge (pandas 1.4.3 has no 3.12 wheels [I]); slow ReAct loops; release cadence slowing | Acts on the real desktop and can edit Office docs through COM; large dependency surface; a "Fixed security issues" release (v3.0.9) [O] | **High as a design reference**: control filtering, app-specific "API agents", hybrid detection, multi-action batching → informs Perception, Planner, Action executor | **Reference only.** Port selected ideas or modules (MIT) |
| Magentic-One (AutoGen) | AutoGen is **archived**; Microsoft asks new users to start with Microsoft Agent Framework [C] | autogen-agentchat/ext, Playwright, Docker | Proven orchestrator/ledger pattern | Archived, no security fixes [C] | Unmaintained dependencies | Low. Orchestrator "task/progress ledger" idea → Planner | **Avoid** (reference the pattern only) |
| Magentic-UI / MagenticLite | Experimental [C]; docs moderate | Playwright, Python | Human-in-the-loop co-planning UX | Browser + filesystem only; not desktop GUI | Browser automation on a real profile | Low–medium. Informs the approval/co-planning UX | **Reference only** |
| OpenHands | Mature coding-agent platform; good docs | Docker optional, agent server, ACP | Sandboxing and backend abstraction; ACP | Not a desktop GUI agent | Code execution, especially without a sandbox | Low. Informs sandboxed tool execution and ACP integration | **Reference only** |
| Agent S (S3/S4) | Research SOTA claims: S3 72.6% on OSWorld [C README]. Fast-moving desktop app (daily releases). Docs: good. | pyautogui, pywinauto, pywin32, paddleocr + paddlepaddle, pytesseract, selenium, openai/anthropic/together/google-genai [O setup.py]; needs a separate **grounding model** (UI-TARS-1.5-7B recommended) [C] | Planner/grounder split; best-of-N rollouts with a judge; Windows supported | Pixel grounding needs an extra GPU-hosted model; heavy deps; Python <3.13 pin | README warns the local coding env runs arbitrary Python/Bash [C] | Medium. Informs the Planner–Grounder split and verification/judge → Planner, Grounding | **Reference only.** Use as a benchmark baseline |
| UI-TARS-desktop | Archived (Oct 2026) [O] | Electron, nut-js-style operators [I] | Polished Electron UX; local VLM operator | Archived; future unknown | Unmaintained Electron app | Low–medium. Informs overlay/UX ideas | **Avoid as a dependency.** Reference the UX |
| Bytebot | Archived [O] | Docker, Linux desktop | Clean "agent has its own computer" design | Linux-only target; archived | n/a | Low | **Avoid** |
| Windows-Use | Small but active (MIT). Readable codebase built on Windows-MCP concepts [O] | UIA via comtypes, LLM providers, STT/TTS [O] | Closest small Python analog to our product: UIA-first, no vision model needed, **voice in/out**, virtual desktops [O README] | Small community; PowerShell tool exposes broad power | PowerShell/file tools; prompt injection from screen content | **High as a reference** for the agent loop over UIA plus voice | **Reference only.** Borrow ideas or code with attribution |
| Self-Operating Computer | Stale releases (2025-02) | pyautogui, VLM APIs | Simple pixel loop | Pixel-only, stale | Full desktop control | Low | **Avoid** |
| computer_use_ootb | Stale since 2025-05 | Claude computer use, local models | Early Windows-native demo | Stale | Full desktop control | Low | **Avoid** |
| Open-Interface | Active | pyautogui-like, LLM | Simple | **GPL-3.0** (copyleft would contaminate our codebase) | Full desktop control | Low | **Avoid** (license) |
| OpenAdapt | Active; pivoted to "compile and self-heal GUI workflows" [O] | Python desktop app | Record → replay, deterministic workflows | Different product focus | Records the screen and input (privacy) | Medium. Informs "learned macros" and replay of successful runs | **Reference only** |

### A2. Drivers, MCP servers and automation runtimes (Windows-relevant): facts and assessment

| Project | Repo / license / lang | Release / pushed / archived / stars | Windows approach | Pros | Cons / risks | Reuse → our component | Recommendation |
|---|---|---|---|---|---|---|---|
| **Windows-MCP** (CursorTouch) | github.com/CursorTouch/Windows-MCP, MIT, Python **≥3.14** [O pyproject] | v0.9.1, 2026-12-02; pushed 2026-12-14; not archived; ~13k (10^4) | UIA through its own comtypes layer. It vendors yinkaisheng `uiautomation` (Apache-2.0) and adds CacheRequest (Element+Children scope) [O source]. Screenshots go through dxcam → mss → Pillow [O]. Has an IAccessible2 fallback for Firefox, virtual-desktop manager, control gate (relaxed / balanced / strict) and UIA connection/transaction timeouts (2 s / 5 s) [O README] | Most-used Windows computer-use MCP server: 2M+ users via Claude Desktop extensions, per its README [O]. Claims 0.2–0.5 s between actions [O]. Localized Start Menu app resolution; DOM mode for browsers; HTTP auth key and IP allowlist | Python 3.14 requirement clashes with our 3.12 target [O]. **PostHog telemetry on by default** (turn off with `ANONYMIZED_TELEMETRY=false`) [O]. Exposes PowerShell, Registry and FileSystem tools (high blast radius). Draws a screenshot flash overlay | **Very high.** Best reference for the UIA snapshot/tree builder, element labeling, app launch resolution, timeouts, control-gate UX → Perception (a11y), Action, App launcher | **Reference + selective code reuse** (MIT/Apache, keep attribution). Optionally run it out-of-process as an MCP tool provider in its own uv runtime |
| **cua / Cua Driver** (trycua) | github.com/trycua/cua. MIT for the SDK and Driver; **FSL-1.1-MIT** for Spaces and Driver Bench; `cua-som` is AGPL [C README]. Rust + Python/TS SDKs | cua-driver-rs pre-releases daily (v0.76.3, 2026-12-15); PyPI `cua-driver` 0.73.7, 2026-12-14, py≥3.10, **win_amd64 + win_arm64 wheels** [O]; ~36k (10^4) | Windows: UIA tree with element tokens plus a screenshot. Element actions use UIA Invoke. **Background pixel actions use window messages to the HWND**, with a separate agent cursor overlay, so the real pointer and focus are left alone. Must run in the interactive session, not Session 0. Games need the foreground path [O docs] | In-process Python SDK through UniFFI (no daemon) [C README]; background delivery; forked by QwenLM and Open Interpreter (emerging de facto driver) [O] | Very fast churn, pre-release tags; optional perception extension has an **AGPL** OmniParser detector [C]; window-message input does not work in every app [I]; elevated-window behavior undocumented [U] | High. Candidate **Action/Perception driver backend** behind our own interface | **Spike / evaluate** as an optional backend. Do not hard-depend on it yet |
| Terminator (mediar-ai) | github.com/mediar-ai/terminator, MIT, Rust | v0.24.32, 2026-04-05; pushed 2026-06-02; ~1.7k (10^3) | "Playwright for Windows": UIA + DOM + pixels; MCP agent via `npx`; background operation [O] | Deterministic workflows with AI only for recovery | Activity slowed since mid-2026 as the company pivoted to Mediar IDE [O]; Node/npx distribution | Medium. Informs the selector and workflow-recording design | **Reference only** |
| Open Computer Use (QwenLM) | github.com/QwenLM/open-computer-use, Apache-2.0, Rust | cua-driver-rs v0.33.0 pre-release, 2026-12-14; ~380 (10^2) | Dev snapshot of Qwen Code's computer/browser-use runtime "including the Windows fixes" [O]. Desktop on macOS/Windows/X11; Windows Browser Use registration not implemented [O] | Python SDK and MCP; Windows fixes | Self-declared snapshot, not a stable release [O] | Medium (cross-check of cua-driver Windows fixes) | **Reference only** |
| Open Computer Use (iFurySt) | github.com/iFurySt/open-computer-use, MIT, Swift | v1.1.7, 2026-12-10; ~3.3k (10^3) | MCP service; accessibility-based, "non-intrusive" CUA inspired by Codex Computer Use; claims macOS/Linux/Windows [O] | Popular; MCP-native | Swift-first; Windows depth [U] | Low–medium | **Reference only** |
| Open Computer Use (e2b-dev) | github.com/e2b-dev/open-computer-use, Apache-2.0, Python | no releases; pushed 2026-10-23; ~2.4k (10^3) | Linux cloud sandbox (E2B) driven by open LLMs plus OS-Atlas/ShowUI grounding [C] | Clear architecture write-up | Not Windows; cloud dependency | Low | **Reference only** |
| WindowsAgentArena (Microsoft) | github.com/microsoft/WindowsAgentArena, MIT, Python | pushed 2026-10-26; ~930 (10^2) | Windows VM benchmark for multimodal agents [C] | Only serious Windows benchmark | VM/Docker heavy | **High for evaluation**: regression harness | **Adopt for evaluation** (not runtime) |
| Microsoft Agent Framework | github.com/microsoft/agent-framework, MIT, Python/.NET | pushed 2026-12-16; ~363 stars (oddly low; verify) [O] | General agent orchestration; AutoGen successor [C] | LTS commitment [C] | Not computer-use specific | Low–medium (orchestration) | **Reference only** |

"Open Computer Use" is ambiguous, and at least four projects use the name [O]:
1. e2b-dev/open-computer-use: the original 2024–2025 project.
2. iFurySt/open-computer-use: the most-starred of the four.
3. QwenLM/open-computer-use.
4. Simular's Agent S, whose README is now titled "Open Computer Use".

If the brief meant the 2024–2025 E2B project, it is Linux-cloud only.

### A3. Perception / grounding models

| Project | Repo / license | Release / pushed / archived / stars | What it gives | Pros | Cons / risks | Reuse | Recommendation |
|---|---|---|---|---|---|---|---|
| OmniParser v2 (Microsoft) | github.com/microsoft/OmniParser. GitHub license field: **CC-BY-4.0**. README badge says MIT. The README says the retrained YOLOv9-E detector and the caption model are MIT as of 2026-07 [O]. Cua's docs still call the OmniParser icon detector **AGPL-3.0-only** [C cua README] → **license must be verified per weight file** | v.2.0.1, 2025-09-12; pushed 2026-11-25; not archived; ~26k (10^4) | Screenshot → interactable regions + icon captions; OmniTool drives a Windows 11 VM [C] | Works on any pixels (canvas, games, Electron with poor UIA) | GPU-heavy, adds latency (hundreds of ms or more [I]); `.pt` weights are loaded with pickle (**supply-chain risk** [I]); weights pulled from an HF PR ref [O] | Medium. Fallback perception when UIA is empty | **Reference only / optional plugin.** Not in the default install |
| UI-TARS (ByteDance) models | github.com/bytedance/UI-TARS, Apache-2.0 | **Archived**; pushed 2026-01-27; ~12k (10^4). Weights UI-TARS-1.5-7B on HF [C] | Native GUI agent / grounding VLM | Used as a grounder by Agent S3 [C] | Repo archived; 7B GPU inference | Low–medium (optional local grounder) | **Reference only** |
| OpenCUA (XLANG) | github.com/xlang-ai/OpenCUA, MIT (code; model license [U]) | AgentNet-Tool v1.0.0, 2025-08-11; pushed 2026-05-25; ~880 (10^2) | Open CUA models, dataset and an annotation tool [C] | Open data and training recipe | Research artifact | Low | **Reference only** |
| Fara1.5 (Microsoft) | github.com/microsoft/fara, MIT | no releases; pushed 2026-09-22; ~6.3k (10^3) | 4B/9B/27B computer-use models (Qwen3.5-based), web-focused; reports SOTA for its size on Online-Mind2Web [C README] | Small local CUA models; Foundry hosting | Web/browser focus | Medium (local model option for browser sub-tasks) | **Reference only** |

### A4. Vendor reference implementations

| Project | Repo / license | Pushed / stars | Windows | Notes | Reuse | Recommendation |
|---|---|---|---|---|---|---|
| Anthropic computer-use demo + computer toolset quickstart + best-practices | github.com/anthropics/claude-quickstarts (renamed from anthropic-quickstarts), MIT. Directories: `computer-use-demo`, `computer-toolset`, `computer-use-best-practices` [O] | pushed 2026-12-14; computer-use-demo last commit 2026-10-29 [O]; ~23k (10^4) | **No native Windows.** The demo is a Linux Docker X11/VNC desktop; best-practices targets a macOS VM [C] | Python SDK ≥2.0 ships an abstract driver class, `BetaAbstractComputerToolset20260801`. You subclass it per platform, with one tool per action and a confirm hook [C SDK doc]. Strong security guidance: VM, allowlists, human confirmation, prompt-injection warning [C] | **High** if Claude is a supported model: write a **Windows driver subclass** on top of our own capture/input layer | **Reference.** Adopt the SDK interface as one model adapter |
| OpenAI CUA sample app | github.com/openai/openai-cua-sample-app, MIT | pushed 2026-10-19; no releases; ~2k (10^3) | Python/PyAutoGUI desktop agent (repo pins Python 3.12) plus a JS Playwright browser agent through the Responses API `ComputerToolset` [O] | The model writes code against a persistent runtime to batch actions. It warns there is no OS sandbox, that it moves the real mouse and keyboard, and that a crash can leave keys held down [O] | Medium. Informs the "code-as-action" batching pattern and recovery (release stuck keys) → Action executor | **Reference only** |

### A5. Automation libraries (building blocks)

| Library | Repo / license / lang | Latest release / pushed / stars | Windows notes | Pros | Cons | Recommendation |
|---|---|---|---|---|---|---|
| Playwright (Python) | github.com/microsoft/playwright-python, Apache-2.0 | v1.66.0, 2026-12-10; ~15k (10^4) | Full Windows support. Note: since **Chrome 136**, `--remote-debugging-port` is ignored for the default user profile, so attaching to the user's real Chrome requires a separate `--user-data-dir` [C Chrome blog] | Robust DOM-level control; auto-waits | Real-profile attach is restricted (by design) | **Adopt** for an optional "browser skill" using a dedicated profile |
| Browser Use | github.com/browser-use/browser-use, MIT, Python | 1.0.12, 2026-12-08; ~124k (10^5) | Cross-platform; CDP + model-written Python REPL [O] | Strong browser agent; huge community | Pivoted to "stealth browser infrastructure"; advertises bot-wall and CAPTCHA passing [O], which is a policy/ethics risk; executes model-written code | **Reference only** (do not ship stealth/CAPTCHA features) |
| PyAutoGUI | github.com/asweigart/pyautogui, BSD-3 | PyPI 0.9.54, **2023-05-24**; pushed 2024-08-20; ~13k (10^4) | Uses legacy APIs. The mss README warns that pyautogui-family modules call `SetProcessDpiAware()` at import, which breaks per-monitor DPI [O] | Simple | Stale; DPI side effects; no UIA | **Avoid** in core (reference only) |
| pywinauto | github.com/pywinauto/pywinauto, BSD-3 | stable 0.6.9, 2025-01-06; **1.0.0b1 pre-release 2026-10-15** (default backend now "uia", Python 2.7 dropped, new WPF/Qt backends) [O]; pushed 2026-11-08; ~6.5k (10^3) | Mature win32 + UIA backends | Rich high-level API; good for tests | Slower than raw comtypes with caching [I]; 1.0 still beta | **Adopt for test harness / dev tooling.** Core uses direct comtypes UIA |
| FlaUI (.NET) | github.com/FlaUI/FlaUI, MIT, C# | v5.0.0, 2025-02-25; pushed 2026-08-13; ~3.2k (10^3) | UIA2/UIA3 wrappers | Best .NET UIA library | .NET helper process needed from Python | **Adopt only if** we build a C# helper; otherwise reference |
| uiautomation (yinkaisheng) | github.com/yinkaisheng/Python-UIAutomation-for-Windows, Apache-2.0 | PyPI 2.0.29, 2025-08-05; pushed 2026-06-02; ~3.6k (10^3) | Pure Python over comtypes; used by UFO and vendored by Windows-MCP [O] | Complete UIA surface, patterns, ToBitmap | Single maintainer; slow releases | **Adopt (vendored or wrapped)** with our own CacheRequest layer |
| WinAppDriver | github.com/microsoft/WinAppDriver, MIT | pushed 2025-04-14 | Selenium-style UIA server | — | Effectively dormant [I] | **Avoid** |
| Rust: windows-rs / uiautomation-rs / enigo / xcap / windows-capture | microsoft/windows-rs (Apache-2.0, ~13k); leexgone/uiautomation-rs (Apache-2.0, v0.26.0, 2026-12-12); enigo-rs/enigo (MIT, ~1.8k); nashaofu/xcap (Apache-2.0, v0.10.11, 2026-12-12); NiiightmareXD/windows-capture (MIT) | all pushed Dec 2026 [O] | Full Win32/WinRT coverage | Native speed; PyO3 helper possible | More build complexity | **Option** for a native helper (capture + input + UIA) if Python is too slow |

### A6. Dec 2026 "Skydive alternative" wave (all created 2026-12-14/15)

| Repo | License / lang | Stars (2026-12-16) | Windows | Approach (as described) | Assessment |
|---|---|---|---|---|---|
| saadkamal/opensky | MIT / JavaScript (Electron) | ~1.0k (10^3) | Signed Windows installer v0.7.0 [O] | Codex (ChatGPT sign-in), Gemini Live (live mic + screen), OpenAI Realtime, OpenRouter, Ollama + Whisper. States it cannot control elevated windows on Windows [O]. A third-party comparison recommends it for Windows and Linux [O Tokenstrom] | Fast-moving, 2 days old. **Reference** for UX and provider matrix |
| EschatiaLabs/localdive | Apache-2.0 / Python | ~210 (10^2) | Yes. Elevated apps require localdive itself to run elevated [O] | Fully local. Per action it captures the screen **and reads the OS accessibility tree**. A decision model scores labeled actions; local ASR/TTS. Uses mss, pynput, Pillow [O] | Closest architecture to ours. **Reference** (watch pynput LGPL) |
| Abhishek764/opensky | MIT / Python + Electron shell | ~20 (10^1) | Windows installer, unsigned [O] | pyautogui + mss; hides its own windows from screenshots on Windows [O]; UIA grounding on the roadmap [O] | **Reference** for the exclude-own-windows pattern |
| BOT-HARI-01/opendive | MIT / TypeScript (Electron) | ~10 | Claimed | Gemini Live, OpenAI Realtime, local Whisper [O] | Too new |
| Valen-Team/open-skydive | Apache-2.0 / JavaScript | ~70 | Claimed; README reportedly says untested on Windows [I via search summary] | Local ASR/OCR, click approval, MCP [O] | Too new |
| wr-web/openskydive | Apache-2.0 / Python | ~7 | Windows-first claim [O] | Live screen + voice, two-tier safety [O] | Too new |
| Rikinshah787/open-skydive | Apache-2.0 / Rust | ~14 | **No** (macOS only) [O] | Gemini Live / local models | n/a for Windows |
| MT25MB/MurmurAI | MIT / Python (Tauri + Python) | ~1 | Yes [O Tokenstrom] | Fully local: qwen2.5vl:7b, faster-whisper, Kokoro TTS; aimed at blind users [O] | Interesting accessibility angle; tiny |

**Takeaways for A:**
1. No mature, Windows-native, Python 3.12, voice-plus-screen agent exists. The niche is open. [I]
2. The best Windows building blocks are UIA-first: Windows-MCP, Windows-Use, UFO, and Cua Driver's Windows backend. Pixel models (OmniParser, UI-TARS) are optional fallbacks. [I]
3. Several flagship projects are archived or have pivoted: AutoGen, UI-TARS, UI-TARS-desktop, Bytebot, Open Interpreter's Python OS mode. Avoid hard dependencies on them. [O]

---

## TASK B: Windows platform APIs per subsystem

### B1. Screen capture

| Option | Windows API | Best Python binding (license, status, last release) | Capabilities | Caveats | Evidence |
|---|---|---|---|---|---|
| **Windows Graphics Capture (WGC)** | `Windows.Graphics.Capture`; `IGraphicsCaptureItemInterop::CreateForWindow` / `CreateForMonitor` for picker-less HWND/HMONITOR capture | **`windows-capture`** 2.0.1 (MIT; PyPI 2026-08-08; repo pushed 2026-12-06; ~540 stars). Rust core, abi3 wheel, **win_amd64 only** (no ARM64 wheel) [O]. Alternative: `winrt-Windows.Graphics.Capture` (pywinrt, MIT, 2026-12-12, ARM64 via `winrt-runtime`), lower level and needs D3D11 interop [O] | Per-window and per-monitor; cursor on/off (`IsCursorCaptureEnabled`); dirty-region info; minimum update interval; frames arrive only when content changes; also bundles a DXGI duplication session [O README] | **Yellow border:** the system draws a yellow border around captured items [C]. It can be removed only via `IsBorderRequired=false` (build 20348+). That needs user consent through `GraphicsCaptureAccess.RequestAccessAsync(Borderless)` and, for packaged apps, the `graphicsCaptureWithoutBorder` capability [C]. Whether an **unpackaged** Python process can drop the border without a prompt on Win11 is **[H]: test it**. Minimized windows produce no frames [I]. HDR content may need FP16 formats [C] | [C] Learn; [O] lib |
| **DXGI Desktop Duplication** | `IDXGIOutputDuplication::AcquireNextFrame` | **`dxcam`** 0.3.0 (MIT; 2026-03-12; wheels cp310–cp314 **win_amd64 only**) [O]. `bettercam` 1.0.0 (2023, repo stale since 2024): **avoid** | Per-output (monitor); claims 240+ fps at 1080p [O README]; region grab; multi-GPU/multi-output instances [O]; dirty/move rects [C] | Monitor-level only (no per-window). Returns `DXGI_ERROR_ACCESS_LOST` on desktop switch (e.g. UAC secure desktop), mode change or fullscreen transitions, so the session must be recreated [C]. The pointer may be separate from the image [C]. Rotation is handled by the app [C] | [C] Learn; [O] lib |
| **GDI BitBlt** | `BitBlt` from the screen DC; `PrintWindow` for per-window | **`mss`** 10.2.0 (MIT; 2026-04-23; pure ctypes, works on any arch including ARM64) [O] | Whole virtual screen or per-monitor; zero deps; simplest fallback | CPU copy, slower than WGC/DXGI [I: typically tens of fps at 1080p, not 100+]. `PrintWindow` with full-content rendering is not a documented flag set [I]. Some GPU/DRM content renders black [I] | [C] Learn; [O] lib |
| Multi-monitor and virtual screen | `GetSystemMetrics(SM_XVIRTUALSCREEN…)`; "The Virtual Screen"; `GetDpiForMonitor` | stdlib `ctypes` | The virtual screen can have negative origins (monitor left of or above primary) [C] | Keep one coordinate space (physical pixels, virtual-screen origin) across capture, UIA rects and SendInput [I] | [C] |
| DPI awareness | Per-Monitor V2 via manifest (preferred) or `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)` before any window or other import | stdlib `ctypes`; set as the **first line** of the entry point; bundle a manifest in the frozen exe | Under PMv2 the process sees raw pixels of every display and is never bitmap-stretched [C] | DPI-unaware/system-aware threads get **virtualized** coordinates from many APIs [C]. Awareness cannot be changed after init [C]. Import mss before pyautogui-family modules [O mss README] | [C] |
| **Excluding our overlay from captures** | `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE=0x11)` | stdlib `ctypes` (Electron: `setContentProtection(true)` calls this API [C Electron docs]) | Window shows on the monitor but is absent from captures [C]; Win10 2004+ [C] | Top-level window of the **calling process only** [C]. On pre-2004 builds it behaves like WDA_MONITOR (a black rectangle) [C]. Works only while DWM composes [C]. Not DRM; photos of the screen still show it [C]. It will also hide our UI from the user's own screen shares and recordings [I]. Expected to apply to WGC, DXGI and BitBlt alike [I: doc says the window "does not appear" anywhere but the monitor; verify per backend] | [C]/[I] |

**Performance notes:** dxcam claims 240+ fps at 1080p [O]. windows-capture claims to be the fastest Python capture library (benchmark image) [O]. For an agent, end-to-end latency is dominated by encoding and the model, not capture. Event-driven WGC frames plus dirty regions keep CPU low for a Skydive-style "live" stream [I].

### B2. Accessibility tree (Microsoft UI Automation)

| Option | Binding (license, status, last release) | Notes | Evidence |
|---|---|---|---|
| **comtypes direct** (`IUIAutomation`, `IUIAutomation2…6` from UIAutomationCore) | `comtypes` 1.5.0 (MIT; 2026-11-09; active, ~350 stars) [O] | Full control: CacheRequest, events, `IUIAutomation2` connection/transaction timeouts. More boilerplate | [C] Learn; [O] |
| **uiautomation** (yinkaisheng) | 2.0.29 (Apache-2.0; 2025-08-05; repo pushed 2026-06) [O] | Pythonic wrapper over comtypes; patterns; `ToBitmap`. Windows-MCP vendors it and adds CacheRequest-based tree building (Element + Children scope; Name, AutomationId, ControlType, ClassName, RuntimeId, ClickablePoint…) [O] | [O] |
| pywinauto (uia backend) | 0.6.9 stable (BSD-3; 2025-01); 1.0.0b1 pre-release (2026-10) [O] | High-level; good for tests; heavier per call [I] | [O]/[I] |
| Rust: uiautomation-rs | Apache-2.0; v0.26.0, 2026-12-12 [O] | For a native helper | [O] |
| C#: FlaUI (UIA3) | MIT; v5.0.0, 2025-02 [O] | For a .NET helper | [O] |

Key facts and guidance:
- **Performance.** Every `Current*` property read is a cross-process call. Caching (bulk fetch with `IUIAutomationCacheRequest`, using `TreeScope`, `AddProperty`, `AddPattern`, `TreeFilter`) gets everything in one call. `AutomationElementMode_None` gives lightweight cache-only references. `BuildUpdatedCache` refreshes after events. [C]
  - Naive tree walks of Chromium/Electron/Office windows can take seconds. [I]
  - Windows-MCP reports 0.2–0.5 s between actions with caching. [O]
  - Budget the tree: depth/node caps, skip off-screen and offscreen-flagged nodes. [I]
- **Timeouts.** Hung providers block callers. Set `IUIAutomation2.ConnectionTimeout`/`TransactionTimeout`; Windows-MCP uses 2 s / 5 s and skips unresponsive windows. [C API exists; O defaults]
- **Threading.** Make all UIA calls from a dedicated **MTA thread that owns no windows**. This matters because our overlay is our own UI. Calling UIA on our own UI thread can hang. Event handlers arrive on non-UI threads; add and remove them from one MTA thread. [C]
- **Patterns to use before synthetic input** [C Learn control-patterns overview]:
  - Invoke (buttons)
  - Value (set text without typing)
  - Toggle
  - ExpandCollapse
  - SelectionItem
  - Scroll / ScrollItem
  - Text (read documents)
  - LegacyIAccessible (fallback)

  These don't need focus or foreground and are DPI-independent. [I]
- **Events** (focus changed, structure changed, property changed, window opened) let us invalidate caches instead of re-walking the tree. [C]
- **Coverage gaps.** Games, canvas apps and some custom-drawn UIs expose little UIA. Fall back to OCR or a vision model. [I] Firefox needs an IAccessible2 path in some cases (Windows-MCP note). [O]
- **Overlay hit-testing.** `ElementFromPoint` may return our own overlay. Filter by our PID. [I]

### B3. Input injection

| Option | Binding | Notes | Evidence |
|---|---|---|---|
| **SendInput** (mouse + keyboard) | stdlib `ctypes` (no dependency). Recommended: own thin wrapper | Inserts events serially, uninterleaved with user input [C]. Returns the count inserted [C] | [C] |
| pynput | 1.8.2 (**LGPL-3.0**; 2026-05) [O] | Fine functionally; LGPL needs care when freezing/bundling [I] | [O]/[I] |
| PyAutoGUI / keyboard | 0.9.54 (2023) / 0.13.5 (**2020**) [O] | Stale; avoid | [O] |
| Background messages (PostMessage to HWND) | ctypes / Cua Driver | Doesn't steal focus [O cua]. Many apps ignore or mishandle posted input [I] | [O]/[I] |

- **UIPI.**
  - SendInput only reaches processes at **equal or lower integrity**. When UIPI blocks it, it fails **silently**: neither the return value nor GetLastError indicates UIPI. [C]
  - So a non-elevated agent cannot drive elevated (admin) windows or the UAC secure desktop. [C]
  - Detect elevated targets (`OpenProcess` + `GetTokenInformation(TokenIntegrityLevel)`), tell the user, and don't pretend success. [I]
  - Escape hatches:
    - **UIAccess=true**: requires an Authenticode-signed binary installed in a secure location such as Program Files, and launch by an admin user to reach high-IL UI. It is meant for assistive technology. [C]
    - Running elevated: discouraged. [I]
  - Other projects took the same stance. saadkamal/opensky cannot control elevated windows; localdive requires itself to be elevated to control elevated apps. [O]
- **Absolute coordinates.**
  - `MOUSEEVENTF_ABSOLUTE` takes coordinates normalized to 0–65535. Without `MOUSEEVENTF_VIRTUALDESK` they map to the **primary monitor**; with it, to the **entire virtual desktop**. [C]
  - Normalize against the virtual-screen origin and size from `GetSystemMetrics(SM_*VIRTUALSCREEN)` while running as Per-Monitor V2. [C/I]
  - Rounding at 65535 scale can shift 1 px on large desktops. Verify with `GetCursorPos`. [I]
- **Unicode typing.**
  - `KEYEVENTF_UNICODE` with `wVk=0` and `wScan` set to a UTF-16 code unit becomes `VK_PACKET`, which TranslateMessage turns into `WM_CHAR`. [C]
  - It is layout-independent, so it suits pt-BR accents. [I]
  - Send surrogate pairs as two events. [I]
  - It does **not** fire shortcuts. Use `KEYEVENTF_SCANCODE` for layout-independent shortcuts. [C]
  - Some apps (games, some remote-desktop clients) ignore VK_PACKET. [I] Prefer the UIA ValuePattern for text fields when available. [I]
- SendInput does not reset keyboard state. Check `GetAsyncKeyState` and always release modifiers on abort. [C] The OpenAI sample warns about stuck keys after a crash. [O]
- Injected events carry the `LLKHF_INJECTED`/`LLMHF_INJECTED` flags in low-level hooks, so anti-cheat or security software may react. [C flag exists / I consequence]

### B4. Window management

| API | Use | Binding | Evidence |
|---|---|---|---|
| `EnumWindows`, `GetWindowText`, `IsWindowVisible`, `GetWindowThreadProcessId` | Inventory of top-level windows | ctypes or `pywin32` 312 (PSF-style license; 2026-06-04; active, ARM64 wheels) [O] | [C] |
| `DwmGetWindowAttribute` (`DWMWA_CLOAKED`, `DWMWA_EXTENDED_FRAME_BOUNDS`) | Skip cloaked windows (suspended UWP, other virtual desktops); get true bounds without the drop shadow | ctypes | [C] |
| `SetForegroundWindow` | Activate a target before keyboard input | ctypes / pywin32 | [C] |
| `AllowSetForegroundWindow`, `LockSetForegroundWindow` | Foreground hand-off and lock semantics | ctypes | [C] |
| `ShowWindow` (SW_RESTORE/SW_SHOWNORMAL), `SetWindowPos` (HWND_TOPMOST, SWP_NOACTIVATE) | Restore, move, resize, z-order | ctypes | [C] |
| `IVirtualDesktopManager` (documented subset: is-on-current-desktop, move window) | Virtual desktop awareness | comtypes | [C] |

**Foreground lock** [C]. SetForegroundWindow succeeds only if:
- the caller is a desktop app;
- no `LockSetForegroundWindow` is in effect;
- no menu is active;
- **and** one of the following holds: the lock timeout expired, the caller is the foreground process, the caller was started by it, there is no foreground window, the caller **received the last input event**, or one of the processes is being debugged.

Even then, the call may be denied, and Windows flashes the taskbar button instead.

Implications:
- When the user just pressed our global hotkey, our process received the last input, so activation right after a hotkey is usually allowed. [I]
- Do not rely on the `AttachThreadInput` hack. [I]
- Prefer UIA patterns that don't need foreground. [I]
- Verify `GetForegroundWindow()` before typing. [I]
- `PyGetWindow` (2020) and `PyWinCtl` (2024) are stale. Use pywin32 or ctypes. [O]

### B5. OCR

| Engine | Binding (license, status, last release) | pt-BR | Notes | Evidence |
|---|---|---|---|---|
| **Windows.Media.Ocr** (`OcrEngine`) | `winrt-Windows.Media.Ocr` + `winrt-runtime` (pywinrt; MIT; 2026-12-12 / 2026-11-23; Python ≥3.11; ARM64 wheels for the runtime) [O]. `winsdk` is archived; use pywinrt [O]. `winocr` 0.0.15 (2024) is a thin helper [O] | Needs the OCR language capability installed. Community docs use `Add-WindowsCapability -Online -Name "Language.OCR~~~pt-BR~0.0.1.0"` (admin) [I]. Check `OcrEngine.AvailableRecognizerLanguages` at runtime [C] | Fast, on-device, free. Returns lines → words with bounding rects [C]. `MaxImageDimension` limit: tile large screenshots [C property exists; value [U]]. **Learn says this namespace is supported only for desktop apps with package identity** [C]. Widely used from unpackaged Python anyway [I], so it may work but is unsupported. Packaging with external location (sparse MSIX) grants identity [C] | [C]/[I] |
| Windows AI **TextRecognizer** (Windows App SDK, `Microsoft.Windows.AI.Imaging`) | WinAppSDK projections (pywinrt publishes WASDK wheels [O]) | Language coverage [U] | **NPU-only** (Copilot+ PCs); more accurate than OcrEngine; returns polygons and confidence [C]. Needs WinAppSDK and package identity [I] | [C]/[I] |
| **RapidOCR** (PP-OCR models on ONNX Runtime) | `rapidocr` 3.10.1 (Apache-2.0; 2026-12-08; repo pushed 2026-12-15; ~8.8k stars) [O] | Latin/multilingual recognition models cover Portuguese [I] | Cross-platform, offline, CPU/GPU, no package-identity issue. Model download size and latency are higher than OcrEngine [I] | [O]/[I] |
| PaddleOCR | 3.8.0 (Apache-2.0; 2026-12-03) [O] | Yes (100+ langs claimed) [O] | Heavy (paddlepaddle); prefer RapidOCR's ONNX packaging [I] | [O]/[I] |
| Tesseract | `pytesseract` 0.3.13 (Apache-2.0; 2024-08) + external binary [O] | `por` traineddata [I] | Weaker on UI screenshots and anti-aliased small text [I]; needs a separate install | [I] |

### B6. Global hotkeys

| Mechanism | Pros | Cons | Evidence |
|---|---|---|---|
| **RegisterHotKey** → `WM_HOTKEY` | No hook, cheap and robust. Fails cleanly if the combo is taken. `MOD_NOREPEAT` suppresses auto-repeat. Delivered to a window or thread queue | Only a **press** notification (no key-up), so on its own it can't do hold-to-talk [I]. Win-key combos are reserved for the OS [C]. F12 is reserved [C]. Some OS defaults (PrintScreen) behave specially [C] | [C] |
| **WH_KEYBOARD_LL** low-level hook | Sees down/up for every key; can swallow keys | Called on the installing thread, which needs a message loop [C]. If the callback exceeds `LowLevelHooksTimeout` (capped at **1 s** on Win10 1709+), the hook is **silently removed** on Win7+ [C]. A Python GIL stall can therefore kill it [I]. Looks like a keylogger to AV/EDR [I]. Learn suggests Raw Input for monitoring instead [C] | [C]/[I] |
| Raw Input (`RegisterRawInputDevices` + `RIDEV_INPUTSINK`) | Asynchronous key up/down monitoring without hook timeouts | Monitor only (can't swallow); a little more code | [C] |

Recommendation:
1. Use `RegisterHotKey` for activation.
2. For push-to-talk, on `WM_HOTKEY` begin watching for the release using a short Raw Input sink or `GetAsyncKeyState` polling. [I/H]
3. Avoid the `keyboard` lib (stale, 2020) and `global-hotkeys` (2024). [O]

### B7. Credentials

| Mechanism | Binding | Notes | Evidence |
|---|---|---|---|
| **Windows Credential Manager** (`CredWriteW`/`CredReadW`, `CRED_TYPE_GENERIC`) | **`keyring`** 25.7.0 (MIT; 2025-11-16; active) through `WinVaultKeyring` (pywin32-ctypes or pywin32 `win32cred`) [O] | Blob limit is **`CRED_MAX_CREDENTIAL_BLOB_SIZE` = 5×512 = 2560 bytes** [C], so long OAuth/refresh tokens may not fit. keyring defaults to **`CRED_PERSIST_ENTERPRISE`** (roams with roaming profiles) [O code]. Set it to `LOCAL_MACHINE` for API keys [I]. Any process running as the same user can read these [I] | [C]/[O] |
| **DPAPI** (`CryptProtectData` / `CryptUnprotectData`) | `pywin32` `win32crypt` or ctypes | User-bound encryption with an integrity MAC; optional extra entropy; `CRYPTPROTECT_LOCAL_MACHINE` makes data decryptable by any local user (don't use it) [C]. The prompt-struct flow is deprecated in **April 2027** [C]. Same-user malware can still decrypt [I]. Use it for large blobs (session caches, transcripts at rest) | [C]/[I] |

### B8. Overlay windows (cursor, highlights, captions, status pill)

| Element | Detail | Evidence |
|---|---|---|
| `WS_EX_LAYERED` | Per-pixel alpha through `UpdateLayeredWindow`, or a constant alpha/color key through `SetLayeredWindowAttributes` | [C] |
| `WS_EX_TRANSPARENT` + layered | **Click-through:** with this style, the layered window's shape is ignored and mouse events go to the windows underneath | [C] |
| `WS_EX_TOPMOST` | Above all non-topmost windows (change via SetWindowPos) | [C] |
| `WS_EX_NOACTIVATE` | Never becomes foreground on click and isn't activated by accessibility navigation, so the user's focus stays put | [C] |
| `WS_EX_TOOLWINDOW` | No taskbar button and not in Alt+Tab | [C] |
| **`SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`** | Keeps overlays out of **our own** screenshots, so the model never sees its own cursor or captions. Constraints: top-level, same process, Win10 2004+, DWM on (see B1) | [C] |
| Z-order limits | Without UIAccess, other topmost and shell surfaces (Start, notifications) can cover the overlay. UIAccess apps can be topmost "at any time" but need signing and a secure install location | [C] |
| Python options | Raw ctypes Win32 layered window (no deps); PySide6/Qt (LGPL) with transparent-for-input flags, then apply the affinity to its HWND [I]; Electron/Tauri if the UI is web-based (Electron's `setContentProtection` uses WDA_EXCLUDEFROMCAPTURE [C]) | [I]/[C] |

### B9. Launching apps

| Method | Use | Binding | Evidence |
|---|---|---|---|
| `ShellExecuteExW` (`SEE_MASK_NOCLOSEPROCESS` to get a process handle) | Launch executables, documents, URLs, protocol URIs (`ms-settings:`, `mailto:`) | ctypes / pywin32 / `os.startfile` | [C] |
| **App Paths** (`HKCU`/`HKLM\…\CurrentVersion\App Paths\<exe>`) | ShellExecuteEx resolves bare exe names (e.g. `winword.exe`) through App Paths; the Path value is prepended to PATH. CreateProcess does not use it [C for ShellExecuteEx search order] | winreg (stdlib) | [C] |
| **Start Menu enumeration / shell:AppsFolder** | Canonical list of user-visible apps, including Store apps with their **AUMIDs**: `Get-StartApps`, or the Shell.Application `AppsFolder` namespace. Only apps listed in Start appear | pywin32 `win32com.shell` / comtypes; PowerShell fallback | [C] |
| **AppUserModelID activation** | `IApplicationActivationManager::ActivateApplication(AUMID, args)` launches UWP/Store/packaged apps and returns the PID [C]. Alternative: ShellExecute `shell:AppsFolder\<AUMID>` [I] | comtypes | [C]/[I] |
| Fuzzy, localized name matching | Match the user's spoken name (often Portuguese) against localized Start Menu display names, as Windows-MCP's App tool does [O] | rapidfuzz/thefuzz | [O] |

---

## Recommended stack (Python 3.12 core)

| Subsystem | Primary | Fallback / notes |
|---|---|---|
| Process bootstrap | Per-Monitor V2 DPI awareness via manifest plus `SetProcessDpiAwarenessContext` on the first line; single physical-pixel coordinate space | Never import pyautogui-family modules |
| Screen capture | **`windows-capture`** (WGC: per-window/per-monitor, event-driven, dirty regions) | **`mss`** (any arch incl. ARM64; no border); **`dxcam`** for high-fps monitor streaming. Spike the yellow-border behavior for unpackaged processes [H] |
| Accessibility tree | **`comtypes` + vendored/wrapped `uiautomation`** with our own CacheRequest snapshot builder (model it on Windows-MCP, credit Apache/MIT); dedicated MTA thread; `IUIAutomation2` timeouts; UIA events for cache invalidation | pywinauto for tests; OCR or vision fallback when the tree is empty |
| Actions | **UIA patterns first** (Invoke/Value/Toggle/ExpandCollapse/Scroll), then our own **ctypes SendInput** (ABSOLUTE \| VIRTUALDESK, KEYEVENTF_UNICODE for text, scancodes for shortcuts); integrity-level check before acting; stuck-key cleanup | Cua Driver Python SDK (`cua-driver`, MIT) as an optional background-delivery backend after a spike |
| Window management | ctypes/pywin32: EnumWindows + DWM cloaked/bounds, guarded SetForegroundWindow, ShowWindow/SetWindowPos, IVirtualDesktopManager | — |
| OCR | **Windows.Media.Ocr via pywinrt** (pt-BR capability; tile to MaxImageDimension) | **RapidOCR** (ONNX) when the OCR pack is missing or the identity requirement bites; optional TextRecognizer on Copilot+ PCs |
| Hotkeys | **RegisterHotKey** + release detection through Raw Input / GetAsyncKeyState | Avoid WH_KEYBOARD_LL unless strictly needed (dedicated thread, minimal callback) |
| Credentials | **keyring** (set persistence to LOCAL_MACHINE) for API keys ≤2.5 KB | **DPAPI** (pywin32 win32crypt) for larger blobs |
| Overlay | Win32 layered + TRANSPARENT + TOPMOST + NOACTIVATE + TOOLWINDOW, plus **WDA_EXCLUDEFROMCAPTURE** on every overlay HWND | If the UI is Electron/Tauri, use content protection; check on Win10 builds below 2004 (black-box behavior) |
| App launch | Start Menu/AppsFolder index (AUMID + localized names) → `IApplicationActivationManager` for packaged apps, `ShellExecuteExW` for Win32 (App Paths aware) | `os.startfile` for documents and URIs |
| Browser (optional) | **Playwright** with a dedicated profile | Don't attach to the user's default Chrome profile (blocked since Chrome 136) |
| Packaging | Consider **MSIX packaging with external location** to gain package identity: officially unlocks Windows.Media.Ocr, the WGC borderless capability, and future agent-connector registration | [I] |
| Evaluation | **WindowsAgentArena** + our own pt-BR task suite | — |
| Native helper (if needed) | Rust: windows-rs + windows-capture + uiautomation-rs (PyO3) | C#: FlaUI + CsWinRT helper process |

## Security notes (cross-cutting)

- **Prompt injection from screen content** is the top risk for every project above. Anthropic and OpenAI both say so explicitly. [C] Mitigate with per-app allowlists, confirmation for irreversible actions, and no PowerShell/Registry tools by default (unlike Windows-MCP's broad toolset). [I]
- **Telemetry defaults.** Windows-MCP ships PostHog analytics, opt-out only. [O] Any reused code must have telemetry removed or made opt-in.
- **Model weights.** Avoid pickle `.pt` weights from unpinned refs. Prefer ONNX or safetensors with pinned hashes. [I]
- **License hygiene.** Avoid GPL (Open-Interface), AGPL (cua-som and some OmniParser detector weights) and FSL (Cua Spaces) in core. LGPL (pynput, PySide6) needs care when freezing the app. [C/I]
- **Integrity boundaries.** Never auto-elevate to "fix" UIPI failures. Surface them to the user. [I]

---

## Sources (all accessed 2026-12-16)

GitHub repositories (metadata via `gh api` / `gh release list`, READMEs read via the API):
- https://github.com/openinterpreter/openinterpreter ; https://github.com/openinterpreter/interpreter-workstation ; https://github.com/openinterpreter/interpreter-cua
- https://github.com/microsoft/UFO (README, requirements.txt) ; https://microsoft.github.io/UFO/
- https://github.com/microsoft/OmniParser
- https://github.com/microsoft/autogen ; https://github.com/microsoft/agent-framework ; https://github.com/microsoft/magentic-ui
- https://github.com/browser-use/browser-use
- https://github.com/OpenHands/OpenHands
- https://github.com/simular-ai/Agent-S (README, setup.py, gui_agents/s3/README.md)
- https://github.com/bytedance/UI-TARS ; https://github.com/bytedance/UI-TARS-desktop
- https://github.com/e2b-dev/open-computer-use ; https://github.com/iFurySt/open-computer-use ; https://github.com/QwenLM/open-computer-use
- https://github.com/anthropics/claude-quickstarts (computer-use-demo, computer-toolset, computer-use-best-practices) ; https://github.com/anthropics/anthropic-sdk-python/blob/main/computer-toolset.md
- https://github.com/openai/openai-cua-sample-app
- https://github.com/microsoft/playwright-python ; https://github.com/microsoft/playwright-mcp
- https://github.com/asweigart/pyautogui ; https://github.com/pywinauto/pywinauto ; https://github.com/FlaUI/FlaUI ; https://github.com/microsoft/WinAppDriver
- https://github.com/Jeomon/Windows-Use ; https://github.com/CursorTouch/Windows-MCP (README, pyproject.toml, source tree)
- https://github.com/trycua/cua (README, libs/cua-driver/README.md) ; https://cua.ai/docs/cua-driver/concepts/how-cua-driver-works
- https://github.com/bytebot-ai/bytebot ; https://github.com/xlang-ai/OpenCUA ; https://github.com/microsoft/fara ; https://github.com/microsoft/WindowsAgentArena
- https://github.com/mediar-ai/terminator ; https://github.com/OthersideAI/self-operating-computer ; https://github.com/showlab/computer_use_ootb ; https://github.com/AmberSahdev/Open-Interface ; https://github.com/OpenAdaptAI/OpenAdapt ; https://github.com/X-PLUG/MobileAgent
- https://github.com/saadkamal/opensky ; https://github.com/EschatiaLabs/localdive ; https://github.com/Abhishek764/opensky ; https://github.com/BOT-HARI-01/opendive ; https://github.com/Valen-Team/open-skydive ; https://github.com/wr-web/openskydive ; https://github.com/Rikinshah787/open-skydive ; https://github.com/MT25MB/MurmurAI
- https://github.com/yinkaisheng/Python-UIAutomation-for-Windows ; https://github.com/enthought/comtypes ; https://github.com/mhammond/pywin32 ; https://github.com/pywinrt/pywinrt ; https://github.com/pywinrt/python-winsdk
- https://github.com/NiiightmareXD/windows-capture (incl. windows-capture-python README) ; https://github.com/ra1nty/DXcam ; https://github.com/RootKit-Org/BetterCam ; https://github.com/BoboTiG/python-mss
- https://github.com/jaraco/keyring (keyring/backends/Windows.py) ; https://github.com/RapidAI/RapidOCR ; https://github.com/PaddlePaddle/PaddleOCR ; https://github.com/tesseract-ocr/tesseract
- https://github.com/boppreh/keyboard ; https://github.com/moses-palmer/pynput ; https://github.com/microsoft/windows-rs ; https://github.com/leexgone/uiautomation-rs ; https://github.com/enigo-rs/enigo ; https://github.com/nashaofu/xcap ; https://github.com/microsoft/CsWinRT

PyPI JSON API (versions, dates, licenses, wheel tags): https://pypi.org/pypi/{windows-capture, dxcam, bettercam, mss, uiautomation, pywinauto, comtypes, pywin32, winrt-Windows.Media.Ocr, winrt-runtime, winrt-Windows.Graphics.Capture, keyring, rapidocr, rapidocr-onnxruntime, paddleocr, pytesseract, pyautogui, pynput, keyboard, playwright, open-interpreter, gui-agents, browser-use, windows-mcp, windows-use, cua-agent, cua-computer, cua-driver, magentic-one-cli, autogen-ext, winsdk, pywinctl, pygetwindow, win32more, winocr, global-hotkeys, uiautomation-mcp}/json

News / third-party:
- https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use/
- https://www.aljazeera.com/economy/2026/12/15/openai-launches-ai-interface-for-controlling-computer-by-voice
- https://decrypt.co/385095/openai-skydive-chatgpt-control-your-computer-real-time
- https://qz.com/how-chatgpt-went-from-text-chatbot-to-skydive-desktop-control
- https://contextbolt.com/blog/chatgpt-skydive-windows/
- https://alphasignal.ai/news/openai-ships-gpt-live-voice-to-desktop-turning-speech-into-agent-control.md
- https://tokenstrom.com/posts/skydive-for-free-the-open-source-clones-compared-and-where-local-hits/
- https://github.com/topics/skydive-alternative
- https://developer.chrome.com/blog/remote-debugging-port
- https://www.electronjs.org/docs/latest/api/browser-window (setContentProtection)
- https://support.microsoft.com/en-us/windows/ai/ai-features/experimental-agentic-features

Microsoft Learn:
- Capture:
  - https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture
  - https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/screen-capture
  - https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.isborderrequired
  - https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureaccess.requestaccessasync
  - https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.iscursorcaptureenabled
  - https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nn-windows-graphics-capture-interop-igraphicscaptureiteminterop
  - https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/desktop-dup-api
  - https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgioutputduplication-acquirenextframe
  - https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-bitblt
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow
  - https://learn.microsoft.com/en-us/windows/win32/gdi/the-virtual-screen
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getsystemmetrics
- DPI:
  - https://learn.microsoft.com/en-us/windows/win32/hidpi/high-dpi-desktop-application-development-on-windows
  - https://learn.microsoft.com/en-us/windows/win32/hidpi/setting-the-default-dpi-awareness-for-a-process
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setprocessdpiawarenesscontext
  - https://learn.microsoft.com/en-us/windows/win32/api/shellscalingapi/nf-shellscalingapi-getdpiformonitor
- UIA:
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-cachingforclients
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-howto-use-caching
  - https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomationcacherequest
  - https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomation2
  - https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomation-elementfrompoint
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpatternsoverview
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-implementingvalue
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-eventsoverview
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-threading
  - https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-securityoverview
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwineventhook
- Input:
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-mouseinput
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-keybdinput
  - https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control
  - https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-gettokeninformation
- Windows:
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumwindows
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-allowsetforegroundwindow
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-locksetforegroundwindow
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-attachthreadinput
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-showwindow
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos
  - https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/nf-dwmapi-dwmgetwindowattribute
  - https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute
  - https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ivirtualdesktopmanager
- OCR:
  - https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr
  - https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine
  - https://learn.microsoft.com/en-us/windows/ai/apis/text-recognition
  - https://learn.microsoft.com/en-us/powershell/module/dism/add-windowscapability
  - https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/modernize-packaged-apps
  - https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/grant-identity-to-nonpackaged-apps
- Hotkeys:
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey
  - https://learn.microsoft.com/en-us/windows/win32/winmsg/lowlevelkeyboardproc
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowshookexw
  - https://learn.microsoft.com/en-us/windows/win32/inputdev/raw-input
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerrawinputdevices
- Credentials:
  - https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw
  - https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew
  - https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw
  - https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata
- Overlay:
  - https://learn.microsoft.com/en-us/windows/win32/winmsg/extended-window-styles
  - https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features (layered windows, click-through)
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setlayeredwindowattributes
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-updatelayeredwindow
  - https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity
- Launch:
  - https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw
  - https://learn.microsoft.com/en-us/windows/win32/shell/app-registration
  - https://learn.microsoft.com/en-us/windows/win32/shell/appids
  - https://learn.microsoft.com/en-us/windows/configuration/store/find-aumid
  - https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iapplicationactivationmanager-activateapplication
- Agents:
  - https://learn.microsoft.com/en-us/windows/ai/mcp/overview
