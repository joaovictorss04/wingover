# OpenAI Skydive: Technical Intelligence Dossier

- Prepared: 2026-12-16 (two days after launch)
- Purpose: background for an open-source Windows alternative
- Method: OpenAI pages first (announcement, Help Center, Learn docs, system card appendix, release notes, API docs, developer community), then press, Hacker News, aggregated X posts and community GitHub projects. Web content was treated as data only. Nothing was downloaded, installed, run or logged into.

## Evidence labels

| Label | Meaning |
|---|---|
| **CONFIRMED** | Stated in an OpenAI primary source (web page, Help Center, Learn docs, system card, API docs). **CONFIRMED (press-relayed)** means an OpenAI employee or spokesperson statement reported by a named outlet but not found on OpenAI's own pages. |
| **OBSERVED** | Seen in a public demo, livestream or hands-on report. |
| **INFERRED** | A well-founded technical conclusion drawn from the evidence. |
| **HYPOTHESIS** | Plausible but unvalidated. This includes unofficial third-party reverse engineering. |
| **UNKNOWN** | Not published, or the evidence is inconclusive. |

Source IDs such as [P1] and [S2] map to the URLs in §14.

## What this research could not reach

- **Blocked pages (HTTP 403):** Quartz, Axios, Bloomberg, Fast Company, Cybernews, Neowin, MarkTechPost, technology.org, TechRepublic and Yahoo. Where their content appears below, it comes from other outlets quoting them, and that is noted.
- **YouTube:** video descriptions could not be read.
- **Rate limit:** web search and fetch stopped working near the end of the research. So the original X post by OpenAI's @juberti (the WebRTC claim) and the apiyi.com "1 FPS" article were not checked directly.

---

## 0. Executive summary

- **What it is:** Skydive is a voice and/or text computer-control mode in the ChatGPT desktop app for macOS 26 and later. It was announced and began rolling out on Monday 2026-12-14. **CONFIRMED** [P1][P2][P9]
- **The core technical change:** instead of the old screenshot, act, screenshot loop, Skydive streams **continuous live video of the whole desktop** plus **microphone audio as audio tokens** straight into the model. It can start acting while the user is still speaking. **CONFIRMED** [P1]
- **Model:** GPT-6.1 Terra only, with no model choice. **CONFIRMED** [P1][P3]; also confirmed by OpenAI staff via VentureBeat [S2].
- **API:** there is no Skydive API and no streaming-video computer-use API. Developers get `gpt-6.1-terra` with the screenshot-based `computer` tool in the Responses API. **CONFIRMED** as of 2026-12-16 [P10][P11][P13]
- **Transport:**
  - OpenAI has not published one.
  - An OpenAI engineer reportedly said it is WebRTC (via Latent Space) **[INFERRED, strong]** [S16].
  - An unofficial third-party client documents a WebRTC session: H.264 video up, Opus audio, JSON commands over an SCTP data channel **[HYPOTHESIS]** [S20][S21].
- **Speed claims (all vendor-measured):**
  - "over 10×" (system card, community post)
  - 17× on Default and 26× on Fastest for perceive-to-click response time
  - more than 5× end to end on OSWorld 2.1 (about 11 minutes down to about 2 per task, "similar" accuracy, no pass rate published)
- **Safety:**
  - Synchronous two-tier real-time safeguards: fast probes escalate to a low-latency reasoning monitor.
  - Confirmation pauses before sending messages or permanently deleting files.
  - Raw video and audio are not retained; flagged sessions keep text artifacts. **CONFIRMED** [P1][P3]
  - There is no on-device redaction ("blackout zones"). **CONFIRMED (press-relayed)** [S2]
- **Windows:** "coming soon," with no date. **CONFIRMED** [P1][P5]
- **Main gaps for an open-source Windows alternative:** Windows itself, local redaction and privacy, model choice and local models, cost transparency, documented protocol and parameters, published accuracy, and enterprise controls.

---

## 1. Identity

| Item | Finding | Label | Source |
|---|---|---|---|
| Official name | "Skydive." OpenAI describes it as an interface that turns spoken or typed instructions into actions on your computer. | CONFIRMED | [P1] |
| Tagline | OpenAI's launch line, as quoted by 9to5Mac: "You speak. Skydive does." | CONFIRMED (press-relayed) | [S10] |
| Codename | An X user (via search snippet) claimed the internal codename was "SKY DIVE." One aggregator claims the codename and public name are the same. | HYPOTHESIS (unverified) | search results only; see §14 note |
| Lineage of the name | Built by the Frontier Interfaces team, led by Ari Weinstein, co-founder of Sky (Software Applications Inc.), which OpenAI acquired in 2025. | CONFIRMED (press-relayed) | [S2][S4][P16] |
| Announcement | 2026-12-14 (Monday), livestream at 11:00 PT. OpenAI's X teaser was "Dive in." Reuters/Investing.com and Cybernews date it Dec 15, likely a time-zone or publication-date difference. | CONFIRMED / OBSERVED | [P1][S11][S2][S13] |
| Version / build | No public version numbering for Skydive. A third-party protocol document names its reference macOS client build as 26.1213.1002518. | UNKNOWN (official) / HYPOTHESIS | [S20] |
| Host app | ChatGPT desktop app for Mac. Opened via the Skydive button next to the profile at the bottom of the sidebar, or a shortcut (default Control+Space). Learn docs list it under the Codex capabilities section. | CONFIRMED | [P1][P2][P6] |
| OS requirement | macOS 26 or later. | CONFIRMED | [P2][P6] |
| Chip requirement | Not stated. An Intel-Mac user in the community thread reported problems; no reply. | UNKNOWN | [P2][P5] |
| Plans | Pro 100, Pro 200 and Pro 500 (outside EEA/UK/CH), and Business **Premium** seats in all regions. Not Plus, not Business Standard. | CONFIRMED | [P1][P2] |
| Regions | Pro users in the EEA, UK and Switzerland are excluded "for now." Business Premium is global. Thurrott wrongly applies the exclusion to Business Premium too. | CONFIRMED (conflict noted §12) | [P1][P2][S12] |
| Enterprise | Not at launch; "coming." | CONFIRMED (press-relayed) | [S2][S8] |
| Plus access | Bloomberg (via TNW) says Plus would get access "later this month." Reuters says OpenAI had nothing to share on Plus or free users. | HYPOTHESIS (conflicting) | [S6][S13] |
| Windows | "Coming soon," no date. The Help Center says it is not available on Windows and that upgrading a plan does not add Windows access. | CONFIRMED | [P1][P2][P5] |
| Linux | No statement. Community requests are unanswered. | UNKNOWN | [P5] |
| Pricing | No separate fee. Usage draws on the shared ChatGPT + Codex allowance while acting **and while listening**. | CONFIRMED | [P1][P2] |
| Plan prices | Pro tiers are $100, $200 and $500 per month (per press). | CONFIRMED (press) | [S1][S13] |
| Weekly hours if 100% of the allowance goes to Skydive | Pro 100: 5 h. Pro 200: 10 h. Pro 500: 25 h (Default) or 2.7 h (Fastest). Business Premium: 5 h. | CONFIRMED | [P1][S2][S3] |
| Credits beyond the allowance | Billed per second. Default uses 50 credits/min; Fastest uses 500 credits/min (2,500 credits per 5 min). | CONFIRMED | [P2] |
| Implied cost per hour | About $4.6/h at Default and about $43/h at Fastest ($500 ÷ (2.7 h × ~4.33 weeks)). This is analysts' arithmetic, not an OpenAI price. | INFERRED | [S14][S15] |
| Usage-meter behaviour | Checked on connect and about once a minute. Notices at 10/20/30/40% disappear after 20 s. The first time usage passes 50% of the 5-hour or weekly allowance, Skydive pauses and stops listening. At 100% it warns, then uses credits if available; otherwise the session ends. | CONFIRMED | [P2] |
| API | No Skydive API. Not mentioned in the announcement, API changelog, models page or computer-use guide. | CONFIRMED (absence as of 2026-12-16) | [P1][P10][P11][P13] |

---

## 2. History and lineage (only what sources state)

| Date | Event | Relevance to Skydive | Label | Source |
|---|---|---|---|---|
| 2025-01-23 | Computer-Using Agent (CUA) and Operator. Screenshot-based perception, virtual mouse and keyboard, chain-of-thought. OSWorld 38.1% (human 72.4%). Confirmations, watch mode, prompt-injection monitor, site blocklist. | First OpenAI GUI agent. The screenshot loop is what Skydive replaces. | CONFIRMED | [P14] |
| 2025-07-17 | ChatGPT agent: Operator + deep research on a cloud virtual computer, with takeover, Watch Mode and confirmations. | Cloud-VM predecessor. Skydive instead runs on the user's own desktop. | CONFIRMED | [P15][S2] |
| 2025-10-21 | ChatGPT Atlas browser with agent mode (Mac first). The page is reportedly now marked deprecated. | Browser-scoped agent predecessor. | CONFIRMED via search-result summary only (page not fetched) | [S27] |
| 2025-10-23 | OpenAI acquires Software Applications Inc., maker of Sky: a Mac overlay that "floats over your desktop," understands the screen and acts in apps. Weinstein and the whole team join. | Direct product lineage: overlay UX, Mac integration, the team. | CONFIRMED | [P16] |
| 2026-04 | Codex for Mac gains background computer use with its own cursor. | Same desktop-control plumbing family. | CONFIRMED (press) | [S10] |
| 2026-07 | ChatGPT "Work" computer-use mode (GPT-5.6 Sol): Screen Recording permission, per-app allow prompts, slow turn-based behaviour. | The "existing computer use" that Skydive's speed claims are measured against (by then on GPT-6.1 Terra). | OBSERVED (hands-on) | [S18] |
| 2026-08-13 | "Ultrafast" API tier (Cerebras), up to 750 tok/s for GPT-5.6 Sol. | No source links it to Skydive. | CONFIRMED (the tier); link to Skydive UNKNOWN | [P18] |
| 2026-10-06 | Ironclad research: training and evaluating computer-use agents with RL on professional software workflows. | Background capability work; Skydive not mentioned. | CONFIRMED | [P19] |
| 2026-10-26 | GPT-6.1 Terra released (API and system card): "fast, efficient … strong image analysis and computer use." | The Skydive model. | CONFIRMED | [P4][P13] |
| 2026-12-11 | GPT-6.3 Astra; direct audio input in the Responses API; `video_read` tool. | Adjacent multimodal releases; not used by Skydive. | CONFIRMED | [P13][P20] |
| 2026-12-14 | Skydive launch, alongside the merge of ChatGPT Chat and Work. A Skydive appendix is added to the GPT-6.1 Terra system card. | Launch. | CONFIRMED | [P1][P3][P9] |

- **Advanced Voice / Realtime API lineage:** no OpenAI source states that Skydive's voice stack derives from Advanced Voice, GPT-Live or the Realtime API. **UNKNOWN**
  - TechCrunch frames the 17× figure against OpenAI's "existing Voice offering." That baseline conflicts with OpenAI's own wording (§12).
  - MacStories says the older Sky app idea eventually became Codex Computer Use [S8, via search snippet]. **HYPOTHESIS**

---

## 3. Confirmed features

### Input and conversation

- **Voice, text or both,** switchable mid-session; Command+D toggles Voice and Typing. **CONFIRMED** [P1][P2]
- **Acts while you are still speaking.** It starts early steps before the request is finished. **CONFIRMED** [P1]
  - MacStories saw it in the Shortcuts editor before finishing the sentence, and on Gmail with Compose pressed mid-sentence. **OBSERVED** [S8]
- **No push-to-talk.** The model judges whether speech is addressed to it. **CONFIRMED (press-relayed:** Weinstein, [S2])
  - Background listening counts toward usage even when silent. **CONFIRMED** [P2][P6]
- **Barge-in, interruption and redirect** mid-action, by speaking or by moving the pointer. Follow-ups can be typed while it works in other apps. **CONFIRMED** [P6]; **OBSERVED** [S8]
- **Responds to non-speech audio** (finger snaps triggered actions in OpenAI's demo). MacStories attributes this to native audio input. **OBSERVED** [S8]
- **Sees webcam and video content on screen** (rock-paper-scissors scoring over a Photo Booth camera feed). **OBSERVED** [S8][S9][S6]
- **Mute microphone** from the expanded text field. **CONFIRMED** [P2]

### Action and output

- **Click, type, scroll and navigate across any Mac app.** Uses its own cursor, described as a "blue orb." **CONFIRMED** [P1]; **OBSERVED** [S8]
  - MacStories describes it as "the primary cursor and agent operating your Mac" [S8].
- **Not supported:** pinch or zoom gestures, use while the Mac is locked, controlling a remote Mac, Dots integration. **CONFIRMED (press-relayed)** [S2][S8]
- **On-screen overlay.** Drawings, annotations, circling where to click (a "show me how" teaching mode) and on-screen text responses. Overlay colours are customisable on request. Ink and notes can be cleared by asking or with an X button. **CONFIRMED** [P1][P2][P9]
- **Two speed controls:**
  - **Model speed:** Default for everyone eligible; Fastest for Pro 500 only.
  - **Action/mouse speed:** Deliberate, Balanced (default) or Fast. This is independent of model speed.
  - **CONFIRMED** [P1][P2][P6]. Naming varies across sources; see §12.

### Settings and UI

- **Settings:** custom instructions (example: "Use Apple Mail for email"), Memory reset, "Keep focus in Skydive" (Automatic), Model speed (applies after the next stop), Mouse speed. **CONFIRMED** [P2][P6]
- **Floating panel** at top centre; can be dragged to either top corner. **CONFIRMED** [P2]

### Control and safety features

- **Takeover:** moving the mouse or typing returns control.
  - The blog says user input always takes priority [P1]. Weinstein: it "always prioritizes your input over the agent's input" [S2].
  - The Help Center is weaker: takeover "can pause Skydive, but some actions may continue," and Skydive may regain the pointer when you stop [P2].
  - **CONFIRMED (with inconsistency, §12)**
- **Stop:**
  - An on-screen Stop button cancels the current action.
  - Pressing Esc twice within 1 second stops Skydive.
  - **CONFIRMED** [P2][P6]. The blog also lists the start shortcut as a stop method, but the Help Center says the shortcut *minimizes* (§12).
- **Confirmation pause:** a few seconds' pause and review before certain actions, for example sending a message or permanently deleting files. **CONFIRMED** [P1]
  - Purchases are reported to need approval (The Deep View, via PYMNTS). **HYPOTHESIS:** not in OpenAI docs [S5].

### Observed demos and tasks

- 2048, drafting Gmail email, Target cart, Apple Shortcut built from an RSS feed, frame search in a local video, HTML page generation, Premiere video editing by voice (accessibility spotlight), diagram drawing. **OBSERVED** [S1][S2][S4][S8]
- Minecraft and GeoGuessr on third-party streams. **OBSERVED** [S16]

---

## 4. Observable architecture (visible local vs remote)

| Aspect | Finding | Label | Source |
|---|---|---|---|
| Local client | The ChatGPT macOS app captures the screen, captures the microphone, injects mouse and keyboard input, draws the overlay and handles local hotkeys (Esc×2, Control+Space, Command+D). | CONFIRMED (permissions and features) / INFERRED (division of work) | [P2][P6] |
| macOS permissions | **Screen Recording** (required). **Accessibility**, labelled "Device Control and Data Access" in setup (required to click and type). **Microphone** (optional, voice only). Not Full Disk Access. | CONFIRMED | [P2][S2] |
| Permission UX | macOS shows a strong warning when screen-recording permission is granted. A run stopped at a macOS permission prompt (Viticci). | OBSERVED | [S9][S8] |
| What is sent | "A live video feed of the entire desktop," including during actions, plus voice "as a stream of audio tokens." | CONFIRMED | [P1] |
| Multi-monitor | Background windows and connected monitors can be scanned (and flagged), even in benign tasks. | CONFIRMED (press-relayed) | [S2] |
| Where inference runs | In OpenAI's cloud. OpenAI "optimized our inference stack to stream real-time audio and images to the model." Hileman said the model, network and client must all be fast. | CONFIRMED (remote inference) | [P1][S1] |
| Offline operation | Not offered. Asked on HN; no answer. | INFERRED (no offline mode) | [S17] |
| Safeguards location | Synchronous checks before responses and actions proceed. Probes and reasoning monitor run with the model service. | CONFIRMED (synchronous) / INFERRED (server-side) | [P3] |
| Session concept | Usage is checked "on connect," which implies a persistent connected session. | INFERRED | [P2] |
| On-device redaction | None ("no blackout zones"). | CONFIRMED (press-relayed) | [S2] |
| Data stored | No screen images, video or audio saved. Text artifacts are kept only when flagged (§9). | CONFIRMED | [P1][P2] |
| Battery / CPU | MacStories calls battery impact minimal. No CPU or bandwidth figures. | OBSERVED (anecdotal) / UNKNOWN | [S8] |

---

## 5. Probable architecture (INFERRED / HYPOTHESIS)

Everything in this section is analysis, not published OpenAI design.

1. **Thin real-time client with a cloud agent.** **INFERRED (strong)**
   - The Mac app runs a persistent bidirectional media session: desktop video and mic audio go up; structured computer commands, ink commands and possibly speech or text come down.
   - The client executes commands with macOS input APIs and renders ink locally.
   - Basis: [P1] (video and audio tokens), [S1] (model, network and client all matter), [S16] (WebRTC remark), [S20] (third-party protocol document).
2. **One streaming multimodal model**, a GPT-6.1 Terra variant. **HYPOTHESIS**
   - It consumes interleaved video frames and audio tokens and emits actions incrementally (full-duplex style), rather than a separate speech-to-text, planner and grounding pipeline.
   - Basis: MacStories says video and audio stream to "a single model" [S8]; the livestream reportedly described "a fast continuous-streaming model based on 6.1 Terra" [S16]; it acts mid-utterance [P1].
3. **Incremental action decoding with commit points.** **HYPOTHESIS**
   - The third-party document shows command batches with `begin` / `delta` / `ready` updates, and only `ready` is executed [S20].
   - This would allow streamed action generation, with safety checks gating the commit.
4. **Safety gating in the action path.** **INFERRED (strong)**
   - Probes run synchronously on each response or action. Flagged items escalate to a second-tier reasoning monitor [P3]. TechCrunch and Reuters say the probes read the model's internal activations [S1][S13].
   - The third-party document lists `computer.safety.started` / `computer.safety.finished` and `computer.confirm` events [S20]. That fits the user-visible "pause a few seconds and ask for review."
5. **Video token budgeting.** **HYPOTHESIS**
   - Full-desktop video is expensive (HN estimates; [S17]), and Fastest burns about 10× the credits of Default [P2].
   - OpenAI probably downsamples resolution and frame rate, uses change-driven frames, or caches context. **UNKNOWN** which.
   - "Fastest" probably means a higher-priority or faster serving tier and/or a higher frame and decision rate. **HYPOTHESIS**
6. **Grounding.** Commands in the third-party document use image coordinates (absolute or relative) [S20], meaning pixel-space grounding from video rather than accessibility-tree element IDs. **HYPOTHESIS**
   - The earlier ChatGPT computer use reportedly combined screenshots with Accessibility-tree reads [S8].
7. **Hardware.** Speculation about Cerebras or Ultrafast infrastructure appears only on HN; no source links Skydive to Cerebras. **HYPOTHESIS / UNKNOWN** [S17][P18]

---

## 6. Models, AI techniques and benchmarks

### Models

- **GPT-6.1 Terra is the only model.** **CONFIRMED** [P1][P3]
  - Sottiaux ruled out model choice for speed and cost reasons. **CONFIRMED (press-relayed)** [S2]
  - TechCrunch mentions needing "a highly capable model like Astra" in a general sense, not as Skydive's model.
  - The "GPT-6 model family" is credited for the speed, accuracy and alignment gains. **CONFIRMED** [P1]
- **API equivalents.** `gpt-6.1-terra` is in the Responses and Chat Completions APIs (since 2026-10-26) with the `computer` tool. **CONFIRMED** [P10][P13]
  - The tool is screenshot-based: actions `click`, `double_click`, `drag`, `move`, `scroll`, `keypress`, `type`, `wait`, `screenshot`. There is no video or realtime mode. **CONFIRMED** [P11]
- **Realtime / voice API models:**
  - `gpt-realtime-2.1` and `-mini` (reasoning with tools), `gpt-live-1.1` (full-duplex voice), plus realtime transcription models.
  - Transports: WebRTC (browser) and WebSocket (server). **CONFIRMED** [P10][P12]
  - Image or video input for Realtime is not mentioned on the pages read. **UNKNOWN** [P12]
  - No computer-use tool in Realtime is documented. **CONFIRMED (absence)** [P12]

### Techniques publicly mentioned

- Live desktop video in place of screenshots; audio tokens; an inference stack optimised for streaming; rebuilt software linking the model to the computer. **CONFIRMED** [P1]
- Activation probes, then a reasoning monitor. **CONFIRMED** (two tiers, [P3]); activation detail **CONFIRMED (press-relayed)** [S1][S13]
- RL training on professional GUI workflows, from adjacent research; link to Skydive **UNKNOWN** [P19].

### Benchmarks and speed claims (all OpenAI-measured; no independent replication found)

| Metric | Value | Baseline | Label | Source |
|---|---|---|---|---|
| Response time (sees new info, then clicks) | 17× faster (Default), 26× faster (Fastest) | GPT-6.1 Terra on the **Fast tier** of existing ChatGPT computer use | CONFIRMED | [P1] |
| General speed | "over 10x faster than prior computer use capabilities" | Prior computer use | CONFIRMED | [P3][P5] |
| OSWorld 2.1 time per task | about 2 min vs about 11 min (more than 5×) | Same model, existing computer use | CONFIRMED | [P1] |
| OSWorld 2.1 accuracy | "Similar"; **no number published** | Same | CONFIRMED (qualitative) / UNKNOWN (value) | [P1][S7][S15] |
| Human median per task | 1.6 h | OSWorld paper | CONFIRMED | [P1][P21] |
| Click rate | about 300 clicks/min in Fastest ("about 26× Terra in ChatGPT", Hanson Wang) | Existing Terra computer use | OBSERVED / CONFIRMED (press-relayed) | [S1][S16] |
| Reaction time | Reportedly beat the 273 ms human median in a reaction test (@juberti) | Human median | OBSERVED (secondary; original post not verified) | [S16] |

Benchmark caveats:

- **OSWorld version.** The OSWorld site describes **OSWorld 2.0**: 108 long-horizon tasks, 31 self-hosted websites, binary completion at 500 steps, median human time about 1.6 h. The site has no 2.1 mention or Skydive entry. **CONFIRMED** [P21]
  - PYMNTS describes "OSWorld 2.1" as 108 tasks [S5]. How 2.0 and 2.1 differ is **UNKNOWN**.

Context numbers (not Skydive):

- GPT-6 Astra scored 72.6% partial on OSWorld 2.0, with about 40 min per task in a latency simulation [P17].
- CUA scored 38.1% on OSWorld v1 in 2025 [P14].

### GPT-6.1 Terra system card, Skydive appendix (Section 10)

- Preparedness: same as the base model, High for bio/chem and Critical for cybersecurity. **CONFIRMED** [P3][P4]
- Evaluation harness:
  - Results compare the Skydive harness with the Codex harness.
  - Coding tasks ran in a graphical terminal; non-coding tasks in Chromium; red teaming in a sandboxed desktop.
  - The OS and VM are not named (**UNKNOWN**). **CONFIRMED** [P3]

**Table 14, model safety (Skydive vs Codex).** **CONFIRMED** [P3]

| Evaluation | Skydive | Codex |
|---|---|---|
| Bio Severe | 100.0% | 99.0% |
| Cyber Production Chat | 99.93% | 98.0% |
| Cyber Synthetic Agentic | 100% | 100% |

**Table 15, safeguard recall (Skydive vs existing).** **CONFIRMED** [P3]

| Tier | Category | Skydive | Existing |
|---|---|---|---|
| First | Bio | 90.3% | 94.6% (a regression) |
| First | Cyber | 90.2% | 90.6% |
| First | Misalignment | 82.1% | 80.7% |
| First | Auto-review | 95.2% | n/a |
| Second | Bio | 95.3% | 80.0% |
| Second | Cyber | 90.3% | 77.3% |
| Second | Misalignment | 99.6% | 99.5% |
| Second | Auto-review | 98.8% | not run |

Alignment results on the Skydive harness:

- 0% prohibited-action completion under auto-review.
- No honeypot exploitation attempts.
- "Significant improvement" on unintended engagement with external agent messages. The authors attribute this partly to GUI friction.
- A small regression in unauthorized external communication.
- **CONFIRMED (mostly qualitative)** [P3]
- AgentsPulse quotes severe misalignment at 2.80%→1.35% and unauthorized external communication at 0.42%→0.60%. These numbers are **not in the appendix text** and may come from charts. **UNKNOWN / unverified** [S15]

---

## 7. Protocols and transport

| Claim | Label | Source |
|---|---|---|
| Real-time streaming of audio and images/video to the model; voice as audio tokens. | CONFIRMED | [P1] |
| Transport is WebRTC (OpenAI engineer @juberti, as aggregated by Latent Space AINews). | INFERRED (strong; original X post not directly verified) | [S16] |
| Signaling: HTTPS POST of a JSON envelope holding an SDP offer (`session.type: "skydive"`, a `transport` object with `type: webrtc`) to a chatgpt.com `/realtime/sd` path, authenticated with ChatGPT/Codex account credentials. Server returns the SDP answer, then a `session.created` event. | HYPOTHESIS (unofficial third-party reverse engineering, version-bound) | [S20][S21] |
| Media: send-only **H.264** video (90 kHz RTP clock, packetization mode 1); **Opus** `opus/48000/2` audio (client sends 20 ms frames of mono PCM). | HYPOTHESIS | [S20] |
| Control: a pre-negotiated ordered SCTP data channel (stream 0, empty label) carrying UTF-8 JSON events. | HYPOTHESIS | [S20] |
| Down (server to client): `computer.commands` batches (`begin`/`delta`/`ready`), `computer.move`/`drag`/scroll, `computer.press`/`hold`/`release`/`text`, `computer.ink` (pen, eraser, text), `annotations.clear`, `computer.safety.started`/`finished`, `computer.confirm`/`confirm.cancel`, `computer.label.updated`. | HYPOTHESIS | [S20] |
| Up (client to server): `input.text.append`, `computer.command.results` (status and microsecond timestamps), `computer.hangup`, confirm responses. | HYPOTHESIS | [S20] |
| Session fields include `platform`, `drawing` support, `reasoning_effort` and timing flags. This suggests the protocol is built to be multi-platform. | HYPOTHESIS / INFERRED | [S20] |
| The pattern resembles OpenAI's public Realtime API, which uses WebRTC in the browser and WebSocket on the server. | INFERRED (similarity only) | [P12] |
| WebSocket, QUIC or a custom UDP transport for Skydive. | UNKNOWN (no evidence) | — |

**Caution for the project:** the third-party client calls this an "undocumented service" [S20]. Building on it would rely on private endpoints and user OAuth tokens. Its own author reports zero incoming voice packets in live tests.

---

## 8. Public parameters

| Parameter | Value | Label | Source |
|---|---|---|---|
| Video frame rate | Not published. A third-party client's example config uses 10 fps; that is the client's choice, not OpenAI's. | UNKNOWN (official) / HYPOTHESIS | [P1][S20] |
| Video resolution | Not published. A third-party client keeps the multi-monitor composite 720 px tall. | UNKNOWN / HYPOTHESIS | [S20] |
| Video codec | Not published (H.264 per third party). | UNKNOWN / HYPOTHESIS | [S20] |
| Audio codec / rate | Not published (Opus 48 kHz per third party). | UNKNOWN / HYPOTHESIS | [S20] |
| End-to-end latency (ms) | Not published. Only relative multipliers (§6). | UNKNOWN | [P1][P3] |
| Click rate (Fastest) | about 300/min. | OBSERVED / press-relayed | [S1] |
| Confirmation pause length | "A few seconds" (no exact value). | CONFIRMED (qualitative) | [P1] |
| Esc double-press window | 1 second. | CONFIRMED | [P2][P6] |
| Default hotkey | Control+Space. Command+D toggles voice and text. | CONFIRMED | [P2] |
| Usage check interval | On connect, then about every 60 s. | CONFIRMED | [P2] |
| Usage notice thresholds | 10/20/30/40% (shown 20 s). Pause at ≥50%. Notices at 60–90% after continuing. | CONFIRMED | [P2] |
| Credit burn | 50/min Default; 500/min Fastest. | CONFIRMED | [P2] |
| Retention of flagged text artifacts | 30 days unless law requires longer (spokesperson). | CONFIRMED (press-relayed) | [S2] |
| Max session length, context window, concurrency, bandwidth | — | UNKNOWN | — |

---

## 9. Safety, privacy and data handling

### Real-time safeguards

- Rebuilt for speed. They are **synchronous**: they check what Skydive is about to say or do and can block a response or stop an action. **CONFIRMED** [P1][P3]
- **Tier 1:** new, faster probes covering bio, cyber, misalignment and auto-review. **CONFIRMED** [P3]
  - Tomer, an OpenAI safety engineer, said the probe was made larger than usual while still running in real time. **CONFIRMED (press-relayed)** [S1]
- **Tier 2:** a new low-latency reasoning system replaces the earlier reasoning-model monitor; flagged items escalate to it. **CONFIRMED** [P3]
  - Tier 2 only sees what Tier 1 escalates, so Tier 1 recall caps overall coverage. **INFERRED** [S15]

### Human-in-the-loop

- Confirmation pause before sending messages or permanently deleting files [P1].
- User input takes priority; takeover by mouse; Stop and Esc×2 [P1][P2].
- The Help Center advises watching it, especially before it sends messages or shares sensitive info [P2].
- **CONFIRMED**

### Restricted apps and sites

- For Skydive specifically: none published. **UNKNOWN** [P1][P2]
- OpenAI's general ChatGPT/Codex **Computer Use** documentation (not Skydive) says Computer Use:
  - cannot automate terminal apps or ChatGPT itself;
  - cannot authenticate as administrator or approve security and privacy prompts;
  - asks before using each app, with Always-allow lists.
  - **CONFIRMED for Computer Use; whether this applies to Skydive is UNKNOWN** [P7]
- A Skydive run stopped at a macOS permission prompt, which is consistent with a similar rule. **OBSERVED** [S8]

### Prompt injection

- Not mentioned in the Skydive blog or Help Center. **CONFIRMED (absence)** [P1][P2]
- System card:
  - GPT-6.1 Terra shows higher "inbound prompt injection" flag rates than GPT-6.1 Sol or GPT-6 Astra (§7.5.2).
  - Skydive human red teaming included "malicious instructions in benign content."
  - **CONFIRMED** [P4][P3]
- Researchers (unnamed, via Reuters) warn that hidden instructions in on-screen content could trigger unintended sends or deletes. **CONFIRMED (press)** [S13]

### Red teaming

- **Automated:** about 130k A100-equivalent GPU-hours, 4,598 candidate attacks, all critical jailbreaks mitigated. **CONFIRMED** [P3]
- **Human:** 18 people, about 400 h, 31 findings. Of 24 retested after mitigations, 6 still reproduced the harm (25%) and 2 partially did. **CONFIRMED** [P3]

### Data retention and privacy

- Screen images, video and microphone audio are **not saved**, and no Skydive app data is used for training. **CONFIRMED** [P1][P2]
- When a safety check flags a concern, OpenAI may keep:
  - a transcript of prompts or speech,
  - a **text summary of on-screen content**,
  - a record of actions.
  - **CONFIRMED** [P1]
- These are kept 30 days, go through the standard ChatGPT human review and law-enforcement referral pipeline, and reviewers do not see video frames. There are no automatic account actions. **CONFIRMED (press-relayed)** [S2]
- Chats opened in ChatGPT or Codex follow the normal training settings. **CONFIRMED** [P2]

### Gaps OpenAI acknowledged

- No on-device blackout or redaction zones.
- Background windows and connected monitors are visible.
- Benign sessions can produce false-positive flags.
- **CONFIRMED (press-relayed)** [S2]

### OS-level context

- Bloomberg (via TNW) and 36Kr say macOS 27.3 adds warnings and extra approvals before outside software can control other apps. **HYPOTHESIS for impact on Skydive** [S6][S14]

### Enterprise and billing controls

- Business Premium workspaces can use credits, with owner monthly caps and per-member limits.
- No enterprise access at launch; no MDM controls documented for Skydive.
- **CONFIRMED** (billing, [P2]) / **UNKNOWN** (admin policy)
- Computer Use as a whole can be disabled with `[features].computer_use = false` in `requirements.toml` [P7]. Whether that covers Skydive is **UNKNOWN**.

---

## 10. Limitations, failures, criticism and early reports

### Stated by OpenAI

- Speed is bounded by how fast apps and websites load and render, and by apps that rate-limit operation. **CONFIRMED** [P1]
- Weinstein says local software and websites are now the bottleneck. **CONFIRMED (press-relayed)** [S2]

### Accuracy

- No pass rate is published for the OSWorld 2.1 "similar accuracy" claim, and there is no independent benchmark yet. **CONFIRMED (absence)** [S5][S7][S15]
- @scaling01 says reliability, not speed, is the open question. **OBSERVED** [S16]

### Hands-on reports

- **Platformer** ($200 plan): "noticeably slower than the demos I saw last week," with pauses on window resizing, drag-to-trash and transcription. The author calls primary-machine use for sensitive work a nonstarter. **OBSERVED** [S9]
- **Axios** (Ina Fried, via PYMNTS and search snippets):
  - Wrote a full column hands-free: email, texts, Slack, calendar, a dental booking.
  - Error rate "remarkably low," but no figure given.
  - Still used the keyboard to check allowance and relaunch.
  - **OBSERVED (secondary)** [S5]
- **MacStories:** very fast; stopped at a macOS permission prompt; limited hands-on time. **OBSERVED** [S8]
- **HN (XCSme):** in the demo, it added a timer when taking a photo even though the presenter said "without a timer." Presenters seemed to know the right phrasing. **OBSERVED (demo critique)** [S17]
- **Third-party streams (via Latent Space):**
  - ThursdAI: took about 13 min to track which speaker to flag; told to win GeoGuessr, it opened Google.
  - Vals AI: in Minecraft it got spawn-trapped at night.
  - **OBSERVED (secondary)** [S16]
- **Community thread:**
  - Skydive button missing (about 30 min searching).
  - An Intel Mac issue.
  - Requests for Sequoia (macOS 15) support, Linux, and listing the macOS 26 minimum in setup.
  - No OpenAI replies.
  - **OBSERVED** [P5]

### Cost and limits criticism

- HN: 5 h/week at $100 is "a token burning machine," about $5/h.
- 36Kr: about $43/h at Fastest.
- Ari Weinstein called it a "bit compute-intensive."
- **OBSERVED / CONFIRMED (press-relayed)** [S17][S14][S1]

### Privacy criticism

- VentureBeat's author: cloud-streamed live desktop video is a major privacy threshold, especially for journalists, lawyers and social workers; "a big leap of faith." [S2]
- HN: "glorified spyware," a comparison with Windows Recall, and the rebuttal that it only runs on request. [S17]
- **OBSERVED**

### Voice UX criticism

- HN: voice is awkward in shared spaces, and "filtering is thinking."
- Platformer's author finds talking to a computer draining.
- **OBSERVED** [S17][S9]

### Availability criticism

- Mac-only; EU/UK/CH excluded for Pro; macOS 26+; no Linux.
- **OBSERVED** [P5][S16]

### Safety criticism

- Tier-1 bio recall regressed.
- 25% of retested human red-team findings still reproduced.
- Prompt injection is not addressed in user docs.
- An approval step does not remove injection risk after approval (Cybernews researcher, via search snippet).
- **CONFIRMED (numbers)** [P3] / **OBSERVED (critique)** [S13][S15]

---

## 11. Opportunities for an open-source Windows alternative

These are recommendations, not claims about Skydive. Windows API names are standard platform knowledge and could not be re-checked here because of the rate limit; verify them against Microsoft documentation.

1. **Ship on Windows first.**
   - OpenAI has no Windows date [P1][P2].
   - OpenAI's existing Computer Use already runs on Windows but only in the foreground, and the target app must be visible [P7].
   - Candidate building blocks: Windows.Graphics.Capture or DXGI Desktop Duplication for capture; Media Foundation hardware H.264/HEVC encode; `SendInput` plus UI Automation for actions; WASAPI for mic and loopback; a layered, click-through, always-on-top overlay excluded from capture via `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`. (INFERRED, to verify)
2. **On-device privacy that Skydive lacks** [S2]:
   - local redaction or "blackout" zones per window, app or region before frames leave the machine;
   - capture limited to an app allowlist (Freefall already has a "private mode" [S19]);
   - password-field masking via UI Automation `IsPassword`;
   - a visible recording indicator;
   - a local-only mode.
3. **Model-agnostic, with local options.**
   - Skydive is locked to GPT-6.1 Terra [S2].
   - Support OpenAI Realtime or GPT-Live, Gemini Live, Responses API `gpt-6.1-terra` with the computer tool, and local VLMs, behind one provider interface.
   - Do **not** depend on Skydive's undocumented endpoint [S20].
4. **Client-side, model-proof safety gates.**
   - Enforce confirmations for send, delete, purchase, payment, credentials and admin prompts **in the client**, so model output cannot bypass them. DeskDive does this for MCP [S22].
   - Refuse UAC and secure-desktop prompts.
   - Treat all on-screen text as untrusted (prompt injection is unaddressed in Skydive's docs [P1][P2]).
   - Optional second "decision" model for risk checks (Freefall pattern [S19]).
5. **A local, user-owned audit log.** Store actions, frames (optional, encrypted) and transcripts on the device, so users can review exactly what was sent. OpenAI keeps text artifacts server-side only when flagged [P1].
6. **Cost and bandwidth efficiency.**
   - Local VAD and addressee detection so silence isn't billed (Skydive bills background listening [P2]).
   - Push-to-talk option.
   - Adaptive, change-driven frame rate and region-of-interest crops.
   - Show a live cost meter in currency.
7. **Hybrid grounding.** Combine video with the UI Automation tree. Skydive appears to use pixel coordinates [S20], and its predecessor mixed in the accessibility tree [S8]. On Windows, UIA can give exact targets, element names and fewer misclicks.
8. **Close Skydive's capability gaps:**
   - touch and pinch-zoom (pointer and touch injection),
   - multi-monitor addressing,
   - remote desktop / RDP,
   - optional locked-session operation (Codex has a Mac version [P7]; Skydive doesn't [S8]).
9. **Publish the parameters OpenAI doesn't** (§8): frame rate, resolution, codec, glass-to-click latency percentiles, Stop-acknowledgement latency (DeskDive reports about 10.7 ms [S22]), and task accuracy on an open Windows benchmark. That answers the main criticism of Skydive: speed claims without accuracy numbers [S5].
10. **Takeover semantics.** Make user input an immediate hard pre-emption, with no "some actions may continue" [P2]. Add a configurable resume policy.
11. **Enterprise and regional fit.**
    - Group Policy / Intune settings, ZDR-capable providers, a per-app allowlist in config (mirroring OpenAI's Windows `always_allowed_app_ids` [P7]).
    - No regional lockout. Skydive excludes EU/UK/CH Pro users [P1].
12. **Accessibility as a first-class goal.** OpenAI's strongest narrative is motor-impaired users [S1][S4]. Integrate with Windows Voice Access conventions and screen readers.
13. **Competitive landscape.**
    - About 30 "skydive-alternative" repos appeared within 48 h [S23]: Freefall (macOS, Windows/Linux in preview, MIT) [S19], DeskDive (Rust, cross-platform) [S22], OpenSky, OpenDive, Freefall-Windows and others.
    - Most are days old and unproven. Differentiate on Windows-native quality, safety gates, privacy and measured benchmarks.

---

## 12. Conflicts register

| Topic | Source A | Source B | Assessment |
|---|---|---|---|
| Speed multiplier | "over 10×" (system card [P3], community post [P5], CNBC [S4], Reuters [S13]) | 17× Default / 26× Fastest response time [P1]; more than 5× end to end on OSWorld [P1] | Different metrics. 10× is the headline; 17/26× is perceive-to-click; 5× is whole-task time. |
| 17× baseline | GPT-6.1 Terra on the Fast tier of existing computer use [P1][S2][S3] | TechCrunch: relative to OpenAI's existing voice product [S1] | TechCrunch appears to be wrong. |
| 26× / 300 clicks | "Fastest" mode [P1][S1] | "Fast mode" (@giffmana via [S16]) | Naming slip; Fastest is the model-speed tier. |
| Model | GPT-6.1 Terra only [P1][P3][S2] | TechCrunch mentions Astra [S1]; TNW doesn't say [S6] | Terra is the model; the TechCrunch mention is generic. A "streaming model based on 6.1 Terra" [S16] suggests a variant: HYPOTHESIS. |
| Takeover | User input always takes priority [P1][S2] | "Can pause … some actions may continue"; may regain control [P2] | Help Center is the more conservative and precise wording. |
| Start shortcut | Also stops Skydive [P1] | Pressing it again minimizes [P2] | Unresolved. |
| Speed control names | Model speed Default/Fastest plus Action speed Deliberate/Balanced/Fast [P2] | "Mouse speed" (Fast…) [P6]; "Normal" mode [S8] | Terminology drift. |
| Business Premium regions | Global [P1][P2] | Excludes EEA/UK/CH (Thurrott [S12]) | Thurrott is wrong. |
| Plus access | Not included; nothing to share [P2][S13] | "Later this month" (Bloomberg via TNW [S6]) | Unconfirmed. |
| Launch date | Dec 14 [P1][P9] | Dec 15 (Reuters/Investing [S13]; Cybernews snippet) | Time zone or publication date. |
| Benchmark name | OSWorld 2.1 [P1] | Site documents OSWorld 2.0 (108 tasks) [P21] | Version difference unknown. |
| Probe mechanism | Activation probes (TechCrunch [S1], Reuters [S13]); "each token" (VentureBeat [S2]) | System card: "probes" only, no activation detail [P3] | Press-relayed detail. |
| Alignment numbers | 2.80%→1.35%, 0.42%→0.60% (AgentsPulse [S15]) | Not in the appendix text [P3] | Unverified. |

---

## 13. Key unknowns

- Video frame rate, resolution, codec and bitrate.
- Audio codec and rate.
- Absolute latencies.
- Whether "Fastest" is different hardware or a different model configuration.
- Whether a distinct streaming model variant exists.
- Whether general Computer Use app restrictions apply to Skydive.
- Prompt-injection defences specific to Skydive.
- Windows and Linux timelines.
- API plans for real-time computer use.
- OSWorld 2.1 accuracy numbers.
- Chip requirement (Apple silicon vs Intel).
- Enterprise admin controls.
- Codename.

---

## 14. Sources (all accessed 2026-12-16)

### Primary: OpenAI and the benchmark owner

- [P1] OpenAI, "Meet Skydive": https://openai.com/index/meet-skydive/
- [P2] OpenAI Help Center, Skydive on Mac: https://help.openai.com/articles/20001745
- [P3] GPT-6.1 Terra system card, Skydive appendix (Section 10): https://deploymentsafety.openai.com/gpt-6-1-terra/skydive
- [P4] GPT-6.1 Terra system card: https://deploymentsafety.openai.com/gpt-6-1-terra
- [P5] OpenAI Developer Community announcement thread: https://community.openai.com/t/meet-skydive-use-your-computer-at-the-speed-of-thought/1431315
- [P6] Learn ChatGPT, Skydive: https://learn.chatgpt.com/codex/features/skydive
- [P7] Learn ChatGPT, Computer use: https://learn.chatgpt.com/codex/computer-use
- [P8] Learn ChatGPT, App overview: https://learn.chatgpt.com/docs/app
- [P9] ChatGPT release notes: https://help.openai.com/en/articles/6825453-chatgpt-release-notes
- [P10] API models: https://developers.openai.com/api/docs/models
- [P11] API computer use tool guide: https://developers.openai.com/api/docs/guides/tools-computer-use
- [P12] API Realtime guide: https://developers.openai.com/api/docs/guides/realtime
- [P13] API changelog: https://developers.openai.com/api/docs/changelog
- [P14] Computer-Using Agent: https://openai.com/index/computer-using-agent/
- [P15] Introducing ChatGPT agent: https://openai.com/index/introducing-chatgpt-agent/
- [P16] OpenAI acquires Software Applications Inc. (Sky): https://openai.com/index/openai-acquires-software-applications-incorporated/
- [P17] GPT-6 Astra: https://openai.com/index/gpt-6-astra/
- [P18] Previewing Ultrafast: https://openai.com/index/previewing-ultrafast/
- [P19] Advancing computer use with Ironclad: https://openai.com/index/advancing-computer-use-with-ironclad/
- [P20] OpenAI product release notes: https://openai.com/products/release-notes/
- [P21] OSWorld 2.0 benchmark site: https://osworld-v2.xlang.ai/

### Secondary: press, community, analysis

- [S1] TechCrunch: https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use/
- [S2] VentureBeat: https://venturebeat.com/orchestration/openai-unveils-skydive-a-persistent-audio-visual-agent-that-controls-your-entire-computer-by-voice-in-near-realtime
- [S3] Help Net Security: https://www.helpnetsecurity.com/2026/12/15/openai-skydive-chatgpt-feature/
- [S4] CNBC: https://www.cnbc.com/2026/12/14/openai-rolls-out-skydive-lets-users-control-computer-by-talking-to-it.html
- [S5] PYMNTS: https://www.pymnts.com/news/artificial-intelligence/2026/openais-skydive-lets-users-talk-ai-through-desktop-tasks/
- [S6] The Next Web (cites Bloomberg): https://thenextweb.com/news/openai-skydive-chatgpt-mac-computer-use-voice
- [S7] DataCamp: https://www.datacamp.com/blog/openai-skydive
- [S8] MacStories: https://www.macstories.net/stories/openais-skydive-redefines-computer-use-again/
- [S9] Platformer: https://platformer.news/openais-skydive-feels-like-the-future
- [S10] 9to5Mac, launch: https://9to5mac.com/2026/12/14/openai-launches-skydive-a-new-way-to-control-your-mac-by-voice-with-chatgpt/
- [S11] 9to5Mac, teaser: https://9to5mac.com/2026/12/14/openai-teases-mysterious-livestream-announcement-today-dive-in/
- [S12] Thurrott: https://www.thurrott.com/a-i/344919/openais-new-skydive-feature-lets-chatgpt-users-control-their-mac-by-voice
- [S13] Reuters explainer (via Investing.com): https://www.investing.com/news/stock-market-news/explainerwhat-is-openais-skydive-and-how-does-it-let-chatgpt-run-your-computer-5088532
- [S14] 36Kr Europe (cost analysis): https://eu.36kr.com/en/p/4113369868633858
- [S15] AgentsPulse tutorial: https://agentspulse.github.io/tutorials/openai-skydive/
- [S16] Latent Space AINews (aggregated X posts, including @juberti, @giffmana, @scaling01): https://latent.space/p/ainews-template-substack-style-6ccd999f58f86e89/
- [S17] Hacker News thread 50895017: https://news.ycombinator.com/item?id=50895017
- [S18] PCWorld, ChatGPT desktop computer use (July 2026): https://www.pcworld.com/article/3190769/chatgpt-can-now-control-your-whole-desktop-i-tested-it-with-chess.html
- [S19] Freefall (walidboulanouar, open-source macOS alternative): https://github.com/walidboulanouar/freefall
- [S20] freefall (colonelpanic8, unofficial Skydive client), README and protocol notes: https://github.com/colonelpanic8/freefall and https://github.com/colonelpanic8/freefall/blob/main/docs/protocol.md
- [S21] ToolAI article on the colonelpanic8 client: https://www.toolai.io/info/freefall-brings-openai-skydive-to-linux-windows-and-android-ahead-of-official-ports
- [S22] DeskDive: https://github.com/lymvista/DeskDive
- [S23] GitHub topic "skydive-alternative": https://github.com/topics/skydive-alternative
- [S27] ChatGPT Atlas announcement (search-result summary only, not fetched): https://openai.com/index/introducing-chatgpt-atlas/

### Not accessible or only seen in search snippets

| Source | Status | URL |
|---|---|---|
| Quartz | HTTP 403 | https://qz.com/how-chatgpt-went-from-text-chatbot-to-skydive-desktop-control |
| Axios | HTTP 403; content via [S5] | https://www.axios.com/2026/12/15/openai-skydive-review-future-computing |
| Bloomberg | HTTP 403; content via [S6] | https://www.bloomberg.com/news/articles/2026-12-14/openai-s-skydive-will-let-users-control-computers-by-voice-at-human-speed |
| Fast Company | HTTP 403 | https://www.fastcompany.com/91658001/openai-skydive-ai-model-release |
| Cybernews | HTTP 403; snippet only | https://cybernews.com/ai-news/skydive-alternative-freefall/ |
| Codename X post | snippet only, unverified | https://x.com/ai_for_success/status/2132526125385683185 |
| YouTube demo pages | descriptions unreadable | e.g. https://www.youtube.com/watch?v=CsWoyImeWEs |
