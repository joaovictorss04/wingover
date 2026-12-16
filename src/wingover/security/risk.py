"""Risk classification of actions.

| Risk      | Example                                   | Default behaviour          |
|-----------|-------------------------------------------|----------------------------|
| LOW       | open Calculator, read the screen          | run                        |
| MODERATE  | edit a file in an allowed folder          | run, per permissions       |
| HIGH      | delete files, send messages, run commands | explicit user confirmation |
| CRITICAL  | admin/system changes, money, passwords    | blocked by default         |

Tools declare a base risk; :func:`assess` raises it from the arguments and the
current context (foreground app, focused element, window title).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    CRITICAL = 3

    @classmethod
    def parse(cls, value: str) -> Risk:
        return cls[value.upper()]

    @property
    def label(self) -> str:
        return self.name.lower()


@dataclass
class ActionContext:
    """What is known about the target of an action when it is assessed."""

    process_name: str = ""
    window_title: str = ""
    focused_is_password: bool = False
    focused_control: str = ""
    elevated_target: bool = False


@dataclass
class Assessment:
    risk: Risk
    reasons: list[str] = field(default_factory=list)

    def raise_to(self, level: Risk, reason: str) -> None:
        if level > self.risk:
            self.risk = level
        self.reasons.append(reason)


_FINANCIAL_TITLE = re.compile(
    r"(?i)\b(bank|banco|banking|internet banking|pix|payment|pagamento|checkout|carteira|wallet|"
    r"broker|corretora|crypto|bitcoin|binance|coinbase|paypal|transfer[eê]ncia|transfer|boleto|"
    r"invest|nubank|ita[uú]|bradesco|santander|caixa econ[oô]mica|banco do brasil|inter&co)\b"
)
_CREDENTIAL_TITLE = re.compile(
    r"(?i)\b(sign in|log ?in|entrar|senha|password|credential|credencial|2fa|mfa|"
    r"verification code|c[oó]digo de verifica[cç][aã]o|windows security|seguran[cç]a do windows|"
    r"user account control|controle de conta de usu[aá]rio)\b"
)
_ADMIN_PROCESSES = {
    "regedit.exe",
    "mmc.exe",
    "gpedit.msc",
    "services.msc",
    "consent.exe",
    "taskschd.msc",
    "diskmgmt.msc",
    "securityhealthui.exe",
    "systemsettings.exe",
}
_SHELL_PROCESSES = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "bash.exe"}
_MESSAGING_PROCESSES = {
    "outlook.exe",
    "olk.exe",
    "thunderbird.exe",
    "teams.exe",
    "ms-teams.exe",
    "slack.exe",
    "discord.exe",
    "whatsapp.exe",
    "telegram.exe",
    "signal.exe",
}
_DANGEROUS_TEXT = re.compile(
    r"(?i)(\brm\s+-rf\b|\bdel\s+/[sfq]|\bformat\s+[a-z]:|\bremove-item\b.*-recurse|\bshutdown\b|"
    r"\breg\s+(add|delete)\b|\bset-mppreference\b|\bnetsh\b|\bbcdedit\b|\bcipher\s+/w|"
    r"\bInvoke-WebRequest\b|\biwr\b|\bcurl\b.*\|\s*(sh|bash|iex)|\biex\b|Invoke-Expression)"
)
_SEND_KEYS = {"enter", "ctrl+enter", "alt+s", "ctrl+shift+enter"}


def assess(tool: str, base: Risk, args: dict[str, Any], ctx: ActionContext | None = None) -> Assessment:
    a = Assessment(base, [f"base risk of {tool}: {base.label}"])
    ctx = ctx or ActionContext()
    proc = ctx.process_name.lower()
    title = ctx.window_title

    if ctx.elevated_target:
        a.raise_to(Risk.CRITICAL, "target window runs elevated (administrator)")
    if proc in _ADMIN_PROCESSES:
        a.raise_to(Risk.CRITICAL, f"administrative tool in foreground ({proc})")

    is_input = tool in {"type_text", "press_keys", "set_value", "click_element", "click_point", "drag"}
    if is_input and ctx.focused_is_password and tool in {"type_text", "set_value", "press_keys"}:
        a.raise_to(Risk.CRITICAL, "focused field is a password field — Wingover never types passwords")
    if is_input and title and _FINANCIAL_TITLE.search(title):
        a.raise_to(Risk.CRITICAL, "financial or payment context detected in window title")
    if is_input and title and _CREDENTIAL_TITLE.search(title):
        a.raise_to(Risk.HIGH, "sign-in / credential / security window in foreground")

    text = " ".join(str(v) for k, v in args.items() if k in {"text", "value", "keys", "command"})
    if text and proc in _SHELL_PROCESSES and tool in {"type_text", "set_value"}:
        a.raise_to(Risk.HIGH, "typing into a command shell")
    if text and _DANGEROUS_TEXT.search(text):
        a.raise_to(Risk.CRITICAL if proc in _SHELL_PROCESSES else Risk.HIGH, "destructive command text")

    if proc in _MESSAGING_PROCESSES:
        keys = str(args.get("keys", "")).lower().replace(" ", "")
        if (tool == "press_keys" and keys in _SEND_KEYS) or (tool == "type_text" and args.get("press_enter")):
            a.raise_to(Risk.HIGH, "may send a message on the user's behalf")

    if tool == "press_keys":
        keys = str(args.get("keys", "")).lower().replace(" ", "")
        if keys in {"alt+f4", "ctrl+w", "ctrl+shift+w"}:
            a.raise_to(Risk.MODERATE, "closes a window or tab (unsaved work may be lost)")
        if keys in {"win+r", "win+x", "ctrl+shift+esc", "ctrl+alt+delete", "ctrl+alt+del"}:
            a.raise_to(Risk.HIGH, "opens a system launcher / admin surface")

    if tool == "window_action" and args.get("action") == "close":
        a.raise_to(Risk.MODERATE, "closing a window may discard unsaved work")
    return a
