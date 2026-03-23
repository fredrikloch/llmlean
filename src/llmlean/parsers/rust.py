"""Regex-based parser for Rust files."""

from __future__ import annotations

import re
from pathlib import Path

from llmlean.parsers import Finding
from llmlean.scanner import FileInfo

LARGE_FUNC_THRESHOLD = 50
NESTING_THRESHOLD = 4

# Matches `fn name(` including async, pub, various qualifiers
_FN_START = re.compile(r"\bfn\s+(\w+)\s*(?:<[^>]*>)?\s*\(")

# `use path::name;`  or  `use path::{a, b};`
_USE_SIMPLE = re.compile(r"^\s*(?:pub\s+)?use\s+[\w:]+::(\w+)\s*;")
_USE_GLOB = re.compile(r"^\s*(?:pub\s+)?use\s+[\w:]+::\{([^}]+)\}\s*;")
_USE_SELF = re.compile(r"^\s*(?:pub\s+)?use\s+([\w]+(?:::\w+)*)\s*;")  # use foo::bar (leaf = bar)

# Re-export files where dead-import analysis is noise
_SKIP_FILES = {"lib.rs", "mod.rs"}


# ---------------------------------------------------------------------------
# large_functions
# ---------------------------------------------------------------------------

def large_functions(fi: FileInfo, root: Path) -> list[Finding]:
    try:
        lines = fi.path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []

    rel = str(fi.path.relative_to(root))
    results: list[Finding] = []
    func_stack: list[tuple[str, int, int]] = []  # (name, start_lineno, brace_depth_at_open)
    brace_depth = 0

    for lineno, line in enumerate(lines, 1):
        # Strip line comments before counting braces
        code = re.sub(r"//.*$", "", line)
        opens = code.count("{")
        closes = code.count("}")

        m = _FN_START.search(code)
        if m and "{" in code:
            func_stack.append((m.group(1), lineno, brace_depth))

        brace_depth += opens - closes

        while func_stack and brace_depth <= func_stack[-1][2]:
            name, start, _ = func_stack.pop()
            length = lineno - start + 1
            if length > LARGE_FUNC_THRESHOLD:
                results.append(Finding(file=rel, line=start, detail=f"{name} — {length} lines"))

    for name, start, _ in func_stack:
        length = len(lines) - start + 1
        if length > LARGE_FUNC_THRESHOLD:
            results.append(Finding(file=rel, line=start, detail=f"{name} — {length} lines"))

    return results


# ---------------------------------------------------------------------------
# deep_nesting
# ---------------------------------------------------------------------------

def deep_nesting(fi: FileInfo, root: Path) -> list[Finding]:
    try:
        lines = fi.path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []

    rel = str(fi.path.relative_to(root))
    results: list[Finding] = []
    brace_depth = 0
    func_base_depths: list[int] = []

    for lineno, line in enumerate(lines, 1):
        code = re.sub(r"//.*$", "", line)
        opens = code.count("{")
        closes = code.count("}")

        m = _FN_START.search(code)
        if m and "{" in code:
            func_base_depths.append(brace_depth)

        if func_base_depths:
            relative_depth = brace_depth - func_base_depths[-1]
            stripped = line.strip()
            if relative_depth > NESTING_THRESHOLD and stripped and not stripped.startswith("//"):
                results.append(Finding(file=rel, line=lineno, detail=f"depth {relative_depth}"))

        brace_depth += opens - closes

        while func_base_depths and brace_depth <= func_base_depths[-1]:
            func_base_depths.pop()

    return results


# ---------------------------------------------------------------------------
# dead_imports
# ---------------------------------------------------------------------------

def dead_imports(fi: FileInfo, root: Path) -> list[Finding]:
    if fi.path.name in _SKIP_FILES:
        return []

    try:
        source = fi.path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    lines = source.splitlines()
    imported: list[tuple[int, str]] = []  # (lineno, leaf_name)
    import_linenos: set[int] = set()

    for lineno, line in enumerate(lines, 1):
        names: list[str] = []

        m = _USE_GLOB.match(line)
        if m:
            for part in m.group(1).split(","):
                part = part.strip()
                if not part or part == "self":
                    continue
                # Handle `name as alias`
                alias_m = re.match(r"\w+\s+as\s+(\w+)", part)
                name = alias_m.group(1) if alias_m else part.split()[0]
                if name:
                    names.append(name)
        else:
            m2 = _USE_SIMPLE.match(line)
            if m2:
                names.append(m2.group(1))
            else:
                m3 = _USE_SELF.match(line)
                if m3:
                    # leaf of the path
                    leaf = m3.group(1).rstrip(":").split("::")[-1]
                    names.append(leaf)

        if names:
            import_linenos.add(lineno)
            for n in names:
                imported.append((lineno, n))

    if not imported:
        return []

    body = "\n".join(l for i, l in enumerate(lines, 1) if i not in import_linenos)

    rel = str(fi.path.relative_to(root))
    results: list[Finding] = []
    for lineno, name in imported:
        if not re.search(r"\b" + re.escape(name) + r"\b", body):
            results.append(Finding(file=rel, line=lineno, detail=f"unused import: {name}"))

    return results
