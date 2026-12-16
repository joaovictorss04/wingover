# Tooling vetting: CodeGraph and Gitleaks (Windows 11, project-scoped use)

Date of review: 2026-12-16. Reviewer role: Security Engineer. Nothing was installed or executed.

Evidence labels: **CONFIRMED** (checked directly in code, registry or API data), **INFERRED** (strong deduction from evidence), **HYPOTHESIS** (plausible, not verified), **UNKNOWN**.

## Method and what was touched

- Read-only `gh api`, `gh release`, `gh issue` and `gh search` calls; `npm view`; npm registry attestation endpoint; OSV.dev API (public package names and versions only); nodejs.org SHASUMS; winget-pkgs manifests on GitHub.
- Downloaded without running scripts (`npm pack --ignore-scripts`), each into its own empty folder, then extracted with `tar` and read:
  - `@colbymchenry/codegraph@1.6.7` (645 KB tarball). It holds only a launcher shim, an SDK re-export, type declarations and the README. It contains no application code.
  - `@colbymchenry/codegraph-win32-x64@1.6.7` (56 MB tarball, 277 MB unpacked, about 330 MB on disk with the tarball). This is where the real code is, so it had to be read to answer the questions. Its contents are described in section 1.4.
  - `gitleaks_8.30.1_checksums.txt` (999 bytes, a text file).
- Static inspection only: grep, string extraction, PE import listing, and `Get-AuthenticodeSignature`, which reads a signature without running the file. No downloaded code was run.

---

# TOOL 1: CodeGraph

## 1.1 Which project is canonical

**Canonical: `github.com/colbymchenry/codegraph`, npm `@colbymchenry/codegraph`.** CONFIRMED by these links:
- npm `repository` = `git+https://github.com/colbymchenry/codegraph.git`, maintainer `colbymchenry`. It is published by "GitHub Actions" through OIDC trusted publishing.
- npm SLSA provenance for both packages points to `.github/workflows/release.yml` in that repo, commit `a9ca3998…`. The `v1.6.7` tag (`1dd70eb2…`, equal to the npm `gitHead`) is one commit ahead of that, and the extra commit changes only `CHANGELOG.md`.
- The sha512 values in the provenance subjects match the registry `dist.integrity` and the tarballs downloaded here.

Similarly named projects:

| Project | What it is | Suitable? |
|---|---|---|
| `colbymchenry/codegraph` (npm `@colbymchenry/codegraph`) | TypeScript and tree-sitter code graph stored in local SQLite, with an MCP server for Claude Code and 17 other agents | **Yes, this is the target** |
| npm `codegraph` (unscoped, 2024, different maintainer) | Unrelated old package | **No**. Typo or confusion risk, so always use the scoped name |
| npm `codegraph-cli` (2026-01, placeholder repo URL `your-org/...`) | Unrelated and low quality | **No** |
| `pmgarg/cgraphy` (0 stars, last push 2026-07) | Small Python MCP code-graph experiment | No: unmaintained, no track record |
| `JudiniLabs/mcp-code-graph`, now `diffbot/mcp-code-graph` (MIT, last push 2025-11) | "Deep Graph MCP by CodeGPT". It queries graphs held in a CodeGPT account or on deepgraph.co | **No** for private or local use, because the graphs are hosted in a cloud service (CONFIRMED from its README) |
| crates.io `codegraph`, `codegraph-rust`, `codegraph-python` (anvanster) | Rust libraries | No: libraries, not a Claude Code tool |
| `Jakedismo/codegraph-rust` (no license), `sunerpy/codegraph-rust` (MIT) | Separate Rust GraphRAG or SQLite implementations | No: different projects. Jakedismo has no license |
| `CodeGraphContext/CodeGraphContext` (MIT, Python, graph DB) | Different MCP code-graph tool | Possible alternative, not vetted here |
| `codegraph-ai/CodeGraph` (Apache-2.0), `optave/ops-codegraph-tool` (Apache-2.0), `xnuinside/codegraph` (Python dependency visualiser) | Unrelated projects with the same name | Not the target |

## 1.2 Repository facts (CONFIRMED, 2026-12-16)

- Owner and author: `colbymchenry` (Colby Mchenry), a GitHub account since 2016.
- License: **MIT**. The actual `LICENSE` file reads "Copyright (c) 2026 Colby Mchenry". The bundled third-party dependencies are MIT, plus `tree-sitter-wasms`, which is Unlicense.
- Created 2026-01-18. Last push 2026-12-13. 80,273 stars, 5,363 forks, 368 open issues and PRs. npm downloads: about 204k per week for the main package and about 14k per week for win32-x64.
- Releases: v1.6.7 (Latest, 2026-11-30), v1.6.6 (2026-11-30), v1.6.5 (2026-11-28), v1.6.4 (2026-11-20), v1.6.3 (2026-11-17).
- Contributors: `colbymchenry` has 1,927 commits. The next are github-actions[bot] (35), inth3shadows (26), maxmilian (21) and omonien (16). **The project depends on a single person** (INFERRED).
- No published GitHub Security Advisories. There is no SECURITY.md in the repo root or in `.github`.

Open security-relevant issues:

- **#3731 "Possible Supply Chain Exploit" (OPEN, 2026-12-09).** A user on Windows 11 with v1.6.2 reports that CodeGraph touched password "bait" files. The report has no detail. A contributor reproduced the setup on Linux with strace and found no access to decoy files outside the project. The only hosts contacted were `telemetry.getcodegraph.com`, `github.com` and `api.github.com`. The only child process was `git`. The contributor also confirmed that npm provenance matches, that the bundled `node.exe` is identical to the nodejs.org file, and that the release zip matches npm. **The Windows native kernel was not tested.** No maintainer response yet. An earlier similar report (#686) was closed as a Norton "browser data protection" false positive. Status: **UNKNOWN / unresolved**. See 1.4 for this review's static analysis of the kernel.
- **#1367 "Security Review Log" (OPEN, 0 replies).** Third-party review of v1.4.1. Findings that still apply to 1.6.7:
  - (High) The MCP `projectPath` parameter lets the agent query any other CodeGraph-indexed project on disk, so there is no isolation between workspaces. CONFIRMED still present in the 1.6.7 tool schema.
  - (Medium) Indexing follows symlinks that point outside the project root. CONFIRMED: `allowSymlinkEscape: true` is still used in `extraction/index.js`.
  - (Medium) The standalone installer and self-update do not verify artifacts. CONFIRMED for `install.ps1` and the Windows `codegraph upgrade` path: neither has a SHA256 check.
  - (Medium) Windows upgrade can inject commands through the version string. INFERRED to be still present: `npm` is run through `cmd.exe /c` with the version joined into the string. Low practical risk, because the value comes from the user.
  - The picomatch finding is fixed: version 4.0.7 is bundled.
- **#1868 (OPEN):** GDPR and ePrivacy concerns about default-on telemetry with a persistent `machine_id`.

## 1.3 npm facts (CONFIRMED)

`@colbymchenry/codegraph@1.6.7`:
- Versions: 0.1.0 (2026-01-18) to 1.6.7 (2026-11-30). dist-tag latest = 1.6.7.
- Maintainers: `colbymchenry`. Publisher: GitHub Actions (OIDC).
- `dist.integrity`: `sha512-A3k8VPDF8T5bpVHuLVzpWvBgl3Hh4avvWlFYo6jY7CAEZ7Qcx1fFVvN/aFkPAEIRpFlkr7fs0v3R6yHRx0bNgw==`
- `dist.shasum`: `f87e78ebdf49b4fca9d7efe7857de8af1c526fed`. Both values were re-computed locally on the tarball and match.
- Registry signatures and an SLSA v1 provenance attestation are present.
- **scripts: none.** There is no `preinstall`, `install` or `postinstall`. There is also no `engines` field and no `dependencies` field.
- `bin`: `{ "codegraph": "npm-shim.js" }`. `main`: `npm-sdk.js`.
- `optionalDependencies`: `@colbymchenry/codegraph-{darwin,linux,win32}-{x64,arm64}@1.6.7`. npm installs only the one that matches the OS and CPU, using the `os` and `cpu` fields.

`@colbymchenry/codegraph-win32-x64@1.6.7`:
- integrity `sha512-3sJog6gH6Dn/aQgK6Fus7pbH0r8+jGCzIIjpiRDyTWZFs4CJ0MX/zD9LS3fmzA2rTyc4UfropvSHCIV20dPHWw==`, shasum `412f6783568691a1bb1aa3b362779b10afca09f0`. Both match locally.
- 1,678 files, 277 MB unpacked. **No scripts.** It has provenance from the same workflow.

Notes:
- The nested `lib/package.json` inside the bundle declares `"preuninstall": "node dist/bin/uninstall.js"`. That script would remove CodeGraph entries from every agent's global config. **npm does not run it**, because that `package.json` is not an installed package (INFERRED from npm lifecycle semantics). It is dormant, and harmless as published.
- The `lib/package.json` `engines` is `node >=20 <25`. The CLI refuses Node 25 or later and Node below 20 (CONFIRMED in `bin/codegraph.js`). This does not matter in practice, because the work runs on the bundled Node.

## 1.4 What the win32-x64 platform package contains, and is it required?

**Yes, it is required on Windows x64.** The main package is a thin launcher. `npm-shim.js` resolves `@colbymchenry/codegraph-win32-x64/node.exe` and runs `lib/dist/bin/codegraph.js` with it. Without the platform package, the shim tries to **download the bundle from GitHub Releases into `~/.codegraph/bundles`**. That download fetches `SHA256SUMS` from the same release on a best-effort basis, and it can be blocked with `CODEGRAPH_NO_DOWNLOAD=1`.

Contents (CONFIRMED):

| Item | Size | Nature | Verification |
|---|---|---|---|
| `node.exe` | 93.9 MB | **Bundled official Node.js 24.22.1 runtime** | Authenticode **Valid**, signer "OpenJS Foundation". SHA256 `d702daa8…40e5` is **byte-identical** to `win-x64/node.exe` in nodejs.org `v24.22.1/SHASUMS256.txt` |
| `lib/kernel/codegraph-kernel.node` | 37.7 MB | **Native N-API addon** (Rust, napi-rs plus tree-sitter grammars). Built from `codegraph-kernel/` in the repo | **Not Authenticode-signed.** Covered only by the npm provenance of the whole package. SHA256 `d771ffad…6f3c` |
| `lib/dist/**` | about 4 MB of JS | Compiled TypeScript application: CLI, MCP server, installer, telemetry, viewer UI | Readable and was reviewed |
| `lib/dist/extraction/wasm/*.wasm` and `lib/node_modules/tree-sitter-wasms/out/*.wasm` | most of the rest | Tree-sitter grammars compiled to WebAssembly | Sandboxed WASM |
| `lib/node_modules/` | small | Production dependencies: `@clack/prompts`, `@clack/core`, `commander`, `fast-string-*`, `fast-wrap-ansi`, `ignore`, `jsonc-parser`, `picomatch@4.0.7`, `sisteransi`, `tree-sitter-wasms@0.1.13`, `web-tree-sitter@0.25.10` | OSV: no known vulnerabilities in any of these versions |
| `bin/codegraph(.cmd)` | tiny | Launchers | n/a |

Static analysis of the native kernel (INFERRED, medium-high confidence):
- The PE import table lists only `KERNEL32`, `VCRUNTIME140`, the UCRT api-sets, `bcryptprimitives` (Rust random numbers), `dbghelp` (backtraces) and `ntdll`.
- There are **no** network DLLs (`ws2_32`, `winhttp`, `wininet`), no `advapi32` and no `shell32`. There are no imports of `CreateFileW`, `ReadFile`, `FindFirstFile` or `CreateProcess`.
- `GetProcAddress` and `LoadLibrary` resolve only `napi_*` symbols and the usual Rust standard-library helpers (`WaitOnAddress` and similar).
- So the kernel appears to parse buffers handed to it by the JS layer and cannot open files or sockets by itself. Dynamic resolution cannot be fully ruled out by static analysis.
- It can be turned off completely with `CODEGRAPH_KERNEL=0`. Every call site is guarded (CONFIRMED), so the addon is never loaded and the slower pure-WASM parser is used.

Other bundle facts:
- **No native code is built at install time.** There is no node-gyp, no prebuild-install and no better-sqlite3. SQLite is Node's built-in `node:sqlite` (CONFIRMED).
- **The bundled Node is behind on security releases.** 1.6.7 ships Node 24.22.1. nodejs.org lists 24.22.3 (2026-11-10) and 24.24.0 (2026-12-07) as **security** releases (CONFIRMED). Impact is limited, because CodeGraph only listens on a local named pipe and an optional `127.0.0.1` viewer (INFERRED).

## 1.5 What the interactive installer modifies

`npx @colbymchenry/codegraph` with no arguments, or a bare `codegraph`, **launches the installer** (CONFIRMED: `process.argv.length === 2` calls `runInstaller()`). `codegraph install` runs the same flow.

Interactive defaults (CONFIRMED in `installer/index.js`):
1. A multi-select of agents, with **every detected agent pre-selected**. Targets include Claude Code, Cursor, Codex, Gemini, Copilot (VS Code, CLI, JetBrains), opencode, Windsurf, Kiro, Qwen, Hermes, Antigravity, Bob, Droid, DeepSeek Harness, Grok, Kimi, Qoder and Pi.
2. "Install the codegraph CLI on your PATH?" (default **Yes**). This runs `npm install -g @colbymchenry/codegraph`.
3. "All projects or just this one?" (default **global**).
4. "Auto-allow CodeGraph commands?" (default **Yes**). This adds the wildcard `mcp__codegraph__*` to `permissions.allow`.
5. "Share anonymous usage stats?" (default **Yes**).
6. Prompt hook (default **Yes**). This adds a Claude Code `UserPromptSubmit` hook, `codegraph.cmd prompt-hook`.
7. A CodeGraph Pro beta-waitlist prompt (default Yes). It POSTs your email to `getcodegraph.com/api/waitlist` only if you type an email.
8. A telemetry flush.

With `--yes` the defaults are: global, all detected agents, auto-allow on, prompt hook on, and the telemetry default left on.

Files the Claude Code target writes (CONFIRMED in `installer/targets/claude.js`):

| Scope | MCP entry | Permissions / hooks | Instructions |
|---|---|---|---|
| global | **`~/.claude.json`** → `mcpServers.codegraph = {type:"stdio", command:"codegraph", args:["serve","--mcp"], alwaysLoad:true}` (or under `CLAUDE_CONFIG_DIR`) | **`~/.claude/settings.json`**: `permissions.allow += "mcp__codegraph__*"`; `hooks.UserPromptSubmit += codegraph.cmd prompt-hook`; removes its own legacy hooks | **`~/.claude/CLAUDE.md`**: adds a `<!-- CODEGRAPH_START -->…<!-- CODEGRAPH_END -->` block |
| local | `./.mcp.json` (and removes a legacy `./.claude.json` entry) | `./.claude/settings.json` | `./.claude/CLAUDE.md` |

How the writes are done:
- JSON files are fully re-serialised with `JSON.stringify` and written atomically.
- A file that cannot be parsed is **overwritten** after a `.backup` copy is made.
- The CLAUDE.md change is a marker block appended to the existing file.

Other agents' configs are also changed when they are selected. Examples: `~/.cursor/mcp.json`, `~/.codex/config.toml` plus `hooks.json` plus `AGENTS.md`, `~/.gemini/settings.json` plus `GEMINI.md`, VS Code `mcp.json`, `~/.codeium/windsurf/mcp_config.json`, and the opencode config plus `AGENTS.md`.

Other side effects:
- The standalone `install.ps1` (the README's main Windows path, `irm … | iex`) **prepends a folder to your user PATH**. It installs to `%LOCALAPPDATA%\codegraph` and does **no checksum verification** (CONFIRMED).
- **`codegraph upgrade` automatically runs `codegraph install --refresh`.** This rewrites every agent surface it finds already configured, both global and local, including a project `.mcp.json` that contains a `codegraph` key (CONFIRMED). On Windows standalone installs it downloads and expands the zip with no hash check.
- `codegraph init` installs git hooks (`post-commit`, `post-merge`, `post-checkout`) **only** when file watching is disabled (`CODEGRAPH_NO_WATCH=1` or a WSL `/mnt` drive). With `--yes` it then installs them without asking (CONFIRMED).

## 1.6 Can it be used without the global installer? Yes (CONFIRMED)

- `codegraph init` and `index` create and fill `.codegraph/` only. They do **not** touch agent configs, CLAUDE.md or Claude Code permissions. The only writes outside the project are under `~/.codegraph/`.
- All query commands work standalone.
- `codegraph install --print-config claude --location local` prints the MCP snippet with **no file writes**.
- A hand-written project `.mcp.json` that runs `serve --mcp` is enough.

CLI commands (CONFIRMED):
- `init [path]` (`--local-only`, `-y`, `-f`), `uninit`, `index`, `sync`, `status`
- `query <search>`, `explore <query…>`, `context <task…>`, `node [name]`, `files`
- `callers <symbol>`, `callees <symbol>`, `impact <symbol>`, `implementations <symbol>`, `affected [files…]`, `cycles`
- `daemon`, `ui` (alias `web`, a local viewer on 127.0.0.1), `unlock`
- `install`, `uninstall`, `telemetry [on|off|status]`, `upgrade`, `version`
- Hidden: `serve --mcp` (`--no-watch`, `--no-telemetry`, `-p`) and `prompt-hook`

MCP tools (CONFIRMED):
- Exposed by default: **only `codegraph_explore`**.
- Available through `CODEGRAPH_MCP_TOOLS=…`: `codegraph_search`, `codegraph_callers`, `codegraph_callees`, `codegraph_impact`, `codegraph_node` (which also reads whole files "instead of Read"), `codegraph_status` and `codegraph_files`.
- Every tool accepts an optional absolute `projectPath`.

Safety notes for the MCP server:
- File reads go through `validatePathWithinRoot` (a realpath check inside the project root).
- Only indexed files are returned, and `.gitignore`d files are not indexed.
- YAML and properties values are withheld ("values may be secrets").
- The README says CodeGraph refuses system folders and `~/.ssh`, `~/.gnupg`, `~/.aws` and `~/.config` as project roots. The code has a matching `SENSITIVE_HOME_DIRS` list.
- **Caveat (INFERRED):** `codegraph_explore` returns verbatim source, so it can hand Claude content from indexed files that a Claude Code `Read(...)` deny rule would block. Keep secrets out of tracked source, or exclude paths in `codegraph.json`.

## 1.7 Network calls, telemetry and data sent

Every outbound endpoint found in the JS (CONFIRMED by grep for URLs, `fetch`, `https`):

| Endpoint | When | Data | Off-switch |
|---|---|---|---|
| `https://telemetry.getcodegraph.com/v1/events` | **On by default (opt-out).** Daily rollups are flushed after init, index, sync and upgrade, by the MCP server every 6 hours, and at exit | Envelope: random UUID `machine_id`, version, OS, arch, Node major, CI flag, container flag. Events: install (agents, scope), index (language names, file-count bucket, duration bucket), usage_rollup (command or tool **names**, counts, errors, MCP client name and version), uninstall. **No code, paths or symbol names** (CONFIRMED in `telemetry/index.js`, which matches TELEMETRY.md) | `CODEGRAPH_TELEMETRY=0`, `DO_NOT_TRACK=1`, `codegraph telemetry off`, `serve --mcp --no-telemetry` |
| `https://api.github.com/repos/colbymchenry/codegraph/releases/latest` | Update check, at most once a day | Version request only | `CODEGRAPH_NO_UPDATE_CHECK=1` or `DO_NOT_TRACK=1` |
| `https://github.com/colbymchenry/codegraph/releases/download/...` | Shim self-heal if the platform package is missing; `codegraph upgrade` | Download | `CODEGRAPH_NO_DOWNLOAD=1`; do not run `upgrade` |
| `https://getcodegraph.com/api/waitlist` | Installer beta prompt, only if you enter an email | Your email | Do not use the installer |

- No PostHog, Sentry or other analytics SDKs were found.
- The `ui` viewer binds to `127.0.0.1` (CONFIRMED).
- The MCP daemon uses a Windows named pipe, `\\.\pipe\codegraph-<hash>` (CONFIRMED). It can be disabled with `CODEGRAPH_NO_DAEMON=1`.
- The description "100% local" is **misleading** while telemetry is on by default (INFERRED).

## 1.8 Index storage

- Per project: `<project>/.codegraph/codegraph.db` (SQLite through `node:sqlite`, WAL mode), plus a `.codegraph/.gitignore` containing `*` and `!.gitignore`. `--local-only` makes that `.gitignore` ignore itself too (CONFIRMED).
- File paths in the database are stored **relative to the project root** (`path.relative(rootDir, …)`). INFERRED; not every metadata key was checked.
- Per user: `~/.codegraph/` holds `telemetry.json`, `telemetry-queue.jsonl`, `update-check.json`, `beta-signup.json`, `daemon.key`, and `daemons/<hash>.json`. The daemon records **contain the absolute project root path** (CONFIRMED). The folder may also hold `bundles/` (self-heal).
- `CODEGRAPH_DIR` renames the per-project folder. WSL automatically uses `.codegraph-wsl` for projects on a Windows drive.

## 1.9 Languages, Windows support and Node requirements

- Languages (CONFIRMED from the extension map): **Python, TypeScript, TSX, JavaScript, JSX**, Go, Rust, Java, Kotlin, C, C++, C#, Objective-C, PHP, Ruby, Swift, Scala, Dart, Lua, Luau, R, Erlang, Nix, Pascal, VB.NET, COBOL, CFML, Terraform, Solidity, Svelte, Vue, Astro, Razor, Liquid, Twig, ArkTS, XML, YAML.
- Windows: **supported** for x64 and arm64.
- Known open Windows issues:
  - **#3632**: `git` child processes flash console windows and steal focus.
  - **#3662**: the MCP server keeps a worktree's index open, so `git worktree remove` fails.
  - **#3137**: a watchdog kill and respawn loop under memory exhaustion can exhaust system commit and crash other apps (reported on v1.2.0).
- Recently fixed Windows issues: an `0xC0000005` crash on init, Node abort at exit, and PowerShell 7 upgrade failures.
- Antivirus or "browser data protection" alerts have been reported before (#686, a false positive) and again in #3731 (unresolved).
- Node: you need any Node only to launch the shim. The app runs on the **bundled Node 24.22.1**. Using the SDK in-process needs Node 22.5 or later. The CLI blocks Node 25 or later.

## 1.10 Dependency risk

- JS runtime dependencies (12 packages): OSV shows **no known vulnerabilities** at these versions (CONFIRMED by querying OSV.dev).
- Rust kernel (`Cargo.lock` at v1.6.7, 72 registry crates): OSV flags **`serde_json 1.0.150`** under RUSTSEC-2026-0649, -0650 (stack overflow on untrusted input) and -0659, all fixed in 1.0.156 or 1.0.157. Exploitability in this kernel is **UNKNOWN**. HYPOTHESIS: low, because the kernel parses source code, not attacker-supplied JSON.
- Bundled Node 24.22.1 is missing 2 Node security releases (see 1.4).
- CI actions in `release.yml` are pinned to major tags, not commit SHAs. This is a minor supply-chain weakness (CONFIRMED).
- Positive points: OIDC trusted publishing, npm provenance, GitHub artifact attestations for release bundles (`gh attestation verify` works; 1 attestation found for `codegraph-win32-x64.zip`), and a `SHA256SUMS` release asset.

## 1.11 Recommendation: project-scoped install on Windows that leaves Claude Code's global settings alone

Verdict: **acceptable with mitigations.** Pin 1.6.7, never run the installer or `upgrade`, disable telemetry and network fallbacks, and consider `CODEGRAPH_KERNEL=0` until #3731 is resolved.

Run from the project root in PowerShell, with no admin rights:

```powershell
# 1. Private tools folder, kept out of git
New-Item -ItemType Directory -Force .tools\codegraph | Out-Null
'{ "name": "local-codegraph-tools", "private": true }' | Set-Content -Encoding ascii .tools\codegraph\package.json
Add-Content .git\info\exclude "`n.tools/`n.codegraph/`n.mcp.json"

# 2. Exact-version install, no lifecycle scripts, official registry, then verify signatures and provenance
npm install --prefix .tools\codegraph --save-exact --ignore-scripts --no-fund --registry=https://registry.npmjs.org "@colbymchenry/codegraph@1.6.7"
Push-Location .tools\codegraph; npm audit signatures; Pop-Location
# Check that package-lock.json integrity equals the sha512 values in section 1.3

# 3. Turn off telemetry, update checks and download fallback (this session plus a persisted opt-out)
$env:CODEGRAPH_TELEMETRY='0'; $env:DO_NOT_TRACK='1'; $env:CODEGRAPH_NO_UPDATE_CHECK='1'; $env:CODEGRAPH_NO_DOWNLOAD='1'
$env:CODEGRAPH_KERNEL='0'   # optional: never load the unsigned native addon
.\.tools\codegraph\node_modules\.bin\codegraph.cmd telemetry off
.\.tools\codegraph\node_modules\.bin\codegraph.cmd telemetry status

# 4. Build the index (writes only .codegraph/ and ~/.codegraph/)
.\.tools\codegraph\node_modules\.bin\codegraph.cmd init --local-only
.\.tools\codegraph\node_modules\.bin\codegraph.cmd status
.\.tools\codegraph\node_modules\.bin\codegraph.cmd explore "SomeSymbol"
```

`.mcp.json` at the project root. The server key is deliberately **not** `codegraph`, so that `install --refresh` and `upgrade` never match it and rewrite it:

```json
{
  "mcpServers": {
    "codegraph-project": {
      "type": "stdio",
      "command": "node",
      "args": [
        ".tools/codegraph/node_modules/@colbymchenry/codegraph/npm-shim.js",
        "serve", "--mcp", "--no-telemetry"
      ],
      "env": {
        "CODEGRAPH_TELEMETRY": "0",
        "DO_NOT_TRACK": "1",
        "CODEGRAPH_NO_UPDATE_CHECK": "1",
        "CODEGRAPH_NO_DOWNLOAD": "1",
        "CODEGRAPH_KERNEL": "0"
      }
    }
  }
}
```

Using the snippet:
- The relative path assumes Claude Code is started from the project root (INFERRED). Otherwise use an absolute path.
- Approve the project server when Claude Code asks. Do **not** set `enableAllProjectMcpServers`, and do **not** add `mcp__codegraph*` to any allow list. Approve individual calls, or approve per project in project-local settings only.

Rules for ongoing use:
- **Never run** `npx @colbymchenry/codegraph`, a bare `codegraph`, `codegraph install`, `codegraph upgrade`, or `irm …install.ps1 | iex`.
- To upgrade: change the pinned version, re-run step 2, read the CHANGELOG, then run `codegraph index`.
- After setup, check that nothing global changed. This should return nothing:

  ```powershell
  Select-String -Path $HOME\.claude.json, $HOME\.claude\settings.json, $HOME\.claude\CLAUDE.md -Pattern codegraph -ErrorAction SilentlyContinue
  ```

- Optional: watch the first `init` with Sysinternals Process Monitor, filtered on the CodeGraph `node.exe`, to confirm it reads only files inside the project. Avoid symlinks or junctions that point outside the repo, because indexing follows them.
- To remove: run `codegraph uninit`, then delete `.tools\codegraph`, `.mcp.json` and `~/.codegraph\`.

---

# TOOL 2: Gitleaks

All facts below are CONFIRMED unless marked otherwise.

- Repo `github.com/gitleaks/gitleaks`. License **MIT** ("Copyright (c) 2019 Zachary Rice"). 31.8k stars. Last push 2026-12-09.
- **Latest stable release: v8.30.1, published 2026-03-21** by `zricethezav`. No newer tags exist. Commits since then are dependabot action bumps.
- **The README states Gitleaks is "feature complete" and that future releases will be security patches only.** The author has moved to **Betterleaks** (`betterleaks/betterleaks`, MIT, v2.0.2 on 2026-12-15).
- Windows x64 asset: **`gitleaks_8.30.1_windows_x64.zip`** (8,438,883 bytes).
  - SHA256 **`d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e`**.
  - Three independent sources agree on this hash: the release checksum file, the asset digest GitHub computed on upload, and the winget manifest.
- Checksum file: **`gitleaks_8.30.1_checksums.txt`**, in `sha256sum` format (`<hash>␠␠<filename>`). The file's own SHA256 is `061476c2…2fae`.
- **Signing: none.** There are no `.sig`, `.pem` or sigstore bundles among the assets. `.goreleaser.yml` has no `signs` section. The GitHub attestations API returns 404 for the Windows zip. `release.yml` only builds the Docker image, so the binaries appear to be built outside CI (INFERRED).
- Authenticode signing of `gitleaks.exe` is **UNKNOWN** because the zip was not downloaded. INFERRED to be unsigned, given that goreleaser has no signing step.
- Integrity therefore rests on the checksum file, which sits in the same release (the same trust root), plus GitHub's server-side asset digest.
- **winget:** package id **`Gitleaks.Gitleaks`**, version **8.30.1**, `Publisher: Gitleaks LLC`, `Author: Zachary Rice`, `License: MIT`. Type: zip containing a portable `gitleaks.exe`. The `InstallerUrl` is the official GitHub asset with the matching SHA256.
  - The manifest was submitted to `microsoft/winget-pkgs` by a community contributor, not the Gitleaks maintainer. It is official-repo but **community-maintained**.
  - Installing through winget changes the user's portable-apps PATH and may ask you to accept source agreements.
- Commands: `gitleaks git` (history), `gitleaks dir` (files), `gitleaks stdin`. `detect` and `protect` have been deprecated since 8.19.0. The pre-commit hook entry is `gitleaks git --pre-commit --redact --staged --verbose`.

## 2.1 Recommended install: official release, checksum check, project-local folder, no admin

```powershell
$ver = '8.30.1'; $dir = '.tools\gitleaks'; $zip = "gitleaks_${ver}_windows_x64.zip"
$pinned = 'd29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e'
New-Item -ItemType Directory -Force $dir | Out-Null
gh release download "v$ver" -R gitleaks/gitleaks -p $zip -p "gitleaks_${ver}_checksums.txt" -D $dir --clobber
$listed = ((Get-Content "$dir\gitleaks_${ver}_checksums.txt" | Select-String -SimpleMatch $zip).Line -split '\s+')[0]
$actual = (Get-FileHash "$dir\$zip" -Algorithm SHA256).Hash.ToLower()
if ($actual -ne $listed -or $actual -ne $pinned) { throw "SHA256 mismatch: $actual" }
Expand-Archive "$dir\$zip" -DestinationPath $dir -Force
Get-AuthenticodeSignature "$dir\gitleaks.exe" | Format-List Status,SignerCertificate
& "$dir\gitleaks.exe" version
& "$dir\gitleaks.exe" git --redact --verbose --report-path gitleaks-report.json .
& "$dir\gitleaks.exe" dir --redact --verbose .
```

Optional native git pre-commit hook, `.git/hooks/pre-commit` (Git for Windows runs it with sh):

```sh
#!/bin/sh
exec ./.tools/gitleaks/gitleaks.exe git --pre-commit --redact --staged --verbose
```

Add `.tools/` and `gitleaks-report.json` to `.git/info/exclude`. Do not commit reports.

Alternative: `winget install --id Gitleaks.Gitleaks --version 8.30.1 --exact`. This yields the same artifact with the same hash pinned in the manifest, but it is not project-local.

## 2.2 Complementary scanners

| Tool | License | Latest | Notes |
|---|---|---|---|
| **TruffleHog** (`trufflesecurity/trufflehog`) | **AGPL-3.0** | v3.100.1 (2026-11-23) | The checksum file is **cosign-signed**, keyless, by its GitHub workflow. Verify with `cosign verify-blob --certificate …pem --signature …sig --certificate-identity-regexp 'https://github\.com/trufflesecurity/trufflehog/\.github/workflows/.+' --certificate-oidc-issuer https://token.actions.githubusercontent.com`. **By default it verifies candidate secrets against provider APIs**, which sends them over the network. Use `--no-verification --no-update` for offline scans. Recommended complement |
| detect-secrets (`Yelp/detect-secrets`) | Apache-2.0 | v1.5.0 (2024-05) | Python and pip, baseline workflow. Low recent activity |
| Betterleaks (`betterleaks/betterleaks`) | MIT | v2.0.2 (2026-12-15) | Successor by the Gitleaks author. Ships `checksums.txt.sigstore.json` and a GitHub attestation. Worth evaluating as a future replacement |

---

# Red flags summary

1. **CodeGraph telemetry is on by default** (opt-out), despite the "100% local" description. No code or paths are sent.
2. **The CodeGraph installer defaults to global changes:** `~/.claude.json`, a `mcp__codegraph__*` wildcard allow in `~/.claude/settings.json`, a `UserPromptSubmit` hook, a `~/.claude/CLAUDE.md` block, `npm i -g`, and every detected agent's config. `upgrade` silently re-runs `install --refresh`.
3. **Unresolved report #3731** of CodeGraph touching bait password files on Windows. A Linux reproduction was negative. Static analysis here found no file or network imports in the native kernel. Mitigate with `CODEGRAPH_KERNEL=0` and Process Monitor.
4. **CodeGraph's native kernel is not Authenticode-signed.** The bundled Node is official and signed but **2 security releases behind**. `serde_json` in the kernel has 3 RUSTSEC advisories.
5. **CodeGraph MCP `projectPath` allows queries into other indexed projects. Indexing follows symlinks outside the root.**
6. **CodeGraph's `install.ps1` and Windows `upgrade` do not verify checksums. CodeGraph depends on a single maintainer.**
7. **Gitleaks: no signatures or attestations; feature-frozen** (security fixes only). The last release was 9 months ago.
