"""Instant commands: simple, unambiguous requests that do not need the AI model.

"abre o explorador", "fecha as configurações", "vai para downloads",
"minimiza o chrome" are parsed with a small grammar (pt-BR and English) and
mapped to the same tools the agent uses, so policy, risk and approvals still
apply. Anything with a second clause ("… e depois …"), a pointer to the screen
("isso", "aqui") or more than a few words goes to the model as usual.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

Kind = Literal["open", "close", "minimize", "maximize", "folder"]

MAX_TARGET_WORDS = 4

_FOLDERS = {
    "downloads": "shell:Downloads", "download": "shell:Downloads",
    "documentos": "shell:Personal", "documents": "shell:Personal", "meus documentos": "shell:Personal",
    "imagens": "shell:My Pictures", "fotos": "shell:My Pictures", "pictures": "shell:My Pictures",
    "musicas": "shell:My Music", "music": "shell:My Music",
    "videos": "shell:My Video",
    "area de trabalho": "shell:Desktop", "desktop": "shell:Desktop",
}  # fmt: skip

# Spoken names -> what to search for among open windows (title or process name).
_WINDOW_ALIASES = {
    "explorador de arquivos": "explorer", "explorador": "explorer", "explorer": "explorer",
    "gerenciador de arquivos": "explorer",
    "bloco de notas": "notepad", "notepad": "notepad",
    "configuracoes": "configura", "configuracoes do windows": "configura", "settings": "settings",
    "calculadora": "calculator", "navegador": "chrome", "google": "chrome", "google chrome": "chrome",
}  # fmt: skip

_POLITE_PREFIX = re.compile(
    r"^(?:(?:ei|oi|ok|wingover|por favor|pode|voce pode|consegue|quero que voce|please|can you)\s+)+"
)
_POLITE_SUFFIX = re.compile(r"(?:\s+(?:por favor|pra mim|para mim|please|agora|now))+$")
_COMPOUND = re.compile(r"\b(e|depois|entao|tambem|mas|porque|enquanto|and|then|after)\b")
_DEICTIC = re.compile(r"\b(isso|isto|aquilo|esse|essa|este|esta|aqui|ali|la|this|that|here|it)\b")
_ARTICLE = r"(?:(?:o|a|os|as|um|uma|meu|minha|the|my)\s+)?"

_OPEN = re.compile(
    rf"^(?:abre|abra|abrir|abri|inicia|inicie|iniciar|executa|execute|open|launch|start)\s+{_ARTICLE}(.+)$"
)
_CLOSE = re.compile(rf"^(?:fecha|feche|fechar|encerra|encerre|close|quit)\s+{_ARTICLE}(.+)$")
_MIN = re.compile(rf"^(?:minimiza|minimize|minimizar)\s+{_ARTICLE}(.+)$")
_MAX = re.compile(rf"^(?:maximiza|maximize|maximizar)\s+{_ARTICLE}(.+)$")
_GOTO = re.compile(
    rf"^(?:vai|va|vamos|ir|entra|entre|navega|navegue|mostra|mostre|abre|abra|abrir|go|open)\s+"
    rf"(?:(?:para|pra|pro|na|no|em|to|into)\s+)?{_ARTICLE}"
    r"(?:(?:pasta|guia|aba|diretorio|folder)\s+)?(?:(?:de|do|da|dos|das)\s+)?(.+)$"
)
_THIS_WINDOW = re.compile(r"^(?:essa|esta|a)?\s*(?:janela|window|aba atual)$")


@dataclass(frozen=True)
class FastCommand:
    kind: Kind
    target: str  # app name, window query, or a shell: folder; "@foreground" for "this window"
    spoken: str = field(default="", compare=False)  # the target as the user said it

    def describe(self, language: str = "pt-BR") -> str:
        pt = language.lower().startswith("pt")
        name = self.spoken or self.target
        verbs = {
            "open": ("Abrindo", "Opening"),
            "folder": ("Abrindo", "Opening"),
            "close": ("Fechando", "Closing"),
            "minimize": ("Minimizando", "Minimizing"),
            "maximize": ("Maximizando", "Maximizing"),
        }
        verb = verbs[self.kind][0 if pt else 1]
        if self.target == "@foreground":
            return f"{verb} a janela." if pt else f"{verb} the window."
        return f"{verb} {name}."


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _clean(text: str) -> str:
    t = normalise(text)
    t = _POLITE_PREFIX.sub("", t)
    return _POLITE_SUFFIX.sub("", t).strip()


def match(text: str) -> FastCommand | None:
    """The instant command ``text`` expresses, or ``None`` when the model should handle it."""
    t = _clean(text)
    if not t or len(t.split()) > MAX_TARGET_WORDS + 3 or _COMPOUND.search(t):
        return None
    m = _GOTO.match(t)
    if m and m.group(1).strip() in _FOLDERS:
        return FastCommand("folder", _FOLDERS[m.group(1).strip()], m.group(1).strip())
    for rx, kind in ((_OPEN, "open"), (_CLOSE, "close"), (_MIN, "minimize"), (_MAX, "maximize")):
        m = rx.match(t)
        if not m:
            continue
        target = m.group(1).strip()
        if kind != "open" and _THIS_WINDOW.match(target):
            return FastCommand(kind, "@foreground", "")  # type: ignore[arg-type]
        if not target or len(target.split()) > MAX_TARGET_WORDS or _DEICTIC.search(target):
            return None
        if kind == "open":
            if target in _FOLDERS:
                return FastCommand("folder", _FOLDERS[target], target)
            if target.startswith(("arquivo", "documento", "file", "pasta", "site", "link", "pagina")):
                return None  # needs a search or the screen: let the model handle it
            return FastCommand("open", target, target)
        return FastCommand(kind, _WINDOW_ALIASES.get(target, target), target)  # type: ignore[arg-type]
    return None


def prefix_candidate(text: str) -> FastCommand | None:
    """While the user is still talking: what the sentence so far would do (used only to prepare)."""
    return match(text)


def is_complete(cmd: FastCommand, knows_app: Callable[[str], bool] | None = None) -> bool:
    """Safe to act before the normal end-of-speech pause? Only when the target is unmistakable.

    "abre o bloco" may be the start of "abre o bloco de notas", so an open command ends
    early only for an exact app name; window commands only for "this window" or known names.
    """
    if cmd.kind == "folder" or cmd.target == "@foreground":
        return True
    if cmd.kind == "open":
        return knows_app is not None and knows_app(cmd.target)
    return cmd.spoken in _WINDOW_ALIASES


def plan(cmd: FastCommand, foreground_process: str = "") -> list[tuple[str, dict[str, Any]]]:
    """Tool calls that carry out ``cmd``."""
    if cmd.kind == "folder":
        if foreground_process.lower() == "explorer.exe":
            # Navigate the open File Explorer in place: address bar, folder, Enter.
            return [
                ("press_keys", {"keys": "ctrl+l"}),
                ("type_text", {"text": cmd.target, "press_enter": True}),
            ]
        return [("open_app", {"name": cmd.target})]
    if cmd.kind == "open":
        return [("open_app", {"name": cmd.target})]
    window = cmd.target
    return [("window_action", {"window": window, "action": cmd.kind})]


__all__ = ["FastCommand", "is_complete", "match", "plan", "prefix_candidate"]
