"""Microsoft UI Automation client (comtypes over UIAutomationCore).

One :class:`UiaClient` lives on the automation thread (COM MTA). A snapshot
fetches a whole window subtree in ONE cross-process call using a
CacheRequest over the Control View, then walks the cached tree in-process.
Elements are ranked so the most useful ones (visible, interactive, named)
survive the ``max_elements`` cap; ids are assigned in document order.

Privacy rules (adapted from Freefall (MIT), clients/windows/src/uia.rs):
values are read only for text-entry controls, never for a password field
or anything under one.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import comtypes
import comtypes.client
from comtypes import COMError

from wingover.platform.base import UIElement

log = logging.getLogger(__name__)

UIA: Any = comtypes.client.GetModule("UIAutomationCore.dll")

CONTROL_TYPES: dict[int, str] = {
    getattr(UIA, n): n[len("UIA_") : -len("ControlTypeId")]
    for n in dir(UIA)
    if n.startswith("UIA_") and n.endswith("ControlTypeId")
}

# (pattern name, availability property id, pattern id)
PATTERNS: list[tuple[str, int, int]] = [
    ("Invoke", UIA.UIA_IsInvokePatternAvailablePropertyId, UIA.UIA_InvokePatternId),
    ("Value", UIA.UIA_IsValuePatternAvailablePropertyId, UIA.UIA_ValuePatternId),
    ("Toggle", UIA.UIA_IsTogglePatternAvailablePropertyId, UIA.UIA_TogglePatternId),
    ("ExpandCollapse", UIA.UIA_IsExpandCollapsePatternAvailablePropertyId, UIA.UIA_ExpandCollapsePatternId),
    ("SelectionItem", UIA.UIA_IsSelectionItemPatternAvailablePropertyId, UIA.UIA_SelectionItemPatternId),
    ("ScrollItem", UIA.UIA_IsScrollItemPatternAvailablePropertyId, UIA.UIA_ScrollItemPatternId),
    ("Scroll", UIA.UIA_IsScrollPatternAvailablePropertyId, UIA.UIA_ScrollPatternId),
    ("RangeValue", UIA.UIA_IsRangeValuePatternAvailablePropertyId, UIA.UIA_RangeValuePatternId),
    ("Text", UIA.UIA_IsTextPatternAvailablePropertyId, UIA.UIA_TextPatternId),
]

_PROPS = [
    UIA.UIA_RuntimeIdPropertyId,
    UIA.UIA_NamePropertyId,
    UIA.UIA_ControlTypePropertyId,
    UIA.UIA_AutomationIdPropertyId,
    UIA.UIA_ClassNamePropertyId,
    UIA.UIA_BoundingRectanglePropertyId,
    UIA.UIA_IsEnabledPropertyId,
    UIA.UIA_IsOffscreenPropertyId,
    UIA.UIA_HasKeyboardFocusPropertyId,
    UIA.UIA_IsPasswordPropertyId,
    UIA.UIA_ValueValuePropertyId,
    *(p[1] for p in PATTERNS),
]

INTERACTIVE_TYPES = {
    "Button", "CheckBox", "ComboBox", "Edit", "Hyperlink", "ListItem", "MenuItem", "RadioButton",
    "TabItem", "TreeItem", "SplitButton", "Slider", "Spinner", "DataItem", "Document", "HeaderItem",
}  # fmt: skip
VALUE_TYPES = {"Edit", "ComboBox", "Document", "Spinner"}
ACTION_PATTERNS = {"Invoke", "Value", "Toggle", "ExpandCollapse", "SelectionItem"}
MAX_VALUE_CHARS = 500
FALLBACK_MAX_NODES = 600  # level-by-level fallback limits
FALLBACK_MAX_CHILDREN = 150
FALLBACK_BUDGET_S = 1.2


class UiaError(Exception):
    pass


class _UseFallback(Exception):
    """Internal: skip the subtree cache for a window known to reject it."""


@dataclass
class _Node:
    el: Any
    depth: int
    parent: int  # index into the node list, -1 for root
    name: str = ""
    ctype: str = ""
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    automation_id: str = ""
    class_name: str = ""
    enabled: bool = True
    offscreen: bool = False
    focused: bool = False
    is_password: bool = False
    under_password: bool = False
    value: str = ""
    patterns: list[str] = field(default_factory=list)
    runtime_id: tuple[int, ...] = ()

    def priority(self) -> int:
        left, top, right, bottom = self.rect
        if right <= left or bottom <= top:
            return 9
        p = 3
        if self.ctype in INTERACTIVE_TYPES or ACTION_PATTERNS.intersection(self.patterns):
            p = 0
        elif self.name and self.ctype in {"Text", "Image", "StatusBar", "TitleBar"}:
            p = 1
        elif self.name:
            p = 2
        if self.offscreen:
            p += 3
        if not self.enabled:
            p += 1
        return p


def _safe(fn: Any, default: Any = None) -> Any:
    try:
        return fn()
    except (COMError, OSError, ValueError):
        return default


class UiaClient:
    """UI Automation access. Create and use on a single COM-initialised thread."""

    def __init__(self) -> None:
        try:
            self.uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation2)
            # Time-box cross-process calls so a hung app cannot freeze the agent.
            self.uia.ConnectionTimeout = 2000
            self.uia.TransactionTimeout = 5000
        except (COMError, OSError, AttributeError):
            self.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        cr = self.uia.CreateCacheRequest()
        for pid in _PROPS:
            cr.AddProperty(pid)
        cr.TreeScope = UIA.TreeScope_Subtree
        cr.TreeFilter = self.uia.ControlViewCondition
        self._subtree_cr = cr
        cr1 = self.uia.CreateCacheRequest()
        for pid in _PROPS:
            cr1.AddProperty(pid)
        cr1.TreeScope = UIA.TreeScope_Element
        self._element_cr = cr1
        self._elements: dict[int, Any] = {}
        self._infos: dict[int, UIElement] = {}
        self._by_runtime: dict[tuple[int, ...], int] = {}
        self._next_id = 1
        self.last_snapshot_ms = 0.0
        self.last_snapshot_total = 0
        self._walk_windows: set[int] = set()  # windows whose subtree cache fails: walk them directly

    # -- reading ---------------------------------------------------------------
    def _read(self, el: Any, depth: int, parent: int, under_password: bool) -> _Node:
        n = _Node(el=el, depth=depth, parent=parent)
        n.name = (_safe(lambda: el.CachedName, "") or "").strip()
        ct = _safe(lambda: el.CachedControlType, 0)
        n.ctype = CONTROL_TYPES.get(ct, str(ct))
        r = _safe(lambda: el.CachedBoundingRectangle)
        if r is not None:
            n.rect = (int(r.left), int(r.top), int(r.right), int(r.bottom))
        n.automation_id = _safe(lambda: el.CachedAutomationId, "") or ""
        n.class_name = _safe(lambda: el.CachedClassName, "") or ""
        n.enabled = bool(_safe(lambda: el.CachedIsEnabled, True))
        n.offscreen = bool(_safe(lambda: el.CachedIsOffscreen, False))
        n.focused = bool(_safe(lambda: el.CachedHasKeyboardFocus, False))
        n.is_password = bool(_safe(lambda: el.CachedIsPassword, False))
        n.under_password = under_password
        for pname, avail_pid, _ in PATTERNS:
            if _safe(lambda pid=avail_pid: el.GetCachedPropertyValue(pid), False):
                n.patterns.append(pname)
        if n.ctype in VALUE_TYPES and not n.is_password and not under_password:
            v = _safe(lambda: el.GetCachedPropertyValue(UIA.UIA_ValueValuePropertyId), "")
            n.value = (v if isinstance(v, str) else "")[:MAX_VALUE_CHARS]
        rid = _safe(lambda: el.GetCachedPropertyValue(UIA.UIA_RuntimeIdPropertyId), ())
        n.runtime_id = tuple(int(x) for x in rid) if rid else ()
        return n

    def snapshot(self, hwnd: int, max_elements: int = 200) -> list[UIElement]:
        """Snapshot the Control View under ``hwnd``. Resets the element-id map."""
        t0 = time.perf_counter()
        try:
            root = self.uia.ElementFromHandle(hwnd)
        except COMError as exc:
            raise UiaError(f"UI Automation could not read window 0x{hwnd:x}: {exc}") from exc
        try:
            if hwnd in self._walk_windows:
                raise _UseFallback
            nodes = self._walk_cached(root.BuildUpdatedCache(self._subtree_cr))
        except (COMError, _UseFallback) as exc:
            self._walk_windows.add(hwnd)
            # Some apps (e.g. WinUI 3 windows with very large trees) fail a whole-subtree
            # cache with E_FAIL but answer per-parent child queries.
            log.debug("subtree cache failed for 0x%x (%s); walking it level by level", hwnd, exc)
            try:
                nodes = self._breadth_first(root)
            except COMError as exc2:
                raise UiaError(f"UI Automation could not read window 0x{hwnd:x}: {exc2}") from exc2
        return self._finish(nodes, max_elements, t0)

    def _breadth_first(self, root: Any) -> list[_Node]:
        """Level-by-level walk with one cross-process call per parent, bounded in nodes and time.

        A single FindAll over a huge tree (e.g. a long chat history) can take seconds;
        this returns the shallow, usually interactive part of the window quickly.
        """
        t_end = time.perf_counter() + FALLBACK_BUDGET_S
        nodes = [self._read(root.BuildUpdatedCache(self._element_cr), 0, -1, False)]
        level: list[tuple[Any, int]] = [(root, 0)]
        while level and len(nodes) < FALLBACK_MAX_NODES and time.perf_counter() < t_end:
            nxt: list[tuple[Any, int]] = []
            for el, idx in level:
                if len(nodes) >= FALLBACK_MAX_NODES or time.perf_counter() >= t_end:
                    break
                kids = _safe(
                    lambda el=el: el.FindAllBuildCache(
                        UIA.TreeScope_Children, self.uia.ControlViewCondition, self._element_cr
                    )
                )
                if kids is None:
                    continue
                parent = nodes[idx]
                under_pw = parent.under_password or parent.is_password
                length = min(_safe(lambda k=kids: k.Length, 0) or 0, FALLBACK_MAX_CHILDREN)
                for i in range(length):
                    child = _safe(lambda k=kids, i=i: k.GetElement(i))
                    if child is None:
                        continue
                    nodes.append(self._read(child, parent.depth + 1, idx, under_pw))
                    nxt.append((child, len(nodes) - 1))
            level = nxt
        return nodes

    def _walk_cached(self, cached: Any) -> list[_Node]:
        nodes: list[_Node] = []
        stack: list[tuple[Any, int, int, bool]] = [(cached, 0, -1, False)]
        while stack:
            el, depth, parent, under_pw = stack.pop()
            node = self._read(el, depth, parent, under_pw)
            idx = len(nodes)
            nodes.append(node)
            kids = _safe(el.GetCachedChildren)
            if kids is None:
                continue
            length = _safe(lambda k=kids: k.Length, 0) or 0
            child_pw = under_pw or node.is_password
            # push in reverse so document order is preserved when popping
            for i in range(length - 1, -1, -1):
                child = _safe(lambda k=kids, i=i: k.GetElement(i))
                if child is not None:
                    stack.append((child, depth + 1, idx, child_pw))
        return nodes

    def _finish(self, nodes: list[_Node], max_elements: int, t0: float) -> list[UIElement]:
        ranked = sorted(range(len(nodes)), key=lambda i: (nodes[i].priority(), i))
        keep = {i for i in ranked[:max_elements] if nodes[i].priority() < 9}
        keep.add(0)  # always keep the window itself

        self._elements.clear()
        self._infos.clear()
        self._by_runtime.clear()
        self._next_id = 1
        new_id: dict[int, int] = {}
        out: list[UIElement] = []
        for i, n in enumerate(nodes):
            if i not in keep:
                continue
            # nearest kept ancestor
            p = n.parent
            while p != -1 and p not in new_id:
                p = nodes[p].parent
            eid = self._next_id
            self._next_id += 1
            new_id[i] = eid
            info = UIElement(
                id=eid,
                name=n.name,
                control_type=n.ctype,
                rect=n.rect,
                automation_id=n.automation_id,
                class_name=n.class_name,
                enabled=n.enabled,
                focused=n.focused,
                offscreen=n.offscreen,
                is_password=n.is_password or n.under_password,
                value=n.value,
                patterns=n.patterns,
                depth=n.depth,
                parent_id=new_id.get(p) if p != -1 else None,
            )
            self._elements[eid] = n.el
            self._infos[eid] = info
            if n.runtime_id:
                self._by_runtime[n.runtime_id] = eid
            out.append(info)
        self.last_snapshot_ms = (time.perf_counter() - t0) * 1000
        self.last_snapshot_total = len(nodes)
        return out

    def info(self, element_id: int) -> UIElement | None:
        return self._infos.get(element_id)

    def _element(self, element_id: int) -> Any:
        el = self._elements.get(element_id)
        if el is None:
            raise UiaError(f"unknown element id {element_id}; take a new snapshot")
        return el

    def focused_element(self) -> UIElement | None:
        try:
            el = self.uia.GetFocusedElement()
            el = el.BuildUpdatedCache(self._element_cr)
        except COMError:
            return None
        n = self._read(el, 0, -1, False)
        eid = self._by_runtime.get(n.runtime_id) if n.runtime_id else None
        if eid is None:
            eid = self._next_id
            self._next_id += 1
            self._elements[eid] = el
            if n.runtime_id:
                self._by_runtime[n.runtime_id] = eid
        info = UIElement(
            id=eid,
            name=n.name,
            control_type=n.ctype,
            rect=n.rect,
            automation_id=n.automation_id,
            class_name=n.class_name,
            enabled=n.enabled,
            focused=True,
            offscreen=n.offscreen,
            is_password=n.is_password,
            value=n.value,
            patterns=n.patterns,
        )
        self._infos[eid] = info
        return info

    # -- acting ------------------------------------------------------------------
    def _pattern(self, el: Any, pattern_id: int, iface: Any) -> Any:
        p = _safe(lambda: el.GetCurrentPattern(pattern_id))
        if not p:
            return None
        return p.QueryInterface(iface)

    def element_action(self, element_id: int, action: str) -> bool:
        """Perform a UIA action. Returns False if the needed pattern is missing."""
        el = self._element(element_id)
        try:
            if action == "invoke":
                p = self._pattern(el, UIA.UIA_InvokePatternId, UIA.IUIAutomationInvokePattern)
                if p is None:
                    return False
                p.Invoke()
            elif action == "toggle":
                p = self._pattern(el, UIA.UIA_TogglePatternId, UIA.IUIAutomationTogglePattern)
                if p is None:
                    return False
                p.Toggle()
            elif action in {"expand", "collapse"}:
                p = self._pattern(el, UIA.UIA_ExpandCollapsePatternId, UIA.IUIAutomationExpandCollapsePattern)
                if p is None:
                    return False
                p.Expand() if action == "expand" else p.Collapse()
            elif action == "select":
                p = self._pattern(el, UIA.UIA_SelectionItemPatternId, UIA.IUIAutomationSelectionItemPattern)
                if p is None:
                    return False
                p.Select()
            elif action == "focus":
                el.SetFocus()
            elif action == "scroll_into_view":
                p = self._pattern(el, UIA.UIA_ScrollItemPatternId, UIA.IUIAutomationScrollItemPattern)
                if p is None:
                    return False
                p.ScrollIntoView()
            else:
                raise ValueError(f"unknown element action: {action}")
        except COMError as exc:
            raise UiaError(f"{action} failed on element {element_id}: {exc}") from exc
        return True

    def set_value(self, element_id: int, value: str) -> bool:
        el = self._element(element_id)
        info = self._infos.get(element_id)
        if info is not None and info.is_password:
            raise UiaError("refusing to write into a password field")
        p = self._pattern(el, UIA.UIA_ValuePatternId, UIA.IUIAutomationValuePattern)
        if p is None or _safe(lambda: p.CurrentIsReadOnly, True):
            return False
        try:
            p.SetValue(value)
        except COMError as exc:
            log.debug("ValuePattern.SetValue failed: %s", exc)
            return False
        return True

    def element_value(self, element_id: int, max_chars: int = 20000) -> str | None:
        el = self._element(element_id)
        info = self._infos.get(element_id)
        if info is not None and info.is_password:
            return None
        if _safe(lambda: el.CurrentIsPassword, False):
            return None
        p = self._pattern(el, UIA.UIA_ValuePatternId, UIA.IUIAutomationValuePattern)
        if p is not None:
            v = _safe(lambda: p.CurrentValue)
            if isinstance(v, str):
                return v[:max_chars]
        tp = self._pattern(el, UIA.UIA_TextPatternId, UIA.IUIAutomationTextPattern)
        if tp is not None:
            v = _safe(lambda: tp.DocumentRange.GetText(max_chars))
            if isinstance(v, str):
                return v
        return None

    def element_rect(self, element_id: int) -> tuple[int, int, int, int] | None:
        el = self._element(element_id)
        r = _safe(lambda: el.CurrentBoundingRectangle)
        if r is None:
            info = self._infos.get(element_id)
            return info.rect if info else None
        return (int(r.left), int(r.top), int(r.right), int(r.bottom))
