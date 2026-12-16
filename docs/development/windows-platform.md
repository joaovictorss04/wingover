# Windows platform backend

`wingover.platform.windows.WindowsDesktop` implements the OS-neutral
[`DesktopBackend`](../../src/wingover/platform/base.py) protocol with native Windows APIs.
`wingover.platform.fake.FakeDesktop` is an in-memory implementation for unit tests.

## Modules

| Module | APIs | Notes |
|---|---|---|
| `win32.py` | ctypes declarations (user32, kernel32, advapi32, gdi32, dwmapi, shcore) | Explicit `restype`/`argtypes` everywhere so 64-bit handles are never truncated. |
| `dpi.py` | `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)` | All coordinates are physical pixels in virtual-desktop space. Harmless if Qt set it first. |
| `windows.py` | `EnumWindows`, `QueryFullProcessImageNameW`, DWM frame bounds/cloaking, token integrity | Skips cloaked/tool/owned windows; Store apps attributed to their real process (CoreWindow child) instead of ApplicationFrameHost; `elevated` = higher integrity than us (UIPI would block input). |
| `input.py` | `SendInput` | Absolute mouse over the virtual desktop; Unicode typing (`KEYEVENTF_UNICODE`, layout-independent); chord parser; every event tagged `dwExtraInfo = 0x57494E47` ("WING"); `release_all()` for the emergency stop. |
| `uia.py` | UI Automation via comtypes (`CUIAutomation8`) | Whole subtree fetched in one call with a CacheRequest over the Control View; ranking keeps visible, interactive, named elements under the cap; values read only for text-entry controls and never for password fields or anything under one. Connection/transaction timeouts 2 s / 5 s. |
| `capture.py` | `mss` (monitors/regions), `PrintWindow(PW_RENDERFULLCONTENT)` (windows), `SetWindowDisplayAffinity` | `exclude_from_capture(hwnd)` hides **our own** windows (the overlay) from every capture API. It cannot be applied to other processes' windows. |
| `ocr.py` | `Windows.Media.Ocr` via PyWinRT | Local and free; pt-BR → en-US → user-profile fallback; small images upscaled ×2. |
| `hotkeys.py` | `RegisterHotKey` + `GetMessageW` loop on its own thread | `MOD_NOREPEAT`; clear error when a chord is already taken; clean shutdown with `WM_QUIT`. |
| `apps.py` | `ShellExecute` (`os.startfile`), App Paths registry, Start Menu `.lnk`, `Get-StartApps` | See "Launch safety". |
| `backend.py` | `WindowsDesktop`, `AutomationThread` | All calls marshalled onto one COM-MTA worker. |

## Threading and timeouts

`WindowsDesktop` methods are safe to call from any thread: UIA, input, capture and OCR run on a
single `AutomationThread` (COM MTA), so actions never interleave. A call that exceeds its timeout
(10 s default, 15 s for snapshots, 30 s for OCR) raises `TimeoutError` and the worker is replaced,
so a target app stuck inside `InvokePattern.Invoke` (e.g. a button that opens a modal dialog)
cannot freeze the agent. Because the apartment is MTA, UIA element references from the old worker
stay valid. `release_all()` is deliberately not marshalled, so the emergency stop works even when
the worker is stuck.

## Conventions

* `scroll(x, y, dx, dy)`: `dy > 0` scrolls **down**, `dx > 0` scrolls **right**, in wheel notches.
* `press_keys`: chords like `ctrl+shift+s`, `alt+f4`, `win`, sequences `ctrl+a, ctrl+c`; `plus` for
  the `+` key; a few pt-BR names (`cima`, `baixo`, `esquerda`, `direita`, `espaco`).
* Element ids are valid only for the latest snapshot of a window; `focused_element()` reuses the
  snapshot id when the element is in it.
* `set_value` tries `ValuePattern.SetValue`, then falls back to focus + Ctrl+A + typing, and verifies
  by reading the value back. It refuses password fields.
* `element_action("invoke" | "select" | "toggle")` falls back to a real click at the element centre
  when the pattern is missing.

## Launch safety

`launch(target)` never passes text to a shell. It opens:

1. URIs whose scheme is on an allowlist (`http`, `https`, `mailto`, `ms-settings`, `calculator`, …).
   Schemes abused for code execution (`ms-msdt:`, `search-ms:`, `file:` …) are refused.
2. Folders and non-executable documents given by absolute path. Executables and scripts
   (`.exe`, `.ps1`, `.bat`, `.lnk`, `.msi`, `.hta`, …) are **never** started by path.
3. Fixed aliases in English and pt-BR (`bloco de notas`, `calculadora`, `navegador` → default
   browser, `configurações` → `ms-settings:` …).
4. App Paths registry, `PATH`, Start Menu shortcuts (fuzzy), then Store/UWP apps from
   `Get-StartApps` (fixed command line, cached 5 min) via `shell:AppsFolder\<AUMID>`.

## Known limitations

* UIPI: input to elevated (administrator) windows is silently dropped by Windows; such windows are
  reported with `elevated=True` and the policy should block them.
* `SetForegroundWindow` is restricted by the foreground lock. `focus_window` tries a plain call,
  then an unassigned-key tap (0xE8, so no menu bar activation), then `AttachThreadInput`, and
  verifies the result.
* Very large accessibility trees (browsers with long pages) can take hundreds of milliseconds to
  snapshot; the cap only limits what is returned, not what is fetched.
* `PrintWindow` returns black for some GPU-composited windows; capture then falls back to cropping
  the screen, which requires the window to be visible.
* Windows Graphics Capture (yellow-border-free, per-window GPU capture) is not used yet.
* Global hotkeys with `Ctrl+Alt+<letter>` collide with AltGr characters on layouts such as pt-BR
  ABNT2; prefer chords with Space, Backspace or F-keys.

## Tests

```powershell
# unit tests (no desktop interaction)
python -m pytest tests/unit/test_platform_fake.py tests/unit/test_hotkeys_parse.py
# real desktop: drives ONLY the fixture window from tests/fixtures/fixture_app.py
$env:WINGOVER_DESKTOP_TESTS = "1"; python -m pytest tests/integration/test_windows_platform.py -s
```

Desktop tests verify that the fixture window is in the foreground before any synthetic input and
close it afterwards.

Parts of the window-ownership and password-field rules are adapted from Freefall (MIT),
`clients/windows/src/winlist.rs` and `clients/windows/src/uia.rs`.
