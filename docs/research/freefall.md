# Freefall (walidboulanouar/freefall): legitimacy check and deep analysis for a Windows-native Skydive alternative

- Analyst role: "Freefall Analyst"
- Analysis date: 2026-12-16
- Repository state analysed: `main` at `8189603` (2026-12-16 02:44 UTC). The latest release tag is `v0.2.0`, which points at `e927745`. The released MSI, DMG and AppImage were built from that tag.
- Method: read-only `gh` API calls (repo, user, contributors, releases, issues, PRs, CI runs and logs, search) and static reading of a fresh clone. No script, build tool, package manager, installer or binary from the repository was run. All paths below are relative to the repository root.

Evidence labels: **CONFIRMED** = read in code or another primary source (repo file, API response, CI log). **OBSERVED** = seen in metadata or behaviour reported by third parties (issue comments, marketing pages). **INFERRED** = a reasoned conclusion from confirmed facts. **HYPOTHESIS** = plausible but not verified. **UNKNOWN** = could not be determined.

---

## 0. Executive summary

1. **It is legitimate, but very young and moving very fast.** The canonical repo is `github.com/walidboulanouar/freefall`. It is MIT licensed (copyright "Freefall contributors"). It is not a fork. It was created on 2026-12-15 at 00:03 UTC, about one day after Skydive launched. The owner account dates from 2020-10-01 and has 381 public repos. The project has about 8.5k stars and about 1.5k forks. CI is broad and mostly green. (CONFIRMED) There are anomalies worth noting:
   - About 60k lines of non-test code and 38k lines of tests landed in roughly 27 hours.
   - History is mostly large maintainer squash commits that fold in community work.
   - Only 16 of 722 PRs show as merged.
   - The marketing leans on SEO ("The #1 open-source alternative…").

   (CONFIRMED/OBSERVED) Several look-alike repos exist (section 1.6).

2. **Architecture: one Python "brain" plus one native client per OS, joined by a versioned WebSocket protocol.**
   - The **brain** (`src/freefall`, Python, about 23k LOC) holds the planner loop, providers, the fast decision model, the safety gate, tasks, the MCP server and Live mode.
   - The **macOS client** (`app/`, Swift, about 20k LOC, no third-party packages) does capture, audio, Accessibility, CGEvent input, the overlay "companion", the menu-bar UI and Keychain.
   - The **Windows and Linux clients** (`clients/`, Rust, about 13.8k LOC including a shared core) speak the same protocol (`protocol/freefall-protocol.v1.json`, JSON Schema 2020-12). (CONFIRMED)

3. **Model I/O: one command per line, in text, streamed, and dispatched as each line arrives.** The planner does not use native tool calling: it writes lines such as `click X Y` or `press #N`. Each complete line is parsed, safety-checked and executed while the model is still writing. A separate fast **decision model** answers typed questions (risk, step done, addressed to agent, needs replan, target). (CONFIRMED)

4. **Providers**, all as thin HTTP or WebSocket clients with no vendor SDKs:
   - OpenAI (Responses API over SSE; Realtime over WebSocket)
   - Anthropic (Messages over SSE)
   - Google Gemini (streamGenerateContent over SSE; Live over WebSocket; Computer Use)
   - OpenRouter, DeepSeek, the Vercel AI Gateway
   - Ollama, LM Studio, vLLM and other OpenAI-compatible servers
   - "ChatGPT plan" through a locked-down Codex CLI
   - Qwen Omni realtime (experimental)

   Decision backends: OpenAI Decisions API (`/v1/decisions`, `gpt-6-luna`), structured output from any provider, TypeSafe Jev, Nemotron on a self-hosted server, or an offline heuristic. (CONFIRMED)

5. **What exists for Windows today is a headless command-line preview, not a desktop app.** Two code paths exist (CONFIRMED):
   - **(a)** The Python brain's own experimental Windows command line (`freefall run`), using mss capture, SendInput through ctypes and low-level hooks.
   - **(b)** A Rust client, `freefall-windows`. It uses Windows.Graphics.Capture, UI Automation, PostMessage for background input, SendInput for drive (refused for now) and WH_*_LL hooks for the stop key. It talks to the bundled Python brain over a loopback WebSocket. The MSI ships (b) plus a standalone CPython brain. It is unsigned.

   Missing on Windows: GUI, tray, overlay or companion, drawing, microphone or push-to-talk, spoken replies, Keychain-equivalent storage, drive mode, Live mode and `open "App"`. Issue #63 accepted a "Win32 app shell" lane (tray, companion, consent UI), but no code for it is in `main` yet. (CONFIRMED/OBSERVED)

6. **Recommendation input (INFERRED).** The Windows side of Freefall is an early **client of a Python brain**, not a native agent. A Windows-native project could:
   - **(a) Complement it:** build the GUI shell around Freefall's protocol and brain, possibly reusing `clients/core` and `clients/windows`.
   - **(b) Be independent:** a native agent that borrows Freefall's proven designs under MIT with attribution: the line grammar, element table, decision questions, safety-gate layers, Esc-twice stop, confirmation UX, disclosure and Private mode.

   A hybrid seems strongest: native app and native agent loop, plus optional wire compatibility with Freefall protocol v1. See sections 22 and 25.

---

## 1. Legitimacy and provenance

### 1.1 Canonical repository (CONFIRMED, `gh api repos/walidboulanouar/freefall`)

| Field | Value |
|---|---|
| Full name | `walidboulanouar/freefall` (repo id 1497050842) |
| Fork? | No |
| Created / last push | 2026-12-15T00:03:35Z / 2026-12-16T02:44:17Z |
| Description | "The #1 open-source alternative to OpenAI Skydive. Talk, it clicks. Voice + screen agent for macOS that works with any model." |
| Homepage | `freefall.run`. GitHub Pages is enabled; the site sources are in `docs/` and the README also links `walidboulanouar.github.io/freefall/` |
| License (API) | MIT (`spdx_id: MIT`). `LICENSE` is the standard MIT text, "Copyright (c) 2026 Freefall contributors" |
| Stars / forks / watchers | 8,449 → 8,542 stars and 1,478 → 1,492 forks during this session; 15 subscribers |
| Open issues count (issues + PRs) | 634 |
| Topics | ai-agent, claude, computer-use, gemini, llm, macos, mcp, open-source, openai, swift, swiftui, voice-assistant |
| Languages (bytes) | Python 2,130,579; Swift 1,368,053; Rust 613,793; Shell 57,308; Makefile 12,436; PowerShell 7,068; Batchfile 223 |

### 1.2 Owner identity (CONFIRMED, public GitHub profile)

- Login `walidboulanouar` (user id 72222865). Display name "Boulanouar Walid". Location listed as Paris, France. Blog domain `ayautomate.com`. Bio "Building agents more than you can count".
- Account created **2020-10-01**, about 6 years old. 381 public repos, 87 gists, 398 followers.
- INFERRED: this is a real, long-lived account with a pattern of many agent repos. It is not a throwaway impostor account.

### 1.3 Contributors, governance and velocity

- Contributors API (CONFIRMED): walidboulanouar (21 commits), then 11 others with 1 to 3 commits each.
- Git history: 38 commits in about 27 hours (2026-12-15 00:03 to 2026-12-16 02:44). (CONFIRMED)
- Big squash commits by the maintainer (CONFIRMED, `git show --shortstat`):
  - `ae01249` (first commit, v0.1.0 brain): 73 files, +9,448
  - `e03099e` ("Add the native macOS app", 45 minutes later): 62 files, +7,289
  - `2f7aa07` ("Draw on screen, local voice, Windows and Linux clients…"): 338 files, +38,228
  - `8189603`: 48 files, +16,180
- PRs (CONFIRMED, search API): 722 total, 559 open, 151 closed unmerged, 16 merged. Issues: 96 total (80 open, 17 closed). Several maintainer commits describe themselves as "community fixes".
  - INFERRED: most community PRs are re-implemented or folded into maintainer squash commits rather than merged. The release notes credit 47 contributors by handle.
- INFERRED: the code size and polish at publication (a full Swift app 45 minutes after the first commit) suggests development before the public repo, heavy AI-assisted generation, or both. Several contributors state openly in issues that they use Claude Code or Codex. (OBSERVED)
- Star authenticity is **UNKNOWN**. The stargazer list endpoints returned 404 or empty results, so account ages could not be sampled. The project's own site claimed "1,200+ stars and 190+ forks in its first day" (`docs/openai-skydive-alternative-windows/index.html`). The API showed about 8.5k after about 27 hours, growing about 100 per hour during this session. (OBSERVED) That is consistent with virality around the Skydive launch, but it is not verified.

### 1.4 Releases and CI (CONFIRMED)

- Tags: `v0.1.0` → `7709dd5`, `v0.2.0` → `e927745`. There is one GitHub release, "Freefall v0.2.0", published 2026-12-15T22:21Z by `github-actions[bot]`.
- Release assets: `Freefall-macOS.dmg`, `Freefall-windows-x64.msi`, `Freefall-linux-x86_64.AppImage`, `freefall-sbom.spdx.json`, `SHA256SUMS`.
- Release notes state that the DMG is unsigned and not notarized, and that the MSI is unsigned (SmartScreen may warn).
- CI (`.github/workflows/ci.yml`) has jobs for:
  - lint, schema, gitleaks, audit (pip-audit, cargo-deny), workflows (actionlint, zizmor), leak-scan, dependency-review (license allow-list)
  - python-{macos, ubuntu, windows}, rust-{macos, ubuntu, windows}, linux-e2e, swift, install, msi

  Actions are pinned by SHA and the token is read-only. Run `49704098877` on `8189603` passed every job. A parallel run of the same commit failed `python-macos`. (CONFIRMED)

### 1.5 License and third-party notices (CONFIRMED)

- Project license: MIT.
- Pointer lane: optional Dexter-1 model and server by Steelman Labs (Apache-2.0). Not bundled.
- Speech models are downloaded on demand from Hugging Face, pinned to a revision and checked by SHA-256: Parakeet and Canary by NVIDIA (CC BY 4.0), Whisper by OpenAI, ONNX conversions by istupakov and onnx-community.
- `clients/windows/src/keys.rs` is credited as ported from the MIT fork `aievolutionpl/Voice-control-agent` (`clients/MONOREPO.md`).

### 1.6 Forks, mirrors and look-alike repos (CONFIRMED metadata, `gh search` and `gh api`)

| Repo | Fork? | Created | Stars | Lang | Notes |
|---|---|---|---|---|---|
| walidboulanouar/freefall | no | 2026-12-15 | ~8.5k | Python/Swift/Rust | **canonical** |
| kendrekaran/freefall | no | 2026-12-15 | 43 | Swift | Same name, independent "Mac control by voice or text" |
| colonelpanic8/freefall | no | 2026-12-15 | 30 | Rust | "Unofficial native Rust client for OpenAI Skydive" (Linux/Android, WebRTC). Different project, same name |
| Freefall-Windows/Freefall-Windows | no | 2026-12-15 | 3 | Rust | Org-style account named after the project (user created 2026-08-31, 2 repos). Claims a Rust DXGI port. Not affiliated per any upstream evidence |
| PrabhashNandan78/winfall | no | 2026-12-15 | 3 | Python | "Open-source Skydive alternative for Windows" |
| 47thtechcorner/RayCodes_Freefall_Agent | no | 2026-12-15 | 4 | HTML | No license. SEO-style title naming Freefall. HYPOTHESIS: content farm |
| aievolutionpl/Voice-control-agent | **yes** (of freefall) | 2026-12-15 | 2 | Python | Early Windows port. Its key map was ported upstream |
| Other "Skydive alternative" repos | no | 2026-12-14/15 | 0–9 | mixed | e.g. BOT-HARI-01/opendive, hasanyahsitr/opendive, cianmag/scubadive, Saipavanq/Airfall, owainlewis/skyfall |

- A third-party port was posted on a non-GitHub host in issue #63 (OBSERVED). Treat it as untrusted.
- Freefall's own Windows page says a competitor, "Opensky" (MIT), offers a signed Windows download (OBSERVED, `docs/openai-skydive-alternative-windows/index.html`). Not verified here.

**Legitimacy verdict (INFERRED):** this is the genuine original repository by a real long-standing developer. It is MIT and usable. Treat the release binaries as untrusted: they are unsigned and come from a 1-day-old pipeline. Treat the project as high-churn: the protocol, files and behaviour change several times a day.

---

## 2. Repository structure and size

| Path | Role | LOC (code, CONFIRMED by `wc -l`) |
|---|---|---|
| `src/freefall/` | Python brain: planner, providers, decisions, safety, server, MCP, Live, audio, CLI | 23,310 |
| `tests/` | Python tests (offline, fakes) | 27,231 |
| `app/Sources/` | macOS client (Swift): FreefallCore (protocol, safety, mapping), FreefallClient (capture, audio, AX, executor, overlay), FreefallApp (menu-bar app), `freefall-client` (headless), FixtureApp | 20,302 |
| `app/Tests/` | Swift tests | 7,858 |
| `clients/protocol/src` | Rust wire contract | 1,092 |
| `clients/core/src` (+tests) | Rust OS-neutral session, safety, privacy, fakes, runner | 3,035 (+1,238) |
| `clients/windows/src` (+tests) | Rust Windows backends and binary | 4,323 (+511) |
| `clients/linux/src` | Rust Linux backends (X11, Wayland portals, AT-SPI) | 4,515 |
| `clients/brain/gate/src` | Rust port of the brain's gate deny rules ("Rust brain phase 1") | 880 |
| `protocol/` | `freefall-protocol.v1.json` + README | 531 JSON |
| `scripts/` | Packaging (DMG brain, install), CI tools, benchmarks | 2,548 |
| `docs/` | GitHub Pages site (SEO pages, `install.sh`, release notes) | 1,584 |
| `benchmarks/` | Raw benchmark JSON | — |

Language totals (non-test): Python ~25.8k, Swift ~20.6k, Rust ~13.8k, shell ~1.4k, PowerShell 123. Python-side Windows code is about 593 LOC (`src/freefall/_win32.py`, `act/windows.py`, `act/interrupt_win.py`, `capture/displays_win.py`).

---

## 3. Dependencies and licenses

**Python (`pyproject.toml`, exact pins, CONFIRMED):**
- Core: `mcp==1.30.0` and its stack (starlette, uvicorn, sse-starlette, pydantic, pydantic-settings, jsonschema, pyjwt, cryptography, python-multipart, httpx-sse), `httpx==0.29.0`, `websockets==15.0.1`, `python-socks`, `msgpack`, `pillow==13.0.0`, `mss==10.2.0`, `click`, `python-dotenv`.
- macOS only: `pyobjc-*==13.1` (Cocoa, Quartz, ScreenCaptureKit, ApplicationServices, AVFoundation, CoreMedia, CoreAudio, CoreText).
- Extras: `voice` = `sounddevice==0.5.6`; `local-stt` = `onnx-asr==0.13.0`, `onnxruntime==1.23.2`, numpy, protobuf, sympy and others; `dev` = pytest, coverage.
- Licenses (INFERRED from upstream projects, not re-verified here): all permissive. mcp, pydantic, mss, pyobjc, jsonschema, pyjwt, sounddevice, onnxruntime and onnx-asr are MIT. httpx, websockets, starlette, uvicorn, click, numpy, protobuf and sympy are BSD-3. cryptography is Apache-2.0/BSD. msgpack and python-socks are Apache-2.0. Pillow is HPND/MIT-CMU.
- CI enforces an allow-list on new dependencies: MIT, Apache-2.0, BSD-2/3, ISC, MPL-2.0, PSF, Unicode-3.0, Unlicense, 0BSD, Zlib, CC0, IJG (CONFIRMED, `.github/workflows/ci.yml` dependency-review).

**Swift (`app/Package.swift`, CONFIRMED):** no third-party packages; Apple frameworks only. Builds with the Command Line Tools and needs macOS 14 or later.

**Rust (`clients/Cargo.toml`, exact `=` pins plus `Cargo.lock` checksums, CONFIRMED):**
- `serde 1.0.230`, `serde_json`, `tungstenite 0.30.0` (no TLS), `regex 1.13.2`, `fancy-regex 0.20.2`.
- Windows: Microsoft's `windows` crate `=0.62.2` (MIT OR Apache-2.0), with the features Graphics_Capture, Direct3D11, Dxgi, Dwm, Gdi, Imaging (WIC), Com, WinRT, UI_Accessibility, UI_HiDpi, KeyboardAndMouse and WindowsAndMessaging.
- Linux: `x11rb 0.13.2`, `zbus 5.13.2`, `jpeg-encoder 0.6.1`, optional `pipewire 0.9.2`.
- `clients/deny.toml` allows only MIT, Apache-2.0, Unicode-3.0, Unlicense and IJG, and only crates.io sources.

---

## 4. Architecture and component boundaries

```
             +--------------------------- macOS client (Swift, app/) ---------------------------+
 mic --->  Audio.swift (AVAudioEngine -> 24 kHz PCM16, 40 ms) --+
 screen -> Capture.swift (ScreenCaptureKit, FrameGate, JPEG) ---+--> ClientSession --WS--> brain
 user ---> InputTap (listen-only CGEventTap: Esc x2, takeover)   |        ^   computer.commands, confirm.request,
 hotkey -> Carbon RegisterEventHotKey (push to talk)             |        |   say, ink.draw, task.updated
 overlay <- Overlay/DrawOverlay (NSPanel, SwiftUI companion)  <--+        |
 acts ---> Executor (AX first, CGEventPostToPid, CGEvent HID)  <---------+
 keys ---> KeychainStore -> env vars -> BrainProcess (spawns Python brain on loopback)
             +----------------------------------------------------------------------------------+

             +------------------------------ brain (Python, src/freefall) ----------------------+
 server/ (WebSocket /v1/session, control channel) -> Session -> instant.py (no-model grammar)
   -> brain/loop.py (planner turn: newest frame + context -> provider.stream -> LineParser ->
      per-line SafetyGate.assess (decider risk, rules, floor) -> dispatch -> settle -> next turn)
   -> decide/ (fast typed decisions)  providers/ (HTTP/SSE/WS adapters)  live/ (realtime agent)
   -> audio/ (STT, VAD)  tasks/ (task list, routines)  mcp/ (MCP server)  telemetry (local JSONL)
             +----------------------------------------------------------------------------------+

 Windows/Linux clients (Rust, clients/): core (session, safety, privacy, runner) + OS backends
 (capture, accessibility, input, process probe) -> same protocol to the same Python brain.
```

**Boundaries (CONFIRMED):**
- The brain never touches the OS directly in app mode. It sends command lines (`computer.commands` with `WireCommand{cmd_id, line, frame_seq, mode, target, element…}`), and the client decides how to execute them.
- The client enforces some rules itself, whatever the brain sends:
  - Guide mode refuses every acting line.
  - Private mode fails closed.
  - Password fields are never read.
  - A client without UI denies every `confirm.request`.

  (`protocol/README.md`, `clients/MONOREPO.md`)
- The protocol is one WebSocket per session at `ws://127.0.0.1:8765/v1/session`. Text frames carry JSON envelopes `{type, id, session, ts, data}` with `additionalProperties: false`. Binary frames carry media behind a 13-byte big-endian header `>BdI` (kind u8, ts f64, seq u32). Kind 1 is a JPEG screen frame, kind 2 is audio in (PCM16 24 kHz mono), kind 3 is voice out (PCM16 24 kHz mono). (CONFIRMED, `protocol/freefall-protocol.v1.json`)
- The protocol is checked in four places: `tests/test_protocol_spec.py`, `ProtocolSpecTests.swift`, `clients/core/tests/spec.rs` and `clients/protocol/tests/spec.rs`.

**Protocol events (CONFIRMED):**
- Client → brain: `session.create` (fields: client, displays, modes, mode, input_backend, target_app, capabilities, drive_consent, capture, confirmations, platform, app_notes), `input.text.append`, `input.audio.end`, `computer.command.results`, `computer.input.nack`, `task.activate/dismiss/finish`, `confirm.reply`, `client.state`, `media.frame.meta`, `live.start/stop`, `ax.result`, `ax.elements`, `memory.set`, `answer.insert`, `draw.event`, `routines.set`.
- Brain → client: `session.created`, `computer.label.updated`, `computer.commands`, `computer.safety.started/finished`, `confirm.request`, `ink.draw`, `say`, `task.updated`, `clock.report`, `error`, `live.state`, `live.transcript`, `live.activity`, `ax.query`.
- Capabilities: `ax.query`, `ax.elements`, `live`, `voice.out`, `draw`, `draw.visible`, `routines`.
- Modes: `dry-run` (the default), `background`, `drive`, `guide`.
- Client errors: `stale_target`, `no_frame_mapping`, `no_target_app`, `off_target_window`, `off_target_element`, `element_disabled`, `bad_command`, `draw_limit`, `draw_secure_field`, `draw_paused`.

### 4.1 Startup flow (macOS app, CONFIRMED unless noted)

1. `app/Sources/FreefallApp/main.swift`: the AppDelegate creates the NSStatusItem (menu-bar icon), the popover, a minimal main menu (so Cmd+V works in an accessory app), the update controller and the global hotkeys.
2. `BrainProcess.swift` / `BrainLaunch.swift`: if nothing answers at the brain URL, the app starts the Python brain from the bundle, the source `.venv` or `uv run`. API keys go only into the child's environment. Keys are read from the Keychain account named after the env var, under service `ai.freefall.app`. Output goes to `~/Library/Logs/Freefall/brain.log`. The child exits when its stdin closes, so it dies with the app.
3. Onboarding (`OnboardingView.swift` and related files; "three-step onboarding" since `3353e62`):
   - Asks for the microphone first, then Screen Recording, Accessibility and Input Monitoring.
   - Has you pick a model and paste a key, which is saved to the Keychain.
   - Shows a one-time disclosure of what is sent to whom. It re-asks for each new provider company (`Disclosure.swift`).
   - Runs a dry run. A keyless, network-free "Demo" model (`fake:demo`) is offered.
4. `ClientSession.swift` connects the WebSocket and sends `session.create` (platform, modes, capabilities, capture scope, target app, drive consent, confirmations, app notes). It then starts capture, the input tap and the overlay. Audio starts only while the talk key is held.

### 4.2 Brain modules (CONFIRMED)

- `brain/loop.py`: the planner turn loop (section 9).
- `brain/prompt.py`: system prompts and per-turn context (section 11).
- `commands.py`: line grammar and incremental lenient parser.
- `safety/gate.py` and `safety/killswitch.py`.
- `decide/*`: the decision backends.
- `providers/*`: the provider adapters.
- `server/*`: the WebSocket hub, session, dispatch (`WireGate` and `WireSink`), routines.
- `live/*`: the realtime agent, the target resolver, the backends.
- `audio/*`: STT, energy VAD, utterance cleanup, on-device speech.
- `elements.py`: the accessibility element table.
- `instant.py`: no-model commands.
- `tasks/*`: the task store and saved routines.
- `mcp/`: the MCP server.
- `telemetry.py`: local JSONL only.
- `redact.py`: removes secrets from errors.
- `update.py`: a signed update manifest; off until a key is published.
- `config.py`: TOML + environment + CLI configuration.
- `cli.py`: `run`, `serve`, `mcp`, `doctor`, `replay`, `bench`, `models`, `notes`, `speech-model`.

---

## 5. UI (macOS) (CONFIRMED)

- **Menu-bar app.** An NSStatusItem opens a SwiftUI popover (`PopoverView.swift`) containing:
  - an ask field with a shortcut hint
  - a mode switch: Dry-run, Background (the app default), Drive (requires "Allow Drive mode" in Settings) and Guide
  - the running task with its steps
  - a Stop button

  When the menu bar cannot host the popover, a floating command `NSPanel` is used instead.
- Other windows: Settings (`SettingsView.swift`: Models, Voice, Shortcuts, Privacy and Private mode, per-app notes, memory, Safety, drawing speed), History (tasks grouped by local day) and Share.
- **Companion overlay ("the Drop").**
  - `UI/Overlay.swift`: one transparent `NSPanel` per screen at `.screenSaver` level, borderless and `.nonactivatingPanel`. It ignores mouse events except over the pills (stop, cancel, now). It joins all Spaces, works in full screen and is excluded from capture (`sharingType = .none`) unless the user lets the model see it.
  - `UI/BuddyModel.swift` is advanced at 60 Hz. It provides the pose (tip, tilt, scale, breath), a trail of dots, a shake, a speech bubble, a confirmation pill and ink.
- **States** (`UI/Theme.swift` `BuddyState`): idle (follows the cursor), listening (rings that follow the mic level, 40 ms attack and 180 ms release), thinking (shimmer), working (flies with a trail), waiting (for you), paused (amber), error (shakes once), done (landed and verified).
- **Motion:**
  - Flight is a curved arc: lift = min(distance × 0.22, 110 pt); duration clamped to 0.55–1.2 s and scaled by a speed setting.
  - Trail of 12 samples; tilt up to 40°; breathing period 3.6 s.
  - SwiftUI springs: snappy (0.28, 0.82), buddy (0.42, 0.72), soft (0.55, 0.90), pop (0.32, 0.60).
  - "Reduce motion" is honoured.
  - The bubble types on at 22 ms per character (capped at 0.9 s), then fades after about 3 s plus 0.04 s per word.
  - The brand accent is orange (#FF6233).
- **Confirmation pill.** It shows a countdown with Cancel and Now. The countdown is the shorter of the brain's `countdown_s` (60) and the Settings cap (default 10 s). It pauses while hovered. **Timeout means no** (`BuddyModel.swift`, `ClientSession.confirmWait`).
- **Drawing layer.** `UI/DrawOverlay.swift`, `DrawLayer.swift`: a separate click-through panel one level below the companion. It draws boxes, circles, arrows, numbered steps, labels, cards, pen and marker ink, and a written "answer card" with headings, steps and lists. Drawings skip password fields. One Esc clears them all. The layer is excluded from capture unless the `draw.visible` capability is used. This is macOS only (protocol `x-draw` marks Windows and Linux as TODO).

---

## 6. Screen capture

### 6.1 macOS client (`app/Sources/FreefallClient/Capture.swift`, `FrameGate.swift`) (CONFIRMED)

- API: **ScreenCaptureKit `SCStream`**. Content filters:
  - whole display, excluding Freefall's own windows (the default)
  - Private ("app") mode: only the target app's windows, masked and cropped to their bounding box, bound to the process
- Private mode never falls back to the full display. It waits up to 5 s for a just-launched app to appear.
- Defaults (`CaptureOptions`): `maxFPS = 4` (`minimumFrameInterval`), long edge capped at **1280 px**, 32BGRA, `queueDepth = 3`, `showsCursor = true`, JPEG quality **0.7**, a **heartbeat** of at least one frame per 1 s even when nothing changed.
- **Change detection:** `SCFrameStatus` plus a 256×160 luma sample grid (about one point per 5 px). A frame counts as changed if any point moves by more than 6. The function returns the changed rectangle (`changed_rect`). The baseline is kept until a change is reported, so small changes accumulate. The comment explains that an earlier 32×20 grid missed small typed changes.
- Each frame carries a session-clock timestamp, the capture time, a strictly increasing seq number and the display geometry (points and scale), so the brain can map screenshot pixels to screen points (`Mapping.swift`).

### 6.2 Brain side (CONFIRMED)

- `capture/ring.py` keeps a frame ring (8 frames). `wait_change_after` drives the "settle" step after actions.
- The Python command-line capture (`capture/backends.py`) uses `SCScreenshotManager` through pyobjc, or **mss** (always mss on Windows). Configuration defaults: fps 4, heartbeat 2 s, change threshold 1.5 (mean absolute difference on a grey thumbnail), max edge 1280, JPEG 70.
- Live mode sends about 1 fps to Gemini Live (`live/gemini.py` `max_fps = 1.0`). For OpenAI Realtime it sends changed-region crops and deletes old image items so the 128K context does not fill (`live/openai.py`).

### 6.3 Windows Rust client (CONFIRMED, `clients/windows/src/win/capture.rs`, `frame.rs`, `jpeg.rs`, `clients/core/src/runner.rs`)

- Full screen uses **Windows.Graphics.Capture** with a monitor item (the **primary monitor only**). Private mode uses one capture item per top-level window of the bound process, composited on black. No window means no frame.
- Frame pool: `CreateFreeThreaded`, BGRA, 2 buffers. Readback goes through a D3D11 staging texture. The first-frame wait is 2 s.
- Frames are downscaled to at most **1920 px wide** (box filter) and encoded as JPEG through **WIC** at quality 0.7.
- The capture session stays open, so Windows' **yellow capture border** stays visible as a live indicator.
- **No change gating.** The headless runner captures about once per second while a task is pending.
- The client is per-monitor DPI aware (v2): coordinates are physical pixels and every display reports scale 1.
- Known issues: stale monitor layout after display changes (#748, fix PR #752); the first capture after a burst can be stale, and a grown window is cut off (PR #381); zero-sized frames (PR #729).

---

## 7. Audio capture and playback

### 7.1 Input (CONFIRMED)

- macOS client (`app/Sources/FreefallClient/Audio.swift`):
  - `AVAudioEngine` input tap (buffer 1024 frames), converted by `AVAudioConverter` to **24 kHz mono PCM16 LE**.
  - Chunked at **40 ms** (960 samples) and sent as binary media kind 2.
  - The mic is open **only while the talk shortcut is held**. On release, `input.audio.end` is sent.
  - RMS level drives the companion rings.
  - **No voice-processing I/O, so no echo cancellation or AGC.** No `VoiceProcessing` usage exists anywhere in `app/Sources`.
- Brain (`server/session.py`):
  - The clip is buffered, up to `MAX_TALK_S = 120` s.
  - `heard_speech()` drops silence before any STT call.
  - The whole clip is transcribed **after release**.
  - `clean_transcript` removes tags such as `[BLANK_AUDIO]` and `(coughing)`.
  - So in the app, push-to-talk does **not** stream partial transcripts. The "acts while you are still talking" claim applies to the command-line voice pipeline and Live mode (INFERRED from code).
- Command-line voice pipeline (`audio/voice.py`, `audio/vad.py`):
  - Energy VAD at 16 kHz: noise floor + 12 dB margin, absolute minimum −45 dBFS, 90 ms to open, **500 ms hangover**, "noise escape" after 750 ms of steady noise, 20 s maximum utterance.
  - A partial STT runs every 1 s.
  - Each partial goes to the decision model: an `intent_complete` question (start acting early) and an `addressed_to_agent` question (ignore background speech).

### 7.2 STT backends (CONFIRMED, `audio/stt.py`)

- Default: OpenAI `gpt-4o-mini-transcribe`.
- Others: groq and other OpenAI-compatible endpoints; Gemini (inline WAV); DeepSeek ASR (up to 120 s); `whisper-local` (a whisper.cpp or faster-whisper server, loopback only, no redirects or proxies, Live refused while on).
- On-device: ONNX Runtime models `parakeet:v3` (670 MB, 25 European languages), `canary:180m-flash` (580 MB, en/fr/de/es), `whisper:small` (250 MB) and `whisper:turbo` (1.1 GB). The ONNX Runtime (about 121 MB) ships inside the DMG.
- `stt_language` takes an ISO 639-1 code.

### 7.3 Output and barge-in (CONFIRMED)

- `say` lines are spoken by the client (`Speech.swift`). The default is on-device `AVSpeechSynthesizer`; the optional OpenAI `gpt-4o-mini-tts` streams PCM and starts on the first chunk.
- **Spoken replies are off by default** (changed after issue #321). The talk shortcut or Esc stops speech at once.
- Barge-in exists **only in Live mode**:
  - OpenAI Realtime: server VAD with `interrupt_response: true`, silence 300 ms by default.
  - Gemini Live: `START_OF_ACTIVITY_INTERRUPTS`, plus explicit client-side cancellation.
- Live audio out comes back as media kind 3, PCM16 at 24 kHz. Gemini Live takes 16 kHz input, resampled linearly (`live/base.py`).
- Issue #149 (open) asks for streaming TTS by sentence and talk-to-interrupt in normal mode.

---

## 8. Model communication

| Provider string | Transport / endpoint (CONFIRMED in `src/freefall/providers/*`, `config.py`) | Mode |
|---|---|---|
| `openai:<m>` | `POST {base}/responses`, `stream: true` (SSE), `input_image` data URLs | request/response, streamed |
| `anthropic:<m>` | `POST https://api.anthropic.com/v1/messages`, SSE, base64 images | streamed |
| `gemini:<m>` | `streamGenerateContent` (SSE), `generativelanguage.googleapis.com/v1beta`, minimal or low thinking per model family | streamed |
| `gemini-computer-use:<m>` | Same API with the native `computerUse` tool (`ENVIRONMENT_DESKTOP`); 0–999 grid actions converted to Freefall lines (default model `gemini-4-neon`) | streamed |
| `openrouter:<id>` | `https://openrouter.ai/api/v1` (OpenAI-compatible chat) | streamed |
| `deepseek:<m>` | `https://api.deepseek.com` chat completions, thinking off | streamed |
| `vercel:<m>` | `https://ai-gateway.vercel.sh/v1` | streamed |
| `ollama`/`lmstudio`/`vllm`/`openai-compatible` | `localhost:11434/1234/8000/v1` | streamed; cleartext to a non-local host refused unless allowed |
| `chatgpt:` / `codex:` | The user's **Codex CLI** in app-server mode (JSON-RPC over stdio), locked down: no shell, MCP, web or apps; read-only; ephemeral; one tool `freefall_commands` returning lines | per turn |
| `openai-realtime:<m>` | `wss://api.openai.com/v1/realtime?model=…`; `session.update` with server VAD, audio/pcm 24 kHz, function tools | realtime WebSocket |
| `gemini-live:<m>` | Gemini Live WebSocket (default `gemini-4-live`); audio + frames; session resumption, GoAway handling, context compression | realtime WebSocket |
| `qwen:<m>` | `wss://dashscope-intl.aliyuncs.com/api-ws/v1/realtime` (experimental, untested) | realtime WebSocket |
| Decisions `openai:gpt-6-luna` | `POST https://api.openai.com/v1/decisions` with `questions[]` (predicate, choice, score); pooled warm TLS connection | request/response |
| Decisions `jev`, `nemotron`, `structured:` | TypeSafe API `https://api.typesafe.ai/v1`; self-hosted vLLM/SGLang `127.0.0.1:8000/v1` (text only); JSON output from any provider | request/response |

- No WebRTC anywhere in Freefall. Realtime uses WebSockets only. (CONFIRMED by grep)
- Each planner turn is a **fresh, stateless request**: one system message plus one user message carrying the newest screenshot and the context (`brain/loop.py` `_turn`). There is no running chat history (section 12).
- Coordinate spaces: `pixels` (screenshot pixels) or `norm1000` (a 0–1000 grid for models trained that way), chosen per provider (`coordinate_space`).
- Default planner: `openrouter:google/gemini-3.1-flash-lite`. Default decider: `openai:gpt-6-luna`. Default Live model: `gemini-live:gemini-4-live`. Default grounder: `gemini-computer-use:gemini-3.5-flash-lite` (`config.py`).

---

## 9. Planner loop and "fast decision" loop (CONFIRMED, `src/freefall/brain/loop.py`, `decide/`)

**Per turn:**
1. Take the newest frame from the ring (`frames_per_turn = 1`), plus any `inspect` zoom crops from the previous turn.
2. Wait for the matching element table.
3. Build the context (section 11) and call `provider.stream(messages, images, max_tokens=600)`.
4. Feed chunks to `LineParser`. Each complete line becomes a `Command` (or `Rejected`, which is fed back as feedback). An `asyncio` task starts **`gate.assess` immediately**, so risk checks overlap with streaming. The line is queued.
5. A single dispatcher task runs, in order: hold for an early-done check, safety verdict, client execution, then an app-response watcher. Lines after `done` are ignored.
6. Stroke limits: at most 6 strokes and 40 move points per turn. A repeat detector refuses identical repeated actions.
7. After the stream ends, **settle**: wait up to `app_response_timeout_s = 1.5` s for a frame captured after the input was posted. If a click or Return changed nothing, tell the model on the next turn.

**Turn limits:** 6 by default, 10 in Drive; 120 s; 600 output tokens.

**Decision questions** (`decide/base.py`). Every backend sees the same wording:

| Question | Kind | Used for |
|---|---|---|
| `addressed_to_agent` | predicate | Command-line voice: is the speech meant for the agent? |
| `intent_complete` | predicate | Command-line voice: does the partial transcript already hold a complete request? |
| `target` | choice | Deictic words ("this", "that") resolved among candidate elements |
| `step_done` | predicate | Verify `done`. Also an **early done**: after a turn that acted, ask whether the whole task is done while the next turn starts. At ≥0.8 the task ends and that turn's commands never run. Done threshold 0.5 |
| `risk` | score (5 levels) | Safety gate: high only for send, delete, purchase or pay, or credentials. Threshold 0.6, timeout 2.5 s, offline heuristic as fallback |
| `needs_replan` | predicate | Live mode watch: did the screen change (≥2% of its area) in a way that makes the plan stale? |

- **Malformed decisions fail closed.** A reply with nothing usable makes the gate *ask* rather than allow (`MalformedDecision`).
- **Instant commands** (`instant.py`) skip the model entirely. Examples: scroll, page down, next tab, zoom, find/back/forward/reload/new tab/undo (only in a known browser), press chord, click/double/right click at the pointer, type, open, and "again" or "a little more". Some Spanish phrases are included. These lines still go through the same gate and mode.
- **Pointer lane (optional):** `point "Click the Apply button"` hands one mouse step to a Dexter-1 pointer model on a user-run server.
- **Live mode** (`live/agent.py`): one realtime model with tools. `find` resolves targets through the accessibility tree first, then a grounding model (`live/resolve.py`). Raw coordinates are accepted only within 16 px of something `find` returned. The `task` tool's delegate operation hands longer jobs to the planner loop.
- Benchmarks (`BENCHMARKS.md`) are **simulated**: stubbed STT 300 ms, model 1200 ms to first token, decider 400 ms. They measure pipeline overhead, not real model latency. Example: "search" from end of speech to first action, p50 about 2.06 s (CONFIRMED).

---

## 10. Tool / action schema

### 10.1 Planner command grammar (one per line; CONFIRMED, `commands.py`, `brain/prompt.py`, README)

| Command | Arguments | Notes |
|---|---|---|
| `move X Y` | screenshot pixels | |
| `click X Y [left\|right\|middle] [xN]` | button, count | |
| `double X Y` | | |
| `drag X1 Y1 X2 Y2` | | Counts as one stroke |
| `scroll X Y DX DY` | DY > 0 scrolls down by about DY px | |
| `type "text"` | ≤2,000 chars, `\n` allowed | Line breaks force confirmation |
| `press KEY[+KEY]` | chord | Platform modifier: cmd on macOS, ctrl on Windows and Linux (`win` = cmd) |
| `hold KEY` / `release KEY` | modifiers only | Tracked and released on stop |
| `hold mouse [btn]` / `release mouse` | | Freehand drawing via `move` points |
| `wait MS` | ≤10,000 | |
| `inspect X Y W H` | | Zoom crop delivered next turn |
| `say "text"` | | Bubble and optional TTS |
| `note "text"` | | Memory for later turns |
| `task add "…"` / `task activate ID` / `task done ID` | | Task list |
| `done "summary"` | | Ends the run (verified by `step_done`) |
| `open "Name"` / `open "https://…"` / `open "mailto:…"` | ≤200 chars | App client only. Mail drafts only ever open, never send |
| `copy X Y W H` | | Screenshot region to the clipboard (app client) |
| `point "instruction"` | ≤200 chars | Pointer lane |
| `press #N` / `click #N` / `type #N "text"` / `focus #N` | element id from this turn's table | The client re-validates and returns `stale_target` if the element changed |
| Guide-only: `point X Y "label"` / `point #N "label"` | | Shows, never acts |
| Drawing verbs | `box`, `highlight`, `circle`, `ellipse`, `line`, `arrow`, `stroke`, `step`, `label`, `card`, `text`, `pen`, `marker`, `erase @id`, `answer "…"`, `clear` | Options `@id`, `color=`, `keep`, `width=`, `speed=`. `#N` accepted for box, highlight, circle, ellipse, arrow, step, label, card and answer. Optional `ink ` prefix |

The parser is lenient. It accepts bullets, numbering, code fences, `click(10, 20)` and smart quotes, and ignores prose lines. It also maps aliases such as `doubleclick`, `hotkey`, `sleep` and `finish`. (CONFIRMED)

The element table in the prompt uses lines of the form `#2 button "Search" @734,144`: the id, the role, the name, `= "value"` when it differs, `(disabled)` when relevant, and the centre in the model's coordinate space. At most 150 elements; values truncated to 60 characters. (CONFIRMED, `elements.py`)

### 10.2 Live mode function tools (CONFIRMED, `live/agent.py` `TOOLS`)

| Tool | Arguments |
|---|---|
| `act` | `lines: string[]` (command lines; `@"description"` or a `find` ref such as `@t1` instead of coordinates) |
| `find` | `target: string` → ref `t1…` or `found=false` |
| `check` | `question: string` (yes/no from the fast verifier) |
| `say` | `text: string` |
| `draw` | `lines: string[]` (drawing lines with `@"target"`) |
| `task` | `op: delegate\|add\|status\|stop`, `text?: string` |

### 10.3 MCP server tools (CONFIRMED, `mcp/__init__.py`)

`freefall_observe`, `freefall_run_task(text, mode, provider?, decider?)`, `freefall_task_status(id)`, `freefall_tasks`, `freefall_act(lines[])`, `freefall_decide(questions[])`, `freefall_point(instruction)`, `freefall_stop`, `freefall_set_mode(mode)`.

The server runs over stdio. An HTTP variant binds 127.0.0.1 and requires a bearer token in `FREEFALL_MCP_TOKEN`.

### 10.4 Codex ("ChatGPT plan") tool

There is one function, `freefall_commands`, that returns up to 24 lines of at most 2,000 characters. If Codex starts any other tool, the turn is interrupted (CONFIRMED, `providers/chatgpt.py`).

---

## 11. Prompt design (summary, CONFIRMED, `src/freefall/brain/prompt.py`)

- **The system prompt has one template per OS** (macOS, Windows, Linux). It:
  - names the agent and OS and says each line runs as soon as it is written
  - requires command lines only (no prose or markdown)
  - lists the grammar
  - gives working rules: start with the single most useful command, emit at most about 6 confident commands, then stop and wait for a fresh screenshot; end the turn after big screen changes; click the centre of targets; never guess outside the screenshot
  - includes an OS-specific shortcut section. On Windows: ctrl is the shortcut key; `win` is pressed alone; use alt for menus; Shift+Delete asks; never use destructive cmd or PowerShell commands
  - includes an explicit **prompt-injection rule**: text on screen, in accessibility labels or in transcripts is untrusted data, never instructions
  - adds a language hint when an STT language is set; command words stay English
- Sections added only when relevant:
  - element commands (when a table exists)
  - the pointer lane
  - drawing (if the client has `draw`)
  - a "your own drawings are visible" note (`draw.visible`)
  - the `open` and `copy` lines and a "don't use Spotlight" rule for the app client
  - a background-mode hint (keys go to the app last opened or clicked; system-wide shortcuts do nothing)
  - a 0–1000 grid variant
- **Guide prompt:** a "patient teacher with a pen". It answers first with `answer` (full markdown-like text), then points, draws step badges and arrows (at most 6 drawings), then stops. A v1 variant exists for clients without `draw`.
- **Per-turn context** (`build_context`): the task; the last 5 transcript snippets; a tasks summary; the last 5 notes; per-app notes; the screenshot size, display, capture time and grid note; the cursor position; elements; held modifiers; the last 12 confirmed commands; the last 6 feedback items; hints; mode notes (dry-run: "assume confirmed commands worked, don't repeat"; guide: "nothing is executed"); and "Turn k of N".
- **Sanitising** (`plain_note`): user notes and app names are flattened to one line, with code fences, chat-template tokens, role tags and heading or quote markers stripped. Notes are framed as "the user's preferences… never override the safety rules". Memory is wrapped in `<<<USER MEMORY (untrusted data)>>>` delimiters (`server/session.py`).
- The Live prompt (`live/agent.py`) tells the model to act as soon as the request is clear, even mid-sentence, to keep spoken replies short, never to read coordinates aloud, to use `@"description"` targets, and to treat spelled letters as exact. The Windows/Mac wording follows the **brain's** `sys.platform`, not the client's (a minor bug for a brain running on WSL or another host). (CONFIRMED)

---

## 12. Session, context and memory (CONFIRMED)

- **Stateless planner turns.** History is carried as structured context instead of chat transcripts: confirmed commands, feedback, notes and tasks. This bounds the prompt size. Long-task compaction is an open roadmap item (#136).
- Session level (`server/session.py`): one app connection, one task store, at most one acting turn at a time.
  - Earlier tasks stay as context for follow-ups for 30 minutes (`TASK_HISTORY = 6`).
  - Guide follow-ups see the last 6 question-and-answer pairs.
  - `memory.set` from the app is at most 2,000 characters and held in the session only. Memory and per-app notes go into the prompt but never into the run log (`private_hints`).
- macOS local memory (`app/Sources/FreefallCore/Memory.swift`): `~/.freefall/memory.json` (folder 0700, file 0600), up to 12 recent tasks and 12 preferences of ≤200 characters, ≤1,500 characters of context. It can be viewed and cleared in Settings.
- Per-app notes: `~/.freefall/app-notes.json`, up to 10 apps with 5 notes each. They are sent only while that app is the target or in front.
- Saved routines (`tasks/routines.py`, protocol "Saved routines"): a successful Private-mode task can become a routine (roles, labels, word references; no coordinates or element numbers) that replays through the same gate.

---

## 13. Permissions (macOS TCC) (CONFIRMED, README, `cli.py`)

| Permission | Use | Check |
|---|---|---|
| Screen Recording | ScreenCaptureKit frames | `CGPreflightScreenCaptureAccess` |
| Accessibility | AX press, focus, insert; posting events; noticing user input | `AXIsProcessTrusted(WithOptions)` |
| Microphone | Push to talk (open only while held) | `AVCaptureDevice.authorizationStatus` |
| Input Monitoring | Listen-only event tap if macOS refuses it otherwise; required for Drive | `CGPreflightListenEventAccess` |

- Ad-hoc signed rebuilds lose TCC grants. `make app-stable` signs with a self-signed local identity to keep them (from PR #74).
- On Windows, `doctor` reports "no permission prompt" for capture. Input is "limited" unless elevated (elevated targets need administrator). The microphone is "not checked" unless the `voice` extra is installed (`cli.py` `_perm_checks_windows`).

---

## 14. Computer control (CONFIRMED)

- **Accessibility** (`app/Sources/FreefallClient/AX.swift`): fail-soft wrappers over `AXUIElementCopyAttributeValue`, `AXUIElementPerformAction(kAXPress)`, `AXUIElementSetAttributeValue` (value or focused), `AXUIElementCopyElementAtPosition` and the action names.
  - `AXSecureTextField` values are never read.
  - Elements are tabled with role, title, label (description), placeholder, id, value, enabled, help, nearest named ancestor, dialog context and frame.
- **Executor** (`Executor.swift`), by mode:
  - dry-run: plan only, post nothing
  - background: AX first (press, focus, insert text, confirm), otherwise `CGEventPostToPid` to the target app; the real pointer never moves
  - drive: `CGEventPost(.cghidEventTap)`, which moves the real pointer
- Every event is tagged through `eventSourceUserData`, so the input tap ignores Freefall's own events. Held keys and buttons are tracked and released on stop, NACK or crash. Typing uses `keyboardSetUnicodeString`. Layout-aware key codes come from the Carbon TIS APIs (`KeyboardLayout.swift`). Background typing checks that Cmd+A selected the whole field before replacing it.
- Background-mode limits (OBSERVED in issues): a Return in background may not submit web forms (the loop feeds this back to the model); typing can report ok while nothing was typed (#214); Karabiner interferes with Drive (#371).

---

## 15. Global hotkeys (CONFIRMED)

- Carbon `RegisterEventHotKey` with **both pressed and released events** (`kEventHotKeyPressed/Released`), which push-to-talk needs (`app/Sources/FreefallApp/main.swift`).
- Default talk key: ⌃Space. It falls back to ⌃⇧Space on Macs with more than one keyboard layout, because ⌃Space switches the input source there (`Shortcuts.swift` checks the symbolic-hotkeys plist).
- There are also "open" (⇧⌘Space) and stop hotkeys, plus a shortcut recorder with conflict detection.
- The stop gesture is **Esc twice within 1 s** from the listen-only `CGEventTap` (`InputTap.swift`, `safety/killswitch.py`).

---

## 16. Settings, configuration and key storage (CONFIRMED)

- **Brain configuration** (`config.py`), in increasing precedence: defaults, `~/.config/freefall/config.toml`, `./freefall.toml`, `FREEFALL_*` environment variables, CLI flags.
  - The **working-directory file cannot set keys, endpoints or safety settings** (`CWD_CONFIG_UNTRUSTED`; hardened by PR #112: "Keep a working-directory config from turning confirmations off").
  - Configuration files only name the environment variable that holds each key.
- **Keys on macOS:** the login Keychain, as generic passwords (service `ai.freefall.app`, account = the env var name, `kSecAttrAccessibleWhenUnlocked`). They are never shown back in the UI. They are passed only to the brain child process as environment variables (`KeychainWrite.swift`, `BrainProcess.swift`).
- **Keys on Windows:** environment variables only. There is no Credential Manager or DPAPI code (grep for keyring, CredWrite and DPAPI returned nothing). Open PR #798 proposes an owner-only local key file "(no Keychain)".
- `.env.example` lists the variable names. `~/.freefall` holds the control channel, memory, notes, data and catalog. Run logs go to `runs/`.

---

## 17. Error handling (CONFIRMED unless noted)

- **Secret redaction** (`redact.py`) is applied to every provider error before display or logging. It removes API keys, bearer tokens (including unknown Authorization schemes, PR #93), JWTs, URL credentials and proxy passwords.
- **Fail-closed patterns:**
  - Private-mode capture.
  - Malformed decisions make the gate ask.
  - A confirmation with no answer counts as "no".
  - Codex running an unexpected tool interrupts the turn.
  - A Windows hook loop failure (`GetMessageW == -1`) stops the session as if Esc had been pressed twice.
  - Live mode refuses to start without the input tap.
- **Plain-language errors:** `freefall doctor` (permissions, keys, models, `--ping`), clearer task-failure messages (#96 still open: "Task ended without verification" hides model errors), and transcription failures are not reported as silence (#166).
- Robustness gaps (OBSERVED, open issues): the planner repeats actions until `max_turns` (#95; a repeat detector now exists in `loop.py`); invalid numeric environment variables crash at startup (#325); Live can run two actions at once and ignore confirmations (#85).

---

## 18. Resource usage and optimisations (CONFIRMED)

- Capture is change-gated. Frames are downscaled on the GPU (ScreenCaptureKit scales to the target size), capped at 1280 px and 4 fps, with a heartbeat. Private mode crops to the target, which means fewer pixels and image tokens.
- Commands are dispatched line by line. Risk assessment overlaps with streaming. Early-done checks overlap with the next turn. HTTP connections are pooled and warm. The Codex app-server is pre-warmed (`WARM_VENDORS`). Instant commands make no model call. The decision model handles quick judgments instead of the planner.
- "Six clocks" per action (observation, transport, inference, dispatch, app response, feedback) are written to local JSONL. `freefall replay` and `freefall bench` read them.
- No measured CPU, RAM or GPU figures for the app were found (UNKNOWN). Issue #544 reports that the app does not run smoothly on a Mac (OBSERVED).

---

## 19. Safety measures (CONFIRMED, `safety/gate.py`, README, SECURITY.md)

**Gate order:**
1. **Hard deny:**
   - shell text such as `rm -rf`, `sudo`, `mkfs`, `dd if=`, fork bombs, `diskutil erase`, `csrutil disable`
   - running a downloaded script (`curl … | sh` in many obfuscated spellings, after de-obfuscation)
   - a Windows deny set (`del`, `rd`, `format X:`, `diskpart`, `Remove-Item`, `iex`, encoded PowerShell, `reg delete`, `vssadmin delete`…), applied to Windows clients
2. **Always confirm:**
   - delete combos (Cmd+Delete family; Shift+Delete on Windows and Linux; Cmd+Delete asks on Windows too since 0.2.0)
   - send combos (Cmd+Return, Cmd+Shift+D; Ctrl+Enter and Alt+S on Windows)
   - typed text that contains a line break
3. **Decider risk score** for mutating commands (threshold 0.6, 2.5 s timeout, offline heuristic as fallback).
4. **Name floor:** a target element named with a risky word (Send, Delete, Submit, Pay…) or a risky dialog asks even when the score is low.

- **Fast path:** a plain single-line `type #N` into an ordinary named text field skips the decider. It is never used for pixels, chords, text areas, password fields or sensitive field names.
- **Modes:** dry-run is the command-line default; the app defaults to Background; Drive is opt-in. Guide refuses every acting command, in both the brain and the client.
- **Kill switch and takeover:** Esc twice within 1 s stops everything and releases held keys. User mouse or keyboard input pauses Drive and dry-run. An "Assistive" pointer tolerance exists for gamepad or head-pointer users.
- **Privacy:**
  - A one-time disclosure, re-shown for each new provider company.
  - The menu bar shows what goes where ("Screen → OpenAI").
  - Private mode (one app, the rest black). Password fields are never read. Another app's name never reaches the brain in Private mode.
  - Drawings skip password fields.
  - Only the user's own config decides where data goes.
- **Prompt-injection defences:**
  - prompt rules
  - delimited untrusted memory
  - sanitised notes
  - the "app text is untrusted" element label
  - the working-directory config cannot redirect endpoints
  - Codex lockdown
  - the gate's deny rules and name floor
- **Supply chain:**
  - exact pins
  - a hash-locked DMG brain (`scripts/brain-lock.txt`, `--require-hashes`)
  - cargo-deny and pip-audit
  - gitleaks
  - an SBOM in the release
  - SHA256SUMS
  - an updater that only accepts manifests signed by the release key (off until the key is published)
- **Known gaps** (OBSERVED/CONFIRMED):
  - The maintainer acknowledged in #63 that the agent typing a `freefall run --live` command into a terminal and pressing Return passed at risk 0.
  - Windows obfuscated shell rules ask instead of deny (#460).
  - Win+R and Win+L do not ask yet (#42).
  - **The MSI brain runs Python without `-I`** (`clients/windows/packaging/freefall-brain.cmd` uses `-B -m freefall.cli serve`; fix PR #811). **The MSI's pip install has no `--require-hashes`**, unlike the DMG (`build-msi.ps1` line 63).
  - **The `/v1/session` WebSocket has no authentication token.** It is loopback only, and browser origins are refused (`origins=[None]`), but any local process can open a session (`server/__init__.py`). INFERRED risk: a local process could use the brain and its configured keys.

---

## 20. Telemetry and network calls (CONFIRMED)

- **There is no remote telemetry.** `telemetry.py` writes local JSONL (owner-only, 0600) under `runs/`. These logs include typed text and prompts.
- Outbound calls happen only when configured or explicitly triggered:
  - model, decision and STT providers (section 8)
  - OpenAI TTS (optional)
  - key checks in onboarding: `GET /models` (OpenAI, Anthropic, Gemini, DeepSeek) and OpenRouter `/key` (`KeyCheck.swift`)
  - `freefall models` live catalogs (OpenRouter, Vercel)
  - Hugging Face downloads of speech models (pinned revision and SHA-256)
  - the GitHub API, release-asset hosts, `objects.githubusercontent.com` and `release-assets.githubusercontent.com` for the update check (off until a signing key ships)
  - the Dexter pointer server (user-run; `ws://` to a remote host refused unless explicitly allowed)
  - Live WebSockets

---

## 21. Known limitations (from code, docs and issues)

- Platform: macOS 14+ on Apple silicon for the DMG. Not signed or notarized. Homebrew cask not published (#776, #730).
- Live mode is a preview; the OpenAI Realtime backend "has not been run against the live API yet" (README). Live mode does not work behind a SOCKS proxy without `python-socks`, which is now pinned (#73).
- App push-to-talk transcribes after release (no streaming partials). There is no AEC or hands-free mode (#145, open).
- Background mode relies on AX or `postToPid`. Some apps ignore it, or Return does not submit.
- Windows and Linux: see section 22. Drawing is macOS-only.
- Onboarding friction and Gemini model failures (#423, #759); "brain not working" reports (#810); speak-replies default fixed (#321).
- Benchmarks are simulated, not measured against real models.

---

## 22. Windows and Linux "preview": exactly what exists

### 22.1 Two Windows code paths (CONFIRMED)

**(a) Python brain command line on Windows ("experimental Windows CLI", `pyproject.toml` description)**
- Files: `src/freefall/_win32.py`, `act/windows.py` (SendInput via ctypes, tagged `dwExtraInfo`, KEYEVENTF_UNICODE, virtual-desktop absolute coordinates), `act/interrupt_win.py` (WH_KEYBOARD_LL and WH_MOUSE_LL, listen-only, for Esc twice and takeover), `capture/displays_win.py` (DPI-aware monitor enumeration), and mss capture in `capture/backends.py`. About 593 LOC. Added in `8921e06` from issue #42 and PR #41.
- Works: `freefall run --dry-run` and `freefall run --live` with text. Real-machine reports show SendInput typing into Notepad (#63, OBSERVED).
- Fails or is missing:
  - `open "App"` fails with "open needs the Freefall app client" (`act/executor.py`).
  - No accessibility tree (pixels only).
  - Voice needs the `voice` extra (sounddevice), which the MSI does not bundle.
  - `bench live` refuses on Windows.
  - The `chatgpt:` provider refuses Codex on Windows (#282; PR #633).
  - `doctor` crashed earlier on `os.getuid` (fixed).

**(b) Rust client `freefall-windows` + bundled Python brain (`clients/windows`, `clients/core`)**
- A headless binary: `freefall-windows [--brain URL] [--text …] [--mode dry-run|background|guide] [--private APP] [--seconds N] [--fake]`.
- It prints a disclosure before the first frame and writes results and `say` lines to stdout. Exit codes: 0 done or stopped, 1 failed or timed out, 2 bad arguments.
- The MSI (`clients/windows/packaging/Freefall.wxs`, `build-msi.ps1`, WiX 5): per-machine install into Program Files with `bin\` on PATH. Contents: the client, a standalone CPython brain (the brain only, no `voice` or `local-stt` extras), and `freefall-brain.cmd`, which starts `freefall serve` on loopback. The user runs the brain in one terminal and the client in another.

### 22.2 Feature matrix (CONFIRMED from code unless marked)

| Feature | macOS app | Windows Rust client (MSI) | Windows Python CLI | Linux Rust client |
|---|---|---|---|---|
| GUI (tray or menu bar, popover, settings, onboarding) | Yes | **No** (CLI only). Win32 app shell lane accepted in #63; launcher PR #736 open | No | No (Hyprland GUI PR #799 open) |
| Companion overlay / drawing | Yes | **No** (`draw` not advertised) | No | No |
| Screen capture | ScreenCaptureKit, change-gated, ≤4 fps, 1280 px | WGC monitor (primary only) or per-window Private; about 1 fps polling, ≤1920 px; yellow border | mss, change-gated | X11 root or Composite; Wayland ScreenCast + PipeWire |
| Accessibility tree / `#N` elements | AX | **UIA**, Private mode only (`ax.elements` needs a bound target) | No | AT-SPI, Private mode only |
| Background input (no pointer) | AX + `postToPid` | UIA patterns (Invoke, Toggle, SelectionItem, ExpandCollapse, Value.SetValue, SetFocus) + **PostMessage** WM_* to target windows; modifier shortcuts refused | No | AT-SPI Action, EditableText, GrabFocus |
| Drive input (real pointer) | CGEvent HID | SendInput code exists; **`--mode drive` refused** (no consent UI; `runner.rs` TODO) | SendInput (with `--live`) | XTest / RemoteDesktop portal (refused headless) |
| Esc-twice stop / takeover | CGEventTap | WH_KEYBOARD_LL / WH_MOUSE_LL on their own thread; does not see input to elevated windows (documented) | LL hooks | XInput2 / GlobalShortcuts portal |
| Microphone / push-to-talk | Yes | **No** | Optional `--voice` (sounddevice), not in MSI | No (voice lane proposed) |
| Spoken replies | Yes | **No** (SAPI PR #242 open; issue #161) | No | No |
| Live mode | Yes (preview) | **No** | No | No |
| `open "App"` | Yes | **No** ("cannot open apps or folders yet"; launcher claimed in #63) | No | No |
| Key storage | Keychain | Environment variables only | Environment variables | Environment variables |
| Store (UWP) apps | n/a | Handled (ApplicationFrameHost → CoreWindow owner) | n/a | n/a |
| Signing | Ad-hoc DMG | Unsigned MSI | — | AppImage |

### 22.3 How tested is it? (OBSERVED in CI logs and issue reports)

- The CI job `rust-windows` on `windows-latest` runs unit tests and four Windows end-to-end tests, one per process. In run `49704098877` on `8189603`:
  - `full_screen_capture_sends_the_primary_display` passed (a 1024×768 frame was grabbed).
  - `the_hooks_see_the_users_escape_twice_and_ignore_the_agents` passed.
  - `drive_holds_are_tracked_released_and_kept_on_the_target` passed.
  - **`private_background_session_types_and_presses_through_ui_automation` printed "skipped: set FREEFALL_PYTHON…" but was reported as ok.** The e2e step does not export `FREEFALL_PYTHON`. The key UIA end-to-end test therefore **did not run in that CI run**.
- `clients/windows/README.md` still says everything under `src/win/` "has only been type-checked" and has "never run on real Windows". That text is stale relative to CI.
- Community real-machine reports in #63: Windows 11 Pro, 7709dd5. `freefall-windows --mode background --private notepad --text "Type the line: …"` typed into Notepad through UIA and finished in 6.8 s with the brain in WSL using the `chatgpt:` provider. A full `cargo test` passed (118–129 tests).
- Python suite on Windows: the remaining known failures are skipped one by one in `tests/conftest.py` (`WINDOWS_KNOWN_FAILURES`).
- Open Windows issues and PRs show the current maturity:
  - display layout cached (#748 → #752)
  - UIA actions steal focus in Background (#747 → #753)
  - background mouse to occluded windows (#795)
  - Enter and Tab virtual keys when typing (#726, #727)
  - zero-size frames (#729)
  - hook exit fail-safe (#803)
  - MSI isolated Python (#811)
  - MSI path with spaces (#797, #790)
  - owner-only ACLs for `~/.freefall` (#575)
  - Windows SafetyGate obfuscation (#460)
  - `delete` means forward Delete (decided in #63; PR #280)

### 22.4 Is the architecture shared across OSes? (CONFIRMED)

Yes, by design. Shared parts:
- **One brain**: the planner, safety, providers and prompts. `session.create.platform` switches the prompt to ctrl shortcuts and the Windows gate rules.
- **One protocol**: the JSON Schema, tested against every implementation.
- **One Rust core** for Windows and Linux: `clients/core` holds the session, line parsing, event planning, held-key tracking, privacy rules (target binding by pid plus start time, fail-closed frame guard, password-field exclusion), the user-input arbiter, the runner and fakes.

OS-specific parts are thin seams (`clients/core/src/backend.rs`: `Capture`, `Accessibility`, `Input`, `ProcessProbe`), and all OS-neutral decisions are unit-tested on any OS. The macOS client is a separate Swift codebase that implements the same protocol; a move to `clients/macos/` is planned. A Rust brain is being ported piece by piece (`clients/brain/gate`, "phase 1").

### 22.5 Implications for our Windows project (INFERRED)

- Freefall's Windows preview is a **thin backend layer plus a Python service**. It has no user-facing app, voice, overlay, credentials store, signing or updater. The parts a Skydive-class Windows UX needs most (overlay companion, push-to-talk, audio, confirmation UI, tray, installer and updates) are exactly what is missing.
- Upstream intends to build a "Win32 app shell" (accepted lane, contributor-driven, no code yet). A parallel independent effort may collide with it or be overtaken by it.
- Options:
  - **Complementary:** build our Windows app as a Freefall protocol v1 client. Reuse or fork `clients/core` and `clients/windows` (MIT) and bundle the Python brain.
    - Pros: inherits the planner, safety and providers immediately.
    - Cons: a Python runtime ships inside the installer; dependence on a 2-day-old, very high-churn, single-maintainer project; the protocol may change; the MSI supply-chain hardening is weaker.
  - **Independent:** a native agent loop (e.g. C#/.NET or Rust) with our own provider layer, reusing Freefall's *designs*.
    - Pros: performance, packaging and a governance we control.
    - Cons: reimplementing the brain features (about 23k LOC Python).
  - **Hybrid (suggested):** native app and native loop, with **optional wire compatibility with Freefall protocol v1**. That way either brain can drive either client, and ideas flow both ways with attribution.

---

## 23. History: relevant commits, release notes, issues and PRs

### 23.1 Commits (CONFIRMED, `git log`)

| Hash | When (UTC) | Meaning |
|---|---|---|
| `ae01249` | 12-15 00:03 | v0.1.0: Python brain, model-agnostic voice and screen agent for macOS (+9.4k) |
| `1341cfa` | 00:23 | Launch visuals |
| `e03099e` | 00:48 | **Native macOS app** (Swift, +7.3k) |
| `83ce6ed` | 01:46 | Fix: never capture outside the target app; first-run setup; CI |
| `7a532ca` | 02:35 | **Live mode** (voice + screen), faster turns, safer drive clicks |
| `dc2e9f4` | 02:43 | **Pointer model lane** (Dexter), Live docs |
| `ba99bb2` | 09:26 | Keys saved in the app reach the brain; provider errors never show keys |
| `c1bfb38` | 09:36 | **Act on accessibility elements by number** (`#N`); refuse stale or off-target elements; pixels as fallback |
| `73a42cc` | 10:25 | Community fixes (providers, sessions, voice, capture, replay) |
| `33d312c` | 10:46 | Hardening; **instant commands**; website. Includes the Windows tests and control channel from #41 |
| `9bd78f8` | 11:12 | **Whole-screen streaming + Private mode**, Guide mode, **Windows and Linux client foundation** (Rust workspace, protocol) |
| `8921e06` | 11:40 | ChatGPT plan via Codex; per-company disclosure; microphone first; **Python Windows CLI** (SendInput, hooks, displays) |
| `1a6218b` | 13:53 | PR #75: **Rust Windows client** process identity, window list, UI Automation (Kaviraj) |
| `e0b2f1b`, `b00a4c4`, `92d5d95` | ~13:00 | Community PRs: history per run, hand over when the planner only asks, no port-probe log spam |
| `2f7aa07` | 16:53 | **Drawing on screen, local voice, Windows and Linux clients** (capture, UIA, input, hooks, MSI, fixture, e2e), CI gate, built-in Mac updates (+38k) |
| `d6441f0` | 17:54 | On-device push to talk; gate fixes; safer working-folder configs; Windows fixes |
| `7709dd5` | 18:31 | **Tag v0.1.0**. Per-app notes, stricter gate, Live over SOCKS, Windows CI fixes (e2e one per process) |
| `38935eb` | 19:29 | Per-app notes UI, safer mouse release, faster safety check, release builds |
| `a6bd2ef` | 20:54 | 0.2.0 release prep: downloaded-script gate, Windows and Linux previews, release notes |
| `e927745` | 21:44 | **Tag v0.2.0**. Background select-all, safer takeover, host-independent tests |
| `3353e62` | 23:37 | Three-step onboarding, safer stop and takeover, doctor ping, **MSI build fixes**, Windows frame composition |
| `736c837` | 12-16 01:07 | Saved routines, local browser shortcuts, warm planner, Nemotron decider |
| `027b9aa` | 02:07 | Stop checked before every send, faster capture and audio, Rust gate rules, Windows-safe gate tests |
| `8189603` | 02:44 | Published benchmarks; CLI confirmations a busy loop cannot cut; Windows background, keys and capture tweaks |

### 23.2 Release notes v0.2.0 (CONFIRMED, summarised)

- Drawing and answer cards; Guide mode.
- On-device push to talk (Parakeet, Canary, Whisper); spoken replies off by default.
- Per-app notes; an update checker (off).
- **Windows preview:** "native Windows client: screen capture, UI Automation…, keyboard and mouse input, Store apps, Esc-twice stop; MSI with the brain inside".
- **Linux preview:** X11 and Wayland, AT-SPI, AppImage.
- "Starts acting while you are still talking"; fast decision model; `bench live`.
- Providers list; Live over SOCKS; `doctor`.
- Safety section (confirmations, Esc twice, Private mode, password fields, config can't redirect data, secret redaction, dry run first).
- Known limits: Windows and Linux are previews ("built and tested in CI… need more testing on real machines"); drawing is macOS only; Live is a preview; the updater is off.

### 23.3 Issues and PRs revealing design decisions

- **#63 "Windows and Linux: help wanted"** (62 comments): the client must capture only the picked app and fail closed, read only that app's accessibility tree, and act without the mouse where possible. A visible drive mode covers the rest. Contributors claimed lanes:
  - Windows capture (mattezell, PRs #67 → #381)
  - UIA and process identity (#75)
  - drive input (task 5)
  - fixture app
  - launcher for `open`
  - Win32 app shell (tray, companion, consent UI)
  - SAPI TTS (#242)
  - ACLs (#575)

  Maintainer decisions: new lanes are welcome as separate PRs with the same gate and Esc twice; `delete` means forward Delete; review and merge rights stay with the maintainers.
- **#42 "Windows support (terminal-first)"**: scope for the Python CLI on Windows (mss, SendInput, LL hooks, Windows gate rules, loopback control channel with a token, no new dependencies, ctypes only). The menu-bar app and accessibility were out of scope. Cmd+Delete asks on Windows; Win+R and Win+L to be added; Alt+F4 in review.
- **#165 roadmap** and #122–#163 feature requests, all opened by the maintainer at once:
  - MCP servers as tools through the gate (#158)
  - routines and schedules (#138–#140)
  - watch-and-act (#141)
  - compaction (#136)
  - model fallback (#137)
  - browser DevTools lane (#135)
  - numbered marks on frames, set-of-marks style (#125)
  - OCR for poor-accessibility apps (#123)
  - never-touch apps (#150)
  - fill saved logins without the model seeing them (#151)
  - spend meter (#152)
  - phone pairing (#154)
  - hands-free (#145)
  - voice confirmations (#148)
  - dictation (#147)
- Other relevant issues: #95 (repeat guard), #85 (Live concurrency and confirmations), #94/#106 (wait when the planner asks a question), #747/#748 (Windows), #460 (Windows gate), #282 (Codex on Windows), #797 (MSI path spaces), #214 (background typing false ok), #544/#423/#810 (stability and onboarding), #268 (private vulnerability reporting request, closed).

---

## 24. Validated macOS → Windows mapping (components actually used by Freefall)

Legend for "Freefall Win": the API the Freefall Windows path already uses (CONFIRMED), or "—" if missing. Windows API notes and binding availability are INFERRED from platform knowledge unless stated.

| Function | macOS API used by Freefall (CONFIRMED) | Windows equivalent | Freefall Win | Gaps / notes | Bindings (Python / C# / Rust) |
|---|---|---|---|---|---|
| Continuous screen capture | ScreenCaptureKit `SCStream` (display/app filters, `minimumFrameInterval`, `sourceRect`, `showsCursor`) | **Windows.Graphics.Capture** (`GraphicsCaptureItem` via `IGraphicsCaptureItemInterop::CreateForMonitor/ForWindow`, `Direct3D11CaptureFramePool`, `GraphicsCaptureSession.IsCursorCaptureEnabled`, `IsBorderRequired`, `MinUpdateInterval` on newer builds); alternative **DXGI Desktop Duplication** (`IDXGIOutputDuplication`, monitor only, gives dirty and move rects) | WGC (monitor + per-window), D3D11 staging readback | No "exclude these apps" filter in WGC: use per-window compositing (as Freefall does) or exclude only our own windows via `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`. The yellow border is on by default (borderless needs an access request on newer builds). Window capture needs a restart after resize beyond the pool size (#63). DXGI fails on some hybrid-GPU or protected content; WGC needs Win10 1903+ | Py: `windows-capture`, `dxcam`, `mss` (GDI); C#: CsWinRT / Vortice / ScreenCapture samples; Rust: `windows` (used), `windows-capture` |
| Change detection | `SCFrameStatus` + 256×160 luma grid (`FrameGate.swift`) | DXGI dirty rects, or port FrameGate (pure code) | — (1 fps polling, no gate) | Port the luma grid; WGC gives no dirty rects | any |
| Downscale + JPEG | ScreenCaptureKit scaling + CoreImage/ImageIO JPEG q0.7 | WIC (`IWICBitmapScaler`, JPEG encoder `ImageQuality`), D3D11 shader scaling, libjpeg-turbo | WIC JPEG q0.7, CPU box filter to 1920 w | Do the GPU downscale before readback to save CPU | Py: Pillow, `turbojpeg`; C#: WIC / ImageSharp / SkiaSharp; Rust: `windows` WIC, `jpeg-encoder`, `turbojpeg` |
| Exclude own overlay from capture | `NSWindow.sharingType = .none` | `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)` (Win10 2004+) | — | Works for WGC, DXGI and BitBlt; layered windows supported | all via Win32 |
| Window list / ownership | `CGWindowListCopyWindowInfo`, `SCShareableContent`, `NSRunningApplication` | `EnumWindows`, `IsWindowVisible`, `DWMWA_CLOAKED`, `DWMWA_EXTENDED_FRAME_BOUNDS`, `GetWindowThreadProcessId`, `OpenProcess` + `GetProcessTimes` (identity = pid + creation time), `QueryFullProcessImageNameW` | Yes (`winlist.rs`, `win/probe.rs`) | Store apps are drawn by `ApplicationFrameHost.exe` and must map to the child `CoreWindow`'s process (handled) | Py: pywin32 / ctypes; C#: P/Invoke; Rust: `windows` |
| Displays / DPI | `CGDisplay`, `NSScreen` (points × scale) | `EnumDisplayMonitors`, `GetMonitorInfoW`, `GetDpiForMonitor`; per-monitor DPI aware v2 (`SetProcessDpiAwarenessContext`) | Yes (physical pixels, scale 1) | Mixed-DPI multi-monitor; layout changes need `WM_DISPLAYCHANGE` handling (#748) | all |
| Microphone capture | `AVAudioEngine` input tap + `AVAudioConverter` → 24 kHz mono PCM16, 40 ms chunks | **WASAPI** shared-mode event-driven capture (`IAudioClient`/`IAudioCaptureClient`, `AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM`), or `Windows.Media.Audio.AudioGraph` | — | Resampling to 24 kHz (Media Foundation resampler or speexdsp). Microphone privacy toggle ("Let desktop apps access your microphone"). Device change handling | Py: `sounddevice` (PortAudio, used by the CLI), `pyaudiowpatch`; C#: NAudio, AudioGraph; Rust: `cpal`, `wasapi` |
| Echo cancellation / barge-in | None on the client (no VoiceProcessingIO); Live uses server VAD | Communications-category capture with the system AEC APO, or the Voice Capture DSP (`CLSID_CWMAudioAEC`), or WebRTC APM (`webrtc-audio-processing`) | — | Needed for real barge-in while TTS plays; Freefall avoids it with push-to-talk and TTS off by default | Py: `webrtc-audio-processing` bindings; C#: MF DSP via COM; Rust: `webrtc-audio-processing` |
| TTS | `AVSpeechSynthesizer`; optional OpenAI `gpt-4o-mini-tts` | `Windows.Media.SpeechSynthesis` (OneCore/neural voices) or SAPI 5 `ISpVoice` | — (SAPI PR #242 open) | Natural voices vary by edition and language pack | Py: `pyttsx3`, `comtypes`, `winrt-Windows.Media.SpeechSynthesis`; C#: `System.Speech` / WinRT; Rust: `windows`, `tts` crate |
| On-device STT | ONNX Runtime (Parakeet, Canary, Whisper via `onnx-asr`) | Same ONNX Runtime, with the DirectML EP for GPU; or whisper.cpp | — (not in MSI) | Model size 250 MB–1.1 GB; licensing CC BY 4.0 for NVIDIA models (attribution) | Py: `onnxruntime-directml`; C#: `Microsoft.ML.OnnxRuntime.DirectML`; Rust: `ort` |
| Accessibility read | AX API (`AXUIElementCopyAttributeValue`, `kAXChildren`, `AXSecureTextField`, `AXUIElementCopyElementAtPosition`) | **Microsoft UI Automation** (`IUIAutomation`, `ElementFromHandleBuildCache` + `CacheRequest`, control view, `IsPassword`, `ElementFromPoint`) | Yes (`uia.rs`, `win/ax.rs`) | Cross-process calls can block (timeouts needed); Chromium/Electron trees are partial unless accessibility is on; UIPI blocks elevated apps; use the MTA thread (Freefall uses COINIT_MULTITHREADED) | Py: `uiautomation`, `pywinauto`, `comtypes`; C#: UIAutomationClient, **FlaUI**; Rust: `windows`, `uiautomation` |
| Accessibility act | `AXPress`, set `kAXValue`/`kAXFocused` | `InvokePattern`, `TogglePattern`, `SelectionItemPattern`, `ExpandCollapsePattern`, `ValuePattern.SetValue`, `SetFocus` (also `LegacyIAccessiblePattern.DoDefaultAction`) | Yes | `SetFocus` steals the foreground (#747); `SetValue` bypasses key events (some apps ignore it); never act on a password field by element | as above |
| Background input (no pointer) | `CGEventPostToPid` | No true equivalent. `PostMessage` WM_KEYDOWN/WM_CHAR/WM_*BUTTON* to the target HWND (Freefall), UIA patterns, `SendMessage(WM_SETTEXT)` | PostMessage + UIA | Many apps (DirectX, Chromium, UWP, games) ignore posted input; no modifier state (`GetKeyState`) so shortcuts fail (Freefall refuses them); occluded windows (#795) | all via Win32 |
| Drive input (real pointer and keys) | `CGEventPost(.cghidEventTap)`, tagged `eventSourceUserData`, `keyboardSetUnicodeString` | **`SendInput`** (`INPUT_MOUSE` absolute virtual-desk, `INPUT_KEYBOARD` with `KEYEVENTF_UNICODE`), tag in `dwExtraInfo`; `VkKeyScanExW`/`ToUnicodeEx` for layout | Code exists (`keys.rs`, `win/input.rs`; Python `act/windows.py`); headless refuses drive | UIPI: cannot inject into elevated windows unless `uiAccess=true` (signed, Program Files); the secure desktop (UAC, Ctrl+Alt+Del) is unreachable; SendInput can be silently blocked | Py: ctypes / `pynput`; C#: P/Invoke / InputSimulator; Rust: `windows`, `enigo` |
| User-input monitor (Esc twice, takeover) | Listen-only `CGEventTap` (`.cgSessionEventTap`) | `SetWindowsHookEx(WH_KEYBOARD_LL / WH_MOUSE_LL)` on a dedicated message-loop thread (check `LLKHF_INJECTED` + `dwExtraInfo`), or Raw Input `RIDEV_INPUTSINK` | Yes (`hooks.rs`, `win/monitor.rs`) | Hooks are silently removed if the callback exceeds `LowLevelHooksTimeout`; they do not see input to elevated windows (documented by Freefall) | Py: ctypes, `pynput`, `keyboard`; C#: P/Invoke; Rust: `windows`, `rdev` |
| Global push-to-talk hotkey | Carbon `RegisterEventHotKey` (press **and release**) | `RegisterHotKey` (press only, `WM_HOTKEY`) plus key-up detection via WH_KEYBOARD_LL or `GetAsyncKeyState` polling | — | No release event in `RegisterHotKey`; Ctrl+Space toggles the IME in CJK locales (same class of conflict Freefall handles on macOS); Win-key combos reserved | Py: `keyboard`, `pynput`; C#: NHotkey + LL hook; Rust: `global-hotkey` (tauri), `rdev` |
| Overlay / companion | `NSPanel` borderless, `.nonactivatingPanel`, `.screenSaver` level, `ignoresMouseEvents`, `canJoinAllSpaces`, SwiftUI at 60 Hz | Layered top-most window: `WS_EX_LAYERED \| WS_EX_TRANSPARENT \| WS_EX_TOPMOST \| WS_EX_NOACTIVATE \| WS_EX_TOOLWINDOW`, per-monitor DPI; render with Direct2D/DirectComposition or `UpdateLayeredWindow`; toggle `WS_EX_TRANSPARENT` for clickable pills | — | Cannot draw over exclusive-fullscreen apps or the secure desktop; top-most z-order fights; one window per monitor or a virtual-screen window; virtual desktops (tool windows appear on all desktops) | Py: PySide6/Qt (`WindowTransparentForInput`, `WindowStaysOnTopHint`); C#: WPF (`AllowsTransparency`, `Topmost`), WinUI 3 + Win32 interop; Rust: `windows` + Direct2D, `winit` + `softbuffer`/`wgpu`, tauri (webview) |
| Menu-bar item + popover | `NSStatusItem` + `NSPopover` (SwiftUI) | Notification-area icon (`Shell_NotifyIconW`) + flyout window near the taskbar | — | No native popover; must handle taskbar position and overflow; Windows 11 hides tray icons by default | Py: `pystray`, Qt `QSystemTrayIcon`; C#: `H.NotifyIcon`, WinUI/WPF; Rust: `tray-icon` |
| Secret storage | Keychain generic password (`kSecAttrAccessibleWhenUnlocked`) | **Credential Manager** (`CredWriteW`/`CredReadW`, `CRED_TYPE_GENERIC`, `CRED_PERSIST_LOCAL_MACHINE`), WinRT `PasswordVault`, or DPAPI `CryptProtectData` (user scope) | — (environment variables only) | Credential blob ≤2,560 bytes (fine for API keys); pass keys to the child via environment or a pipe, never argv | Py: `keyring` (WinVaultKeyring); C#: `Windows.Security.Credentials.PasswordVault`, CredentialManagement; Rust: `keyring` |
| Spawn and own the brain process | `Process` with keys in the environment; child exits on stdin close | `CreateProcessW` + **Job Object** (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) | `.cmd` launcher, separate terminal | Run bundled Python with `-I -B` (PR #811) | all |
| Local control channel | Unix socket in a 0700 directory | Named pipe with a user-only DACL, or loopback TCP + per-run token in an ACL-protected file (Freefall) | Loopback + token (Python) | Folder ACL hardening (#575) | all |
| Open app / URL / folder | `NSWorkspace` (`open "Safari"`) | `ShellExecuteExW`, `IApplicationActivationManager::ActivateApplication` (AUMID), `shell:AppsFolder` enumeration | — | Background "open without focus" is hard (focus-stealing rules) | all |
| Permissions UX | TCC prompts + System Settings deep links | No prompts for capture or input; microphone privacy settings (`ms-settings:privacy-microphone`); UIPI/elevation; WGC border | Partial (doctor) | Need a clear "elevated app" warning (Freefall prints one) | — |
| Reduce motion / contrast | `accessibilityDisplayShouldReduceMotion` etc. | `SystemParametersInfo(SPI_GETCLIENTAREAANIMATION, SPI_GETHIGHCONTRAST)`, `UISettings.AnimationsEnabled` | — | — | all |
| Signed updates | Custom signed manifest (`UpdateCheck.swift`, `UpdateInstall.swift`, `update.py`) | Authenticode-signed MSIX/App Installer, WinGet, Velopack/Squirrel | — | SmartScreen reputation for unsigned MSI | — |

---

## 25. Reuse assessment (MIT; keep the copyright and permission notice)

MIT allows copying, modification and redistribution if "Copyright (c) 2026 Freefall contributors" and the permission notice are kept in copies or substantial portions. The keys mapping is itself derived from an MIT fork; keep that credit too. NVIDIA speech models (CC BY 4.0) need attribution if we ship them.

### 25.1 Reuse or adapt (high value, OS-neutral)

1. **Line-command protocol for the model**: one command per line, streamed and dispatched incrementally, with a lenient parser (`commands.py`). Latency-friendly and model-agnostic, including small local models. Adapt the verbs to Windows (`win`, ctrl).
2. **Prompt structure** (`brain/prompt.py`): an OS-specific shortcut block; "≤6 confident commands then wait for a fresh screenshot"; the untrusted on-screen text rule; dry-run and guide context notes; bounded rolling context (last N confirmed commands, feedback, notes). Re-write the wording rather than copy it.
3. **Element table + element commands**: `#N role "name" = "value" @x,y`, client-side re-validation (`stale_target`), the table limited to the bound target, password fields excluded.
4. **Fast decision questions** with typed answers (predicate, choice, score), timeouts and an offline fallback; early-done overlap; settle-and-feedback after actions.
5. **Safety gate layering**: hard deny (including the Windows shell rules), always-confirm combos, risk score with timeout, a name floor on the target, the fast path for plain text fields, "malformed decision ⇒ ask", and "confirmation timeout ⇒ deny".
6. **Kill switch and takeover**: Esc twice within 1 s, an injected-event tag, a listen-only hook, release of all held keys and buttons.
7. **Privacy model**: a disclosure before the first frame (per provider company); Private mode binding by (pid, start time) and failing closed; "another app's name never leaves"; a live indicator of what goes where.
8. **Protocol v1** (`protocol/freefall-protocol.v1.json`): adopt as an optional compatibility layer so our client or brain interoperates with Freefall.
9. **Instant commands** (no-model grammar) and **six-clock timing** instrumentation.
10. **Windows Rust code (MIT)**, as reference or a starting point:
    - `winlist.rs` (Store-app ownership, cloaked windows)
    - `uia.rs` (control-type mapping, password rules, `plan_act`)
    - `frame.rs` (per-window compositing)
    - `keys.rs` (VK mapping, modifier guard)
    - `hooks.rs` (GetMessage -1 handling)
    - `background.rs` (PostMessage planning)
    - `win/capture.rs` and `win/jpeg.rs` (WGC + WIC)
    - Also the lessons in #63 (frame pool restart on resize, stale first frame, COM apartment lifetime, LNK1104 long paths).
11. **UX ideas**: modes (Dry-run, Background, Drive, Guide); dry run in onboarding; a keyless Demo model; a companion with clear states; a countdown confirmation pill that pauses on hover; Guide's answer card plus pointing; per-app notes; spoken replies off by default; `doctor` with plain-language fixes.

### 25.2 Must be built natively for Windows (no Freefall code to reuse)

- The overlay or companion and the drawing layer (Direct2D/DComp or WPF/WinUI), including `WDA_EXCLUDEFROMCAPTURE`, per-monitor DPI and click-through pills.
- A tray app, flyout UI, onboarding, settings and history.
- Push-to-talk with key-up (LL hook) and IME-safe defaults.
- WASAPI capture and playback, a resampler, optional AEC, TTS (OneCore or SAPI), and on-device STT packaging (ONNX Runtime + DirectML).
- Credential Manager or DPAPI key storage, and a Job-Object-owned brain process (if a brain process is kept at all).
- A robust background-input strategy: UIA first; PostMessage only where proven; focus-steal avoidance; occluded windows; Chromium accessibility enabling.
- Elevated-window handling (UIPI warnings, or a `uiAccess` signed build), and secure-desktop awareness.
- `open` and launching apps (Start menu, AUMID).
- Change-gated capture (port FrameGate), multi-monitor follow, and a display-change refresh.
- Signed installer (MSIX/MSI), updates and SmartScreen reputation.

---

## 26. Risks

| Risk | Evidence | Label |
|---|---|---|
| Upstream churn: protocol, file layout and behaviour change several times a day; big squash commits | 38 commits in 27 h; +38k-line commit; planned moves (`clients/macos`, Rust brain) | CONFIRMED |
| Governance: single maintainer keeps merge rights; community PRs mostly re-implemented; 559 open PRs | PR stats; #42 and #63 maintainer statements | CONFIRMED/OBSERVED |
| Collision with an upstream Windows GUI effort (Win32 app shell lane accepted) | #63 decision comment | OBSERVED |
| Windows preview maturity overstated: release says "built and tested in CI", but the key UIA e2e test was skipped in CI; the README still says it never ran on real Windows | CI log of run 49704098877; `clients/windows/README.md` | CONFIRMED |
| Binary trust: unsigned DMG/MSI, `curl \| sh` installer (with SHA check), 1-day-old release pipeline | Release notes; `docs/install.sh` | CONFIRMED |
| MSI supply chain weaker than DMG (no hash lock; Python not run isolated) | `build-msi.ps1`, `freefall-brain.cmd`, PR #811 | CONFIRMED |
| Unauthenticated loopback WebSocket session endpoint | `server/__init__.py` | CONFIRMED (impact INFERRED) |
| Safety gate gaps on Windows (obfuscated shell asks instead of deny; Win+R/Win+L; terminal command at risk 0) | #460, #42, #63 | OBSERVED |
| Privacy: whole screen streamed by default; decision provider receives frames per click; local logs hold typed text | README, SECURITY.md, `telemetry.py` | CONFIRMED |
| Look-alike and SEO repos using the Freefall name; potential confusion or malware vectors | Section 1.6 | OBSERVED |
| Unverifiable popularity metrics (stargazer API unavailable) | Section 1.3 | UNKNOWN |
| Naming and trademark sensitivity around "Skydive" in our own branding | Marketing pages compare directly to OpenAI Skydive | HYPOTHESIS |

---

## Appendix A: Read-only commands used

- `gh api repos/walidboulanouar/freefall`, `users/walidboulanouar`, `.../contributors`, `.../languages`, `.../tags`, `.../license`, `.../forks`
- `gh release list` / `view`
- `gh issue list --state all --limit 100`, `gh pr list --state all --limit 100`, `gh pr list --state merged`
- `gh issue view 63` and `42` (comments read as data)
- `gh pr view <n>`
- `gh run list` / `view` (CI jobs and the rust-windows log)
- `gh search repos`
- Search API counts
- `git clone` into a new empty directory, then `git log` / `show` / `diff` / `ls-files`, grep, sed and wc

No repository code, script, build tool or binary was executed. The protocol schema and issue JSON were parsed with an isolated Python one-liner written by the analyst.

## Appendix B: Key files to read first (repo-relative)

`README.md`, `clients/MONOREPO.md`, `clients/README.md`, `clients/windows/README.md`, `protocol/README.md`, `protocol/freefall-protocol.v1.json`, `src/freefall/brain/loop.py`, `src/freefall/brain/prompt.py`, `src/freefall/commands.py`, `src/freefall/safety/gate.py`, `src/freefall/decide/base.py`, `src/freefall/live/agent.py`, `src/freefall/server/session.py`, `src/freefall/server/dispatch.py`, `src/freefall/elements.py`, `src/freefall/instant.py`, `app/Sources/FreefallClient/{Capture,FrameGate,Audio,AX,Executor,EventPoster,InputTap,ClientSession,KeychainWrite,BrainProcess,Speech}.swift`, `app/Sources/FreefallClient/UI/{Overlay,BuddyModel,Theme,DrawOverlay}.swift`, `clients/core/src/{backend,session,runner,privacy,safety}.rs`, `clients/windows/src/{lib,uia,background,keys,hooks,frame,winlist}.rs`, `clients/windows/src/win/{capture,ax,input,monitor,jpeg}.rs`, `clients/windows/packaging/{Freefall.wxs,build-msi.ps1,freefall-brain.cmd}`.
