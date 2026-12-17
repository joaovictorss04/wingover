"""Tool registry: the actions the agent can take on the computer.

Each tool has a pydantic argument model (validated before anything runs), a
base risk level, a one-line human summary (shown in approvals/history) and a
handler that runs on the automation thread and returns a :class:`ToolResult`
including a *verification* of the effect whenever one is observable.
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from wingover.core.cancellation import CancelToken
from wingover.platform.base import DesktopBackend, UIElement, WindowInfo
from wingover.providers.base import ImagePart, ToolSpec
from wingover.security.policy import PermissionPolicy, PolicyError
from wingover.security.redact import redact
from wingover.security.risk import Risk

if TYPE_CHECKING:
    from wingover.vision.observation import Observer


@dataclass
class ToolResult:
    ok: bool
    output: str
    verified: bool | None = None
    evidence: str = ""
    images: list[ImagePart] = field(default_factory=list)
    untrusted: bool = False  # True when output contains observed content
    data: dict[str, Any] = field(default_factory=dict)

    def for_model(self) -> str:
        status = "ok" if self.ok else "failed"
        ver = {True: "verified", False: "NOT verified", None: "unverifiable"}[self.verified]
        head = f"[{status}; {ver}]"
        if self.evidence:
            head += f" {self.evidence}"
        return f"{head}\n{self.output}".strip()


@dataclass
class ToolContext:
    desktop: DesktopBackend
    policy: PermissionPolicy
    observer: Observer
    cancel: CancelToken
    language: str = "pt-BR"
    own_pid: int = field(default_factory=os.getpid)


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


Handler = Callable[[Any, ToolContext], ToolResult]


@dataclass
class ToolDef:
    name: str
    description: str
    args: type[Args]
    risk: Risk
    handler: Handler
    summary: Callable[[Any], str]
    targets_window: bool = True  # app allow/block lists apply to the foreground app

    def spec(self) -> ToolSpec:
        schema = self.args.model_json_schema()
        schema.pop("title", None)
        for prop in schema.get("properties", {}).values():
            prop.pop("title", None)
        schema.setdefault("properties", {})
        schema["additionalProperties"] = False
        return ToolSpec(self.name, self.description, schema)

    def parse(self, raw: dict[str, Any]) -> Args:
        return self.args.model_validate(raw or {})


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}

    def add(self, tool: ToolDef) -> None:
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDef | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def specs(self, include: set[str] | None = None) -> list[ToolSpec]:
        return [t.spec() for n, t in self._tools.items() if include is None or n in include]

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self._tools.values())


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _norm(s: str) -> str:
    return " ".join((s or "").split()).casefold()


def _element(ctx: ToolContext, element_id: int) -> UIElement:
    el = ctx.observer.element(element_id)
    if el is None:
        raise PolicyError(
            f"element [{element_id}] is not in the latest observation; call observe_screen first"
        )
    return el


def _target_window(ctx: ToolContext) -> WindowInfo | None:
    return ctx.observer.target_window()


def _find_window(ctx: ToolContext, query: str) -> WindowInfo:
    return find_window(ctx.desktop, ctx.own_pid, query)


def find_window(desktop: DesktopBackend, own_pid: int, query: str) -> WindowInfo:
    """The window a title substring, process name or ``#id`` refers to (raises PolicyError if none)."""
    q = query.strip()
    wins = [w for w in desktop.list_windows() if w.pid != own_pid and w.visible and w.title]
    if q.startswith("#"):
        try:
            hwnd = int(q[1:], 0)
        except ValueError as exc:
            raise PolicyError(f"bad window id {q}") from exc
        for w in wins:
            if w.hwnd == hwnd:
                return w
        raise PolicyError(f"no window with id {q}")
    qn = _norm(q)
    exact = [w for w in wins if _norm(w.title) == qn]
    partial = [w for w in wins if qn in _norm(w.title) or qn in _norm(w.process_name)]
    found = exact or partial
    if not found:
        raise PolicyError(f"no open window matches {query!r}; call list_windows")
    return found[0]


def _fingerprint(ctx: ToolContext) -> tuple[str, str, bytes]:
    fg = ctx.desktop.foreground_window()
    focused = None
    try:
        focused = ctx.desktop.focused_element()
    except Exception:
        focused = None
    thumb = b""
    try:
        if fg is not None and not fg.minimized:
            thumb = ctx.observer.thumbnail(fg)
    except Exception:
        thumb = b""
    return (
        fg.title if fg else "",
        f"{focused.control_type}:{focused.name}:{focused.value[:80]}" if focused else "",
        thumb,
    )


def _changed(before: tuple[str, str, bytes], after: tuple[str, str, bytes]) -> tuple[bool, str]:
    parts = []
    if before[0] != after[0]:
        parts.append(f'foreground window is now "{after[0]}"')
    if before[1] != after[1]:
        parts.append("focus changed")
    if before[2] and after[2] and before[2] != after[2]:
        from wingover.vision.change import thumb_difference

        diff = thumb_difference(before[2], after[2])
        if diff > 0.004:
            parts.append(f"screen changed ({diff:.1%} of pixels)")
    return (bool(parts), "; ".join(parts) if parts else "no visible change detected")


def _post_state(ctx: ToolContext) -> str:
    fg = ctx.desktop.foreground_window()
    if fg is None:
        return ""
    return f'Foreground: "{fg.title}" ({fg.process_name})'


def _wait_for(pred: Callable[[], bool], cancel: CancelToken, timeout: float, step: float = 0.15) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        cancel.sleep(step)
    return pred()


def _screen_point(ctx: ToolContext, x: int, y: int) -> tuple[int, int]:
    return ctx.observer.to_screen(x, y)


# ---------------------------------------------------------------------------
# argument models
# ---------------------------------------------------------------------------


class ObserveArgs(Args):
    detail: Literal["auto", "elements", "screenshot", "full"] = Field(
        "auto", description="elements = accessibility tree only (cheap); screenshot/full add an image"
    )
    window: str | None = Field(None, description="title substring or #id; default = foreground window")


class NoArgs(Args):
    pass


class FocusArgs(Args):
    window: str = Field(description="window title substring, process name, or #id from list_windows")


class OpenAppArgs(Args):
    name: str = Field(
        description='app name ("notepad", "bloco de notas", "excel"), path, or URI', max_length=300
    )


class OpenUrlArgs(Args):
    url: str = Field(description="http(s) URL to open in the default browser", max_length=2000)


class ClickElementArgs(Args):
    element_id: int = Field(description="element id from the latest observation")
    button: Literal["left", "right", "middle"] = "left"
    double: bool = False


class ClickPointArgs(Args):
    x: int = Field(description="x in pixels of the LATEST SCREENSHOT")
    y: int = Field(description="y in pixels of the LATEST SCREENSHOT")
    button: Literal["left", "right", "middle"] = "left"
    double: bool = False


class TypeArgs(Args):
    text: str = Field(max_length=20000)
    element_id: int | None = Field(None, description="focus this element first (optional)")
    clear_first: bool = Field(False, description="select all and replace existing text")
    press_enter: bool = False


class KeysArgs(Args):
    keys: str = Field(description='key chord, e.g. "ctrl+s", "alt+tab", "enter", "win+d", "ctrl+shift+esc"')
    repeat: int = Field(1, ge=1, le=20)


class ScrollArgs(Args):
    direction: Literal["up", "down", "left", "right"]
    amount: int = Field(3, ge=1, le=50, description="wheel notches")
    element_id: int | None = None
    x: int | None = Field(None, description="screenshot x (optional)")
    y: int | None = Field(None, description="screenshot y (optional)")


class DragArgs(Args):
    from_element: int | None = None
    to_element: int | None = None
    from_x: int | None = None
    from_y: int | None = None
    to_x: int | None = None
    to_y: int | None = None


class SetValueArgs(Args):
    element_id: int
    value: str = Field(max_length=20000)


class ElementActionArgs(Args):
    element_id: int
    action: Literal["invoke", "toggle", "expand", "collapse", "select", "focus", "scroll_into_view"]


class WindowActionArgs(Args):
    window: str = Field(description="title substring or #id")
    action: Literal["minimize", "maximize", "restore", "close", "move", "resize"]
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None


class PathArgs(Args):
    path: str = Field(max_length=1000)


class WriteFileArgs(Args):
    path: str = Field(max_length=1000)
    content: str = Field(max_length=2_000_000)
    overwrite: bool = False


class MoveArgs(Args):
    source: str = Field(max_length=1000)
    destination: str = Field(max_length=1000)


class CommandArgs(Args):
    command: str = Field(max_length=2000)


class WaitArgs(Args):
    seconds: float = Field(1.0, ge=0.1, le=15.0)


class FetchArgs(Args):
    url: str = Field(max_length=2000)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------


def h_observe(a: ObserveArgs, ctx: ToolContext) -> ToolResult:
    hwnd = _find_window(ctx, a.window).hwnd if a.window else None
    obs = ctx.observer.observe(detail=a.detail, hwnd=hwnd)
    return ToolResult(True, obs.text, verified=True, images=[obs.image] if obs.image else [], untrusted=True)


def h_list_windows(_a: NoArgs, ctx: ToolContext) -> ToolResult:
    wins = [w for w in ctx.desktop.list_windows() if w.pid != ctx.own_pid and w.visible and w.title]
    fg = ctx.desktop.foreground_window()
    lines = []
    for w in wins[:40]:
        flag = " (foreground)" if fg and w.hwnd == fg.hwnd else ""
        flag += " (minimized)" if w.minimized else ""
        lines.append(f"#{w.hwnd:#x} {w.title!r} — {w.process_name}{flag}")
    return ToolResult(True, "\n".join(lines) or "no windows", verified=True, untrusted=True)


def h_focus(a: FocusArgs, ctx: ToolContext) -> ToolResult:
    w = _find_window(ctx, a.window)
    ctx.policy.check_app(w.process_name)
    ok = ctx.desktop.focus_window(w.hwnd)
    fg = ctx.desktop.foreground_window()
    verified = bool(fg and fg.hwnd == w.hwnd)
    return ToolResult(ok and verified, f'focused "{w.title}"', verified=verified, evidence=_post_state(ctx))


def h_open_app(a: OpenAppArgs, ctx: ToolContext) -> ToolResult:
    lowered = a.name.lower()
    for blocked in ctx.policy.s.blocked_apps:
        stem = blocked.lower().removesuffix(".exe").removesuffix(".msc")
        if stem and stem in lowered:
            raise PolicyError(f"{a.name} is on the blocked-apps list")
    before = {w.hwnd for w in ctx.desktop.list_windows()}
    launched = ctx.desktop.launch(a.name)
    new: list[WindowInfo] = []

    def appeared() -> bool:
        nonlocal new
        new = [
            w
            for w in ctx.desktop.list_windows()
            if w.hwnd not in before and w.visible and w.title and w.pid != ctx.own_pid
        ]
        return bool(new)

    seen = _wait_for(appeared, ctx.cancel, timeout=8.0)
    fg = ctx.desktop.foreground_window()
    if seen:
        return ToolResult(True, f"launched {launched}; new window: {new[0].short}", verified=True)
    # Single-instance apps may reuse an existing window: accept a foreground change.
    return ToolResult(
        True,
        f"launched {launched}; no new window detected (the app may reuse an existing window)",
        verified=None,
        evidence=f'foreground: "{fg.title}"' if fg else "",
    )


def h_open_url(a: OpenUrlArgs, ctx: ToolContext) -> ToolResult:
    u = urlparse(a.url.strip())
    if u.scheme not in {"http", "https"} or not u.netloc:
        raise PolicyError("only http(s) URLs can be opened")
    before = _fingerprint(ctx)
    ctx.desktop.launch(a.url.strip())
    ctx.cancel.sleep(1.2)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(True, f"opened {u.netloc}", verified=changed or None, evidence=why)


def h_click_element(a: ClickElementArgs, ctx: ToolContext) -> ToolResult:
    el = _element(ctx, a.element_id)
    before = _fingerprint(ctx)
    used = "mouse"
    if a.button == "left" and not a.double and "Invoke" in el.patterns and not el.offscreen:
        try:
            if ctx.desktop.element_action(a.element_id, "invoke"):
                used = "UI Automation Invoke"
        except Exception:
            used = "mouse"
    if used == "mouse":
        x, y = el.center
        ctx.desktop.click(x, y, a.button, 2 if a.double else 1)
    ctx.cancel.sleep(0.25)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(
        True,
        f'clicked [{a.element_id}] {el.control_type} "{el.name}" via {used}',
        verified=True if changed else None,
        evidence=why,
    )


def h_click_point(a: ClickPointArgs, ctx: ToolContext) -> ToolResult:
    x, y = _screen_point(ctx, a.x, a.y)
    before = _fingerprint(ctx)
    ctx.desktop.click(x, y, a.button, 2 if a.double else 1)
    ctx.cancel.sleep(0.25)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(True, f"clicked at screen ({x},{y})", verified=True if changed else None, evidence=why)


def h_type(a: TypeArgs, ctx: ToolContext) -> ToolResult:
    if a.element_id is not None:
        el = _element(ctx, a.element_id)
        if el.is_password:
            raise PolicyError("refusing to type into a password field")
        if not ctx.desktop.element_action(a.element_id, "focus"):
            x, y = el.center
            ctx.desktop.click(x, y)
        ctx.cancel.sleep(0.1)
    focused = ctx.desktop.focused_element()
    if focused is not None and focused.is_password:
        raise PolicyError("refusing to type into a password field")
    if a.clear_first:
        ctx.desktop.press_keys("ctrl+a")
        ctx.desktop.press_keys("delete")
    # Type in chunks so an emergency stop interrupts long text within ~one chunk.
    for i in range(0, len(a.text), 48):
        ctx.cancel.raise_if_cancelled()
        ctx.desktop.type_text(a.text[i : i + 48])
    if a.press_enter:
        ctx.desktop.press_keys("enter")
    ctx.cancel.sleep(0.15)
    after = ctx.desktop.focused_element()
    verified: bool | None = None
    evidence = ""
    if after is not None and after.value:
        tail = _norm(a.text)[-60:]
        verified = tail in _norm(after.value)
        evidence = "text found in focused field" if verified else "focused field does not contain the text"
    elif a.element_id is not None:
        value = ctx.desktop.element_value(a.element_id)
        if value is not None:
            verified = _norm(a.text)[-60:] in _norm(value)
            evidence = "text found in target field" if verified else "target field does not contain the text"
    return ToolResult(True, f"typed {len(a.text)} characters", verified=verified, evidence=evidence)


def h_keys(a: KeysArgs, ctx: ToolContext) -> ToolResult:
    before = _fingerprint(ctx)
    for _ in range(a.repeat):
        ctx.desktop.press_keys(a.keys)
        ctx.cancel.sleep(0.05)
    ctx.cancel.sleep(0.25)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(True, f"pressed {a.keys} x{a.repeat}", verified=True if changed else None, evidence=why)


def h_scroll(a: ScrollArgs, ctx: ToolContext) -> ToolResult:
    if a.element_id is not None:
        x, y = _element(ctx, a.element_id).center
    elif a.x is not None and a.y is not None:
        x, y = _screen_point(ctx, a.x, a.y)
    else:
        w = _target_window(ctx) or ctx.desktop.foreground_window()
        if w is None:
            raise PolicyError("no window to scroll")
        x, y = (w.rect[0] + w.rect[2]) // 2, (w.rect[1] + w.rect[3]) // 2
    dy = {"up": a.amount, "down": -a.amount}.get(a.direction, 0)
    dx = {"right": a.amount, "left": -a.amount}.get(a.direction, 0)
    before = _fingerprint(ctx)
    ctx.desktop.scroll(x, y, dx=dx, dy=dy)
    ctx.cancel.sleep(0.3)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(
        True, f"scrolled {a.direction} {a.amount}", verified=True if changed else None, evidence=why
    )


def h_drag(a: DragArgs, ctx: ToolContext) -> ToolResult:
    def point(eid: int | None, x: int | None, y: int | None, label: str) -> tuple[int, int]:
        if eid is not None:
            return _element(ctx, eid).center
        if x is not None and y is not None:
            return _screen_point(ctx, x, y)
        raise PolicyError(f"drag needs {label}_element or {label}_x/{label}_y")

    x1, y1 = point(a.from_element, a.from_x, a.from_y, "from")
    x2, y2 = point(a.to_element, a.to_x, a.to_y, "to")
    before = _fingerprint(ctx)
    ctx.desktop.drag(x1, y1, x2, y2)
    ctx.cancel.sleep(0.3)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(
        True, f"dragged ({x1},{y1})→({x2},{y2})", verified=True if changed else None, evidence=why
    )


def h_set_value(a: SetValueArgs, ctx: ToolContext) -> ToolResult:
    el = _element(ctx, a.element_id)
    if el.is_password:
        raise PolicyError("refusing to fill a password field")
    ok = ctx.desktop.set_value(a.element_id, a.value)
    value = ctx.desktop.element_value(a.element_id)
    verified = None if value is None else _norm(value) == _norm(a.value)
    return ToolResult(ok, f'set value of [{a.element_id}] "{el.name}"', verified=verified)


def h_element_action(a: ElementActionArgs, ctx: ToolContext) -> ToolResult:
    el = _element(ctx, a.element_id)
    before = _fingerprint(ctx)
    ok = ctx.desktop.element_action(a.element_id, a.action)
    ctx.cancel.sleep(0.25)
    changed, why = _changed(before, _fingerprint(ctx))
    return ToolResult(
        ok,
        f'{a.action} on [{a.element_id}] "{el.name}"',
        verified=True if (ok and changed) else None,
        evidence=why,
    )


def h_window_action(a: WindowActionArgs, ctx: ToolContext) -> ToolResult:
    w = _find_window(ctx, a.window)
    ctx.policy.check_app(w.process_name)
    rect = None
    if a.action in {"move", "resize"}:
        left, top, right, bottom = w.rect
        nx = a.x if a.x is not None else left
        ny = a.y if a.y is not None else top
        nw = a.width if a.width is not None else right - left
        nh = a.height if a.height is not None else bottom - top
        rect = (nx, ny, nx + nw, ny + nh)
    ok = ctx.desktop.window_action(w.hwnd, a.action, rect)
    ctx.cancel.sleep(0.3)
    after = {x.hwnd: x for x in ctx.desktop.list_windows()}
    verified: bool | None = None
    if a.action == "close":
        verified = w.hwnd not in after
    elif a.action == "minimize":
        verified = bool(after.get(w.hwnd) and after[w.hwnd].minimized)
    elif a.action == "maximize":
        verified = bool(after.get(w.hwnd) and after[w.hwnd].maximized)
    return ToolResult(ok, f'{a.action} "{w.title}"', verified=verified)


def h_list_dir(a: PathArgs, ctx: ToolContext) -> ToolResult:
    p = ctx.policy.resolve_path(a.path, must_exist=True)
    if not p.is_dir():
        raise PolicyError("not a folder")
    rows = []
    for child in sorted(p.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))[:300]:
        size = "" if child.is_dir() else f" ({child.stat().st_size} bytes)"
        rows.append(("[dir] " if child.is_dir() else "") + child.name + size)
    return ToolResult(True, "\n".join(rows) or "(empty folder)", verified=True, untrusted=True)


def h_read_file(a: PathArgs, ctx: ToolContext) -> ToolResult:
    p = ctx.policy.resolve_path(a.path, must_exist=True)
    if p.stat().st_size > 2_000_000:
        raise PolicyError("file too large to read (2 MB limit)")
    text = p.read_text(encoding="utf-8", errors="replace")
    red = redact(text)
    note = f"\n[redacted: {red.counts}]" if red.changed else ""
    return ToolResult(True, red.text[:60_000] + note, verified=True, untrusted=True)


def h_write_file(a: WriteFileArgs, ctx: ToolContext) -> ToolResult:
    p = ctx.policy.resolve_path(a.path)
    if p.exists() and not a.overwrite:
        raise PolicyError("file exists; set overwrite=true to replace it")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(a.content, encoding="utf-8")
    verified = p.read_text(encoding="utf-8") == a.content
    return ToolResult(True, f"wrote {len(a.content)} characters to {p.name}", verified=verified)


def h_make_dir(a: PathArgs, ctx: ToolContext) -> ToolResult:
    p = ctx.policy.resolve_path(a.path)
    p.mkdir(parents=True, exist_ok=True)
    return ToolResult(True, f"folder ready: {p.name}", verified=p.is_dir())


def h_move(a: MoveArgs, ctx: ToolContext) -> ToolResult:
    src = ctx.policy.resolve_path(a.source, must_exist=True)
    dst = ctx.policy.resolve_path(a.destination)
    if dst.exists() and dst.is_dir():
        dst = dst / src.name
    if dst.exists():
        raise PolicyError("destination already exists")
    shutil.move(str(src), str(dst))
    return ToolResult(True, f"moved {src.name} → {dst.name}", verified=dst.exists() and not src.exists())


def _recycle(path: Path) -> bool:
    """Send to the Recycle Bin (recoverable) via SHFileOperationW."""
    if os.name != "nt":
        return False

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("wFunc", ctypes.c_uint),
            ("pFrom", ctypes.c_wchar_p),
            ("pTo", ctypes.c_wchar_p),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", ctypes.c_int),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    fo_delete, fof_allowundo, fof_noconfirmation, fof_silent, fof_noerrorui = 3, 0x40, 0x10, 0x4, 0x400
    op = SHFILEOPSTRUCTW()
    op.wFunc = fo_delete
    op.pFrom = str(path) + "\0"
    op.fFlags = fof_allowundo | fof_noconfirmation | fof_silent | fof_noerrorui
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))  # type: ignore[attr-defined]
    return rc == 0 and not op.fAnyOperationsAborted


def h_delete(a: PathArgs, ctx: ToolContext) -> ToolResult:
    p = ctx.policy.resolve_path(a.path, must_exist=True)
    for base in ctx.policy.s.allowed_dirs:
        if p == Path(base).resolve():
            raise PolicyError("refusing to delete an allowed root folder")
    ok = _recycle(p)
    return ToolResult(ok, f"moved {p.name} to the Recycle Bin", verified=not p.exists())


def h_command(a: CommandArgs, ctx: ToolContext) -> ToolResult:
    ctx.policy.check_command(a.command)
    cwd = ctx.policy.s.allowed_dirs[0] if ctx.policy.s.allowed_dirs else None
    proc = subprocess.run(  # noqa: S602 - allowlisted, chaining rejected by policy
        a.command,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout + ("\n" + proc.stderr if proc.stderr else ""))[-20_000:]
    return ToolResult(
        proc.returncode == 0, f"exit code {proc.returncode}\n{redact(out).text}", untrusted=True
    )


def h_system_info(_a: NoArgs, ctx: ToolContext) -> ToolResult:
    import psutil

    vm = psutil.virtual_memory()
    lines = [
        f"OS: {platform.system()} {platform.release()} ({platform.version()})",
        f"CPU: {psutil.cpu_count(logical=True)} logical cores, {psutil.cpu_percent(interval=0.2):.0f}% used",
        f"RAM: {vm.total / 2**30:.1f} GB total, {vm.percent:.0f}% used",
        f"Local time: {time.strftime('%Y-%m-%d %H:%M')}",
    ]
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if bat is not None:
        lines.append(f"Battery: {bat.percent:.0f}% {'charging' if bat.power_plugged else 'on battery'}")
    disk = psutil.disk_usage(os.environ.get("SYSTEMDRIVE", "C:") + "\\")
    lines.append(f"System disk: {disk.free / 2**30:.0f} GB free of {disk.total / 2**30:.0f} GB")
    lines.append(f"Monitors: {len(ctx.desktop.monitors())}")
    return ToolResult(True, "\n".join(lines), verified=True)


def h_wait(a: WaitArgs, ctx: ToolContext) -> ToolResult:
    ctx.cancel.sleep(a.seconds)
    return ToolResult(True, f"waited {a.seconds:.1f}s", verified=True, evidence=_post_state(ctx))


def h_fetch(a: FetchArgs, ctx: ToolContext) -> ToolResult:
    import ipaddress
    import socket

    import httpx

    u = urlparse(a.url.strip())
    if u.scheme not in {"http", "https"} or not u.hostname:
        raise PolicyError("only http(s) URLs")
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except OSError as exc:
        raise PolicyError(f"cannot resolve {u.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise PolicyError("refusing to fetch private/local network addresses")
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": "Wingover/0.1"}) as client:
        r = client.get(a.url.strip())
    text = r.text
    if "html" in r.headers.get("content-type", ""):
        from wingover.vision.htmltext import html_to_text

        text = html_to_text(text)
    return ToolResult(r.is_success, f"HTTP {r.status_code}\n{text[:30_000]}", verified=True, untrusted=True)


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------


def _trim(s: str, n: int = 60) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def build_registry() -> ToolRegistry:
    r = ToolRegistry()
    add = r.add
    add(
        ToolDef(
            "observe_screen",
            "Look at the screen: foreground window, numbered UI elements (accessibility "
            "tree) and optionally a screenshot with numbered marks. Use before acting when unsure.",
            ObserveArgs,
            Risk.LOW,
            h_observe,
            lambda a: f"observe screen ({a.detail})",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "list_windows",
            "List open windows with ids.",
            NoArgs,
            Risk.LOW,
            h_list_windows,
            lambda a: "list windows",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "focus_window",
            "Bring a window to the foreground.",
            FocusArgs,
            Risk.LOW,
            h_focus,
            lambda a: f"switch to {_trim(a.window)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "open_app",
            "Open an application by name (pt-BR or English), path or URI.",
            OpenAppArgs,
            Risk.LOW,
            h_open_app,
            lambda a: f"open {_trim(a.name)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "open_url",
            "Open a web page in the default browser. For searches use e.g. "
            "https://www.bing.com/search?q=... or https://duckduckgo.com/?q=...",
            OpenUrlArgs,
            Risk.LOW,
            h_open_url,
            lambda a: f"open {_trim(a.url, 80)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "click_element",
            "Click a UI element by its id from the latest observation (preferred over coordinates).",
            ClickElementArgs,
            Risk.LOW,
            h_click_element,
            lambda a: f"click element [{a.element_id}]" + (" (double)" if a.double else ""),
        )
    )
    add(
        ToolDef(
            "click_point",
            "Click at a point given in pixels of the latest screenshot (use only when the "
            "element has no id).",
            ClickPointArgs,
            Risk.LOW,
            h_click_point,
            lambda a: f"click at ({a.x},{a.y})",
        )
    )
    add(
        ToolDef(
            "type_text",
            "Type text into the focused field (or the given element). Never use for passwords.",
            TypeArgs,
            Risk.LOW,
            h_type,
            lambda a: f'type "{_trim(a.text, 50)}"' + (" + Enter" if a.press_enter else ""),
        )
    )
    add(
        ToolDef(
            "press_keys",
            "Press a keyboard shortcut or key.",
            KeysArgs,
            Risk.LOW,
            h_keys,
            lambda a: f"press {a.keys}" + (f" ×{a.repeat}" if a.repeat > 1 else ""),
        )
    )
    add(
        ToolDef(
            "scroll",
            "Scroll the mouse wheel over an element, point or the active window.",
            ScrollArgs,
            Risk.LOW,
            h_scroll,
            lambda a: f"scroll {a.direction} {a.amount}",
        )
    )
    add(
        ToolDef(
            "drag",
            "Drag from one element/point to another.",
            DragArgs,
            Risk.MODERATE,
            h_drag,
            lambda a: "drag and drop",
        )
    )
    add(
        ToolDef(
            "set_value",
            "Set the text value of an editable element directly (fast, reliable).",
            SetValueArgs,
            Risk.LOW,
            h_set_value,
            lambda a: f'set [{a.element_id}] to "{_trim(a.value, 50)}"',
        )
    )
    add(
        ToolDef(
            "element_action",
            "Invoke, toggle, expand/collapse, select or focus an element.",
            ElementActionArgs,
            Risk.LOW,
            h_element_action,
            lambda a: f"{a.action} element [{a.element_id}]",
        )
    )
    add(
        ToolDef(
            "window_action",
            "Minimize, maximize, restore, close, move or resize a window.",
            WindowActionArgs,
            Risk.LOW,
            h_window_action,
            lambda a: f"{a.action} window {_trim(a.window)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "list_dir",
            "List a folder (only inside the user's allowed folders).",
            PathArgs,
            Risk.LOW,
            h_list_dir,
            lambda a: f"list folder {_trim(a.path)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "read_file",
            "Read a text file (only inside allowed folders).",
            PathArgs,
            Risk.MODERATE,
            h_read_file,
            lambda a: f"read {_trim(a.path)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "write_file",
            "Create or overwrite a text file (only inside allowed folders).",
            WriteFileArgs,
            Risk.MODERATE,
            h_write_file,
            lambda a: f"write {_trim(a.path)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "make_dir",
            "Create a folder (only inside allowed folders).",
            PathArgs,
            Risk.MODERATE,
            h_make_dir,
            lambda a: f"create folder {_trim(a.path)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "move_path",
            "Move or rename a file/folder (inside allowed folders).",
            MoveArgs,
            Risk.MODERATE,
            h_move,
            lambda a: f"move {_trim(a.source)} → {_trim(a.destination)}",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "delete_path",
            "Move a file/folder to the Recycle Bin (inside allowed folders).",
            PathArgs,
            Risk.HIGH,
            h_delete,
            lambda a: f"delete {_trim(a.path)} (Recycle Bin)",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "run_command",
            "Run a pre-approved local command (allowlist only).",
            CommandArgs,
            Risk.HIGH,
            h_command,
            lambda a: f"run `{_trim(a.command, 70)}`",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "system_info",
            "Get basic system information (OS, CPU, RAM, battery, disk, time).",
            NoArgs,
            Risk.LOW,
            h_system_info,
            lambda a: "read system info",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "wait",
            "Wait for the UI to update.",
            WaitArgs,
            Risk.LOW,
            h_wait,
            lambda a: f"wait {a.seconds:.1f}s",
            targets_window=False,
        )
    )
    add(
        ToolDef(
            "web_fetch",
            "Download a public web page as text (faster than the browser for reading).",
            FetchArgs,
            Risk.LOW,
            h_fetch,
            lambda a: f"fetch {_trim(a.url, 80)}",
            targets_window=False,
        )
    )
    return r


def validation_message(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:6]:
        loc = ".".join(str(x) for x in err.get("loc", ()))
        parts.append(f"{loc}: {err.get('msg')}")
    return "invalid arguments: " + "; ".join(parts)
