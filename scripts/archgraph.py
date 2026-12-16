"""Architecture graph for the Wingover code base (stdlib only, fully local).

Maps modules, import dependencies, call relations between top-level
functions/classes, detects import cycles, duplicated function bodies and
highly coupled modules, and answers "what is impacted if X changes".

Usage:
    python scripts/archgraph.py report            # writes docs/architecture/module-graph.md
    python scripts/archgraph.py impact wingover.core.events
    python scripts/archgraph.py cycles

It only reads ``src/wingover`` (never anything outside the repository) and
writes repository-relative paths only.
"""

from __future__ import annotations

import ast
import hashlib
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PKG = "wingover"


@dataclass
class Module:
    name: str
    path: str  # repo-relative
    lines: int
    imports: set[str] = field(default_factory=set)  # internal modules only
    defs: list[str] = field(default_factory=list)
    calls: set[str] = field(default_factory=set)  # names called (unqualified)


def module_name(path: Path) -> str:
    rel = path.relative_to(SRC).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def resolve(base: str, node: ast.ImportFrom, is_pkg: bool) -> str | None:
    if node.level == 0:
        return node.module
    parts = base.split(".")
    if not is_pkg:
        parts = parts[:-1]
    parts = parts[: len(parts) - (node.level - 1)]
    return ".".join(parts + ([node.module] if node.module else []))


def scan() -> tuple[dict[str, Module], dict[str, list[str]]]:
    modules: dict[str, Module] = {}
    bodies: dict[str, list[str]] = defaultdict(list)
    files = sorted((SRC / PKG).rglob("*.py"))
    names = {module_name(f) for f in files}
    for f in files:
        name = module_name(f)
        src = f.read_text(encoding="utf-8")
        tree = ast.parse(src)
        m = Module(name, f.relative_to(ROOT).as_posix(), src.count("\n") + 1)
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.Import):
                targets = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = resolve(name, node, f.name == "__init__.py")
                if base:
                    # "from pkg import submodule" depends on the submodule, not on the package
                    subs = [f"{base}.{a.name}" for a in node.names]
                    names_only = [a for a in subs if a not in names]
                    targets = subs if not names_only else [base, *subs]
            for t in targets:
                while t and t not in names:
                    t = t.rpartition(".")[0]
                if t and t.startswith(PKG) and t != name:
                    m.imports.add(t)
            if isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name):
                    m.calls.add(fn.id)
                elif isinstance(fn, ast.Attribute):
                    m.calls.add(fn.attr)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                m.defs.append(node.name)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and len(node.body) >= 4:
                body = ast.dump(ast.Module(body=node.body, type_ignores=[]), annotate_fields=False)
                digest = hashlib.sha1(body.encode(), usedforsecurity=False).hexdigest()[:12]
                bodies[digest].append(f"{name}.{node.name}")
        modules[name] = m
    dupes = {k: v for k, v in bodies.items() if len(v) > 1}
    return modules, dupes


def cycles(mods: dict[str, Module]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    out: list[list[str]] = []
    counter = [0]

    def strong(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in mods[v].imports:
            if w not in mods:
                continue
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                out.append(sorted(comp))

    sys.setrecursionlimit(10000)
    for v in mods:
        if v not in index:
            strong(v)
    return out


def reverse_deps(mods: dict[str, Module]) -> dict[str, set[str]]:
    rev: dict[str, set[str]] = defaultdict(set)
    for m in mods.values():
        for i in m.imports:
            rev[i].add(m.name)
    return rev


def impact(mods: dict[str, Module], target: str) -> list[str]:
    rev = reverse_deps(mods)
    seen: set[str] = set()
    todo = [target]
    while todo:
        cur = todo.pop()
        for d in rev.get(cur, ()):
            if d not in seen:
                seen.add(d)
                todo.append(d)
    return sorted(seen)


def layer(name: str) -> str:
    parts = name.split(".")
    return ".".join(parts[:3]) if len(parts) > 2 and parts[1] == "platform" else ".".join(parts[:2])


def report(mods: dict[str, Module], dupes: dict[str, list[str]]) -> str:
    rev = reverse_deps(mods)
    cyc = cycles(mods)
    lines = [
        "# Module graph",
        "",
        "Generated by `scripts/archgraph.py report` (stdlib `ast`, local only). Do not edit by hand.",
        "",
    ]
    total = sum(m.lines for m in mods.values())
    lines += [
        f"* Modules: {len(mods)}",
        f"* Lines (incl. blank/comments): {total}",
        f"* Import cycles: {len(cyc)}",
        f"* Duplicated function bodies: {len(dupes)}",
        "",
    ]
    # package-level mermaid graph
    edges: set[tuple[str, str]] = set()
    for m in mods.values():
        for i in m.imports:
            a, b = layer(m.name), layer(i)
            if a != b:
                edges.add((a, b))
    lines += ["## Package dependencies", "", "```mermaid", "flowchart LR"]
    for a, b in sorted(edges):
        lines.append(f"    {a.replace('.', '_')}[{a}] --> {b.replace('.', '_')}[{b}]")
    lines += ["```", ""]
    lines += [
        "## Coupling (fan-out = imports, fan-in = imported by)",
        "",
        "| Module | Lines | Fan-out | Fan-in | Path |",
        "|---|---:|---:|---:|---|",
    ]
    for m in sorted(mods.values(), key=lambda m: (-(len(m.imports) + len(rev.get(m.name, ()))), m.name)):
        if m.lines <= 2:
            continue
        lines.append(
            f"| `{m.name}` | {m.lines} | {len(m.imports)} | {len(rev.get(m.name, ()))} | `{m.path}` |"
        )
    lines += ["", "## Import cycles", ""]
    lines += [f"* {' ↔ '.join(c)}" for c in cyc] or ["None."]
    lines += ["", "## Duplicated function bodies", ""]
    lines += [f"* {', '.join(v)}" for v in dupes.values()] or ["None."]
    hot = [m for m in mods.values() if len(m.imports) >= 10]
    lines += ["", "## Highly coupled modules (fan-out ≥ 10)", ""]
    lines += [f"* `{m.name}` ({len(m.imports)} imports)" for m in hot] or ["None."]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    mods, dupes = scan()
    cmd = argv[1] if len(argv) > 1 else "report"
    if cmd == "report":
        out = ROOT / "docs" / "architecture" / "module-graph.md"
        out.write_text(report(mods, dupes), encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT).as_posix()}: {len(mods)} modules, {len(cycles(mods))} cycles")
    elif cmd == "impact" and len(argv) > 2:
        print("\n".join(impact(mods, argv[2])) or "(nothing depends on it)")
    elif cmd == "cycles":
        cyc = cycles(mods)
        print("\n".join(" <-> ".join(c) for c in cyc) or "no cycles")
        return 1 if cyc else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
