# ADR-0001: Python 3.12 core with PySide6 UI and native Windows APIs via ctypes/comtypes/PyWinRT

Status: accepted (2026-12-16)

## Context
We need low-latency voice, screen understanding and desktop control on Windows, a rich AI ecosystem (local STT,
VAD, local models, MCP), easy community contribution, and an idle footprint under 3% CPU / 350 MB RAM.
Options evaluated: Rust + Tauri + Python; C# + .NET + WinUI 3; C# + Python; Rust + React; C++.

## Decision
Python 3.12 (asyncio) for the core; PySide6 (Qt 6, LGPL, dynamically linked) for the overlay, tray and settings;
Windows APIs called directly through ctypes (SendInput, windows, hotkeys, DPI), comtypes (UI Automation) and PyWinRT
(OCR, OneCore TTS). Performance-critical native helpers may later be added in Rust (PyO3) behind the same contracts.

## Consequences
+ Fastest path to a working, testable agent; best access to faster-whisper, onnxruntime, MCP SDK, provider APIs.
+ All Windows integration is in `platform/windows` behind `DesktopBackend`, so a native helper can replace pieces.
- Python packaging (PyInstaller onedir/MSIX) and LGPL obligations for Qt must be handled at v1.0.
- GIL: heavy work (STT, VAD inference, UIA) runs off the event loop; audio callbacks only copy buffers.
Evidence: [research/REPORT.md](../research/REPORT.md) §14–16; Freefall's own brain is Python (CONFIRMED).
