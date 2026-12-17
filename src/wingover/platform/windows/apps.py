"""Launching applications, documents and URLs by friendly name.

Resolution order: allow-listed URL/URI schemes → folders / documents →
built-in aliases (English + pt-BR) → App Paths registry → PATH → Start Menu
shortcuts (fuzzy) → Store/UWP apps from ``Get-StartApps`` (fuzzy).

Safety: nothing here passes model-provided text to a shell. Executables and
scripts are only started when found by name in the places above — never from
an arbitrary path — and only allow-listed URI schemes are opened (schemes
such as ``ms-msdt:`` or ``search-ms:`` have been abused for code execution).
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import winreg
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ALLOWED_SCHEMES = {
    "http", "https", "mailto", "ms-settings", "calculator", "ms-screenclip", "ms-photos",
    "microsoft-edge", "ms-clock", "ms-windows-store", "outlookcal", "ms-paint",
}  # fmt: skip
EXECUTABLE_EXTS = {
    ".exe", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi",
    ".msp", ".scr", ".hta", ".cpl", ".lnk", ".url", ".pif", ".jar", ".appref-ms", ".application",
    ".reg", ".inf", ".msc", ".psm1", ".dll", ".sys", ".settingcontent-ms", ".library-ms", ".diagcab",
}  # fmt: skip

# Friendly names -> fixed targets. Keys are normalised (lower case, no accents).
ALIASES: dict[str, str] = {
    "notepad": "notepad.exe", "bloco de notas": "notepad.exe", "bloco-de-notas": "notepad.exe",
    "calculator": "calc.exe", "calculadora": "calc.exe", "calc": "calc.exe",
    "explorer": "explorer.exe", "file explorer": "explorer.exe", "explorador de arquivos": "explorer.exe",
    "explorador": "explorer.exe", "arquivos": "explorer.exe",
    "paint": "mspaint.exe", "mspaint": "mspaint.exe",
    "settings": "ms-settings:", "configuracoes": "ms-settings:", "configuracoes do windows": "ms-settings:",
    "snipping tool": "snippingtool.exe", "ferramenta de captura": "snippingtool.exe",
    "terminal": "wt.exe", "windows terminal": "wt.exe",
    "powershell": "powershell.exe", "cmd": "cmd.exe", "prompt de comando": "cmd.exe",
    "task manager": "taskmgr.exe", "gerenciador de tarefas": "taskmgr.exe",
    "edge": "msedge.exe", "microsoft edge": "msedge.exe",
    "chrome": "chrome.exe", "google chrome": "chrome.exe",
    "firefox": "firefox.exe",
    "word": "winword.exe", "excel": "excel.exe", "powerpoint": "powerpnt.exe", "outlook": "outlook.exe",
    "vscode": "code", "vs code": "code", "visual studio code": "code",
    "power bi": "PBIDesktop.exe", "power bi desktop": "PBIDesktop.exe",
    "wordpad": "write.exe", "relogio": "ms-clock:", "clock": "ms-clock:",
    "loja": "ms-windows-store:", "microsoft store": "ms-windows-store:",
}  # fmt: skip
# Known user folders (they follow OneDrive redirection). Only these exact shell: names are allowed.
SHELL_FOLDERS = {
    f.casefold(): f
    for f in ("shell:Downloads", "shell:Personal", "shell:My Pictures", "shell:My Music", "shell:My Video",
              "shell:Desktop", "shell:Profile")
}  # fmt: skip
BROWSER_NAMES = {"browser", "navegador", "web browser", "navegador web", "internet", "default browser"}


class LaunchError(Exception):
    pass


@dataclass
class Launched:
    target: str  # what was started (exe name, shortcut name, AUMID, URL)
    kind: str  # url | document | folder | alias | app_paths | path | start_menu | store_app | browser

    def __str__(self) -> str:
        return f"{self.kind}: {self.target}"


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.strip().casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[\s_]+", " ", t)
    return t.strip(" .\"'")


def _startfile(target: str) -> None:
    os.startfile(target)  # noqa: S606 - ShellExecute 'open' on a validated target


def _scheme(target: str) -> str | None:
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.\-]{1,30}):", target)
    if not m or re.match(r"^[a-zA-Z]:[\\/]", target):  # drive letter, not a scheme
        return None
    return m.group(1).lower()


# --- registry / start menu lookups -------------------------------------------------
def _app_paths(exe: str) -> str | None:
    name = exe if exe.lower().endswith(".exe") else exe + ".exe"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{name}") as k:
                val, _ = winreg.QueryValueEx(k, None)
                path = os.path.expandvars(str(val).strip('"'))
                if Path(path).exists():
                    return path
        except OSError:
            continue
    return None


def default_browser_exe() -> str | None:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
        ) as k:
            prog_id, _ = winreg.QueryValueEx(k, "ProgId")
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{prog_id}\shell\open\command") as k:
            cmd, _ = winreg.QueryValueEx(k, None)
    except OSError:
        return None
    m = re.match(r'^\s*"([^"]+)"', cmd) or re.match(r"^\s*(\S+)", cmd)
    return m.group(1) if m and Path(m.group(1)).exists() else None


def _start_menu_dirs() -> list[Path]:
    dirs = []
    for env in ("PROGRAMDATA", "APPDATA"):
        base = os.environ.get(env)
        if base:
            dirs.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return [d for d in dirs if d.exists()]


_shortcuts_cache: tuple[float, dict[str, Path]] | None = None
_store_cache: tuple[float, dict[str, str]] | None = None
_cache_lock = threading.Lock()
_CACHE_TTL = 300.0
_refreshing: set[str] = set()


def _stale(cache: tuple[float, Any] | None, name: str, refresh: Callable[[], Any]) -> Any | None:
    """Fresh cache -> value; expired cache -> old value now, rebuilt in the background; none -> None."""
    with _cache_lock:
        if cache is None:
            return None
        if time.monotonic() - cache[0] >= _CACHE_TTL and name not in _refreshing:
            _refreshing.add(name)

            def run() -> None:
                try:
                    refresh()
                finally:
                    with _cache_lock:
                        _refreshing.discard(name)

            threading.Thread(target=run, name=f"refresh-{name}", daemon=True).start()
        return cache[1]


def start_menu_shortcuts() -> dict[str, Path]:
    cached = _stale(_shortcuts_cache, "shortcuts", _scan_shortcuts)
    return cached if cached is not None else _scan_shortcuts()


def _scan_shortcuts() -> dict[str, Path]:
    global _shortcuts_cache
    found: dict[str, Path] = {}
    for d in _start_menu_dirs():
        for p in d.rglob("*.lnk"):
            name = normalise(p.stem)
            if "uninstall" in name or "desinstalar" in name:
                continue
            found.setdefault(name, p)
    with _cache_lock:
        _shortcuts_cache = (time.monotonic(), found)
    return found


def store_apps() -> dict[str, str]:
    """Name -> AppUserModelID for Start-menu apps (incl. Store/UWP), via Get-StartApps."""
    cached = _stale(_store_cache, "store", _scan_store_apps)
    return cached if cached is not None else _scan_store_apps()


def _scan_store_apps() -> dict[str, str]:
    global _store_cache
    apps: dict[str, str] = {}
    try:
        # Fixed command line: no caller-provided text is ever interpolated.
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )  # fmt: skip
        data = json.loads(out.stdout or "[]")
        if isinstance(data, dict):
            data = [data]
        for item in data:
            name, aumid = item.get("Name"), item.get("AppID")
            if name and aumid:
                apps.setdefault(normalise(name), aumid)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    with _cache_lock:
        _store_cache = (time.monotonic(), apps)
    return apps


def is_known_name(target: str) -> bool:
    """True when ``target`` names an app/folder exactly (never scans: uses only indexes already built)."""
    raw = target.strip()
    key = normalise(raw)
    if raw.casefold() in SHELL_FOLDERS or key in BROWSER_NAMES or key in ALIASES:
        return True
    with _cache_lock:
        caches = [c[1] for c in (_shortcuts_cache, _store_cache) if c is not None]
    return any(key in c for c in caches)


def best_match(query: str, names: list[str], cutoff: float = 0.72) -> str | None:
    """Exact > prefix/substring (whole words) > fuzzy ratio."""
    q = normalise(query)
    if not q:
        return None
    if q in names:
        return q
    words = [n for n in names if re.search(rf"(^|\s){re.escape(q)}(\s|$)", n)]
    if words:
        return min(words, key=len)
    subs = [n for n in names if q in n]
    if subs:
        return min(subs, key=len)
    close = difflib.get_close_matches(q, names, n=1, cutoff=cutoff)
    return close[0] if close else None


# --- launching -----------------------------------------------------------------------
def resolve(target: str) -> tuple[str, str]:
    """Resolve ``target`` to (thing to ShellExecute, kind) without launching it."""
    raw = target.strip().strip('"')
    if not raw:
        raise LaunchError("nothing to open")
    if raw.casefold() in SHELL_FOLDERS:
        return SHELL_FOLDERS[raw.casefold()], "shell_folder"
    scheme = _scheme(raw)
    if scheme:
        if scheme not in ALLOWED_SCHEMES:
            raise LaunchError(f"URI scheme '{scheme}:' is not allowed")
        return raw, "url"
    if re.match(r"^(www\.)[\w\-]+\.[a-z]{2,}", raw, re.I):
        return "https://" + raw, "url"

    p = Path(os.path.expandvars(os.path.expanduser(raw)))
    if p.is_absolute() and p.exists():
        if p.is_dir():
            return str(p), "folder"
        if p.suffix.lower() in EXECUTABLE_EXTS:
            raise LaunchError("refusing to start an executable or script by path; use its app name")
        return str(p), "document"

    key = normalise(raw)
    if key in BROWSER_NAMES:
        exe = default_browser_exe()
        if exe:
            return exe, "browser"
        return "https://www.bing.com", "url"
    if key in ALIASES:
        alias = ALIASES[key]
        if alias.endswith(":"):
            return alias, "alias"
        resolved = _app_paths(alias) or shutil.which(alias)
        return (resolved or alias), "alias"

    if re.fullmatch(r"[\w.\- ]+", raw):
        exe = _app_paths(raw)
        if exe:
            return exe, "app_paths"
        which = shutil.which(raw)
        if which and Path(which).suffix.lower() == ".exe":
            return which, "path"

    shortcuts = start_menu_shortcuts()
    m = best_match(raw, list(shortcuts))
    if m:
        return str(shortcuts[m]), "start_menu"
    apps = store_apps()
    m = best_match(raw, list(apps))
    if m:
        return f"shell:AppsFolder\\{apps[m]}", "store_app"
    raise LaunchError(f"could not find an app named {raw!r}")


def launch(target: str) -> Launched:
    """Open an app/document/folder/URL. Returns what was launched."""
    thing, kind = resolve(target)
    try:
        if kind in {"store_app", "shell_folder"}:
            subprocess.Popen(["explorer.exe", thing])
        else:
            _startfile(thing)
    except OSError as exc:
        raise LaunchError(f"failed to open {target!r}: {exc.strerror or exc}") from exc
    shown = thing if kind in {"url", "alias", "store_app", "shell_folder"} else Path(thing).name
    return Launched(shown, kind)
