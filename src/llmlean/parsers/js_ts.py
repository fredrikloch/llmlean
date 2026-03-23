"""Regex-based parser for JavaScript and TypeScript files."""

from __future__ import annotations

import re
from pathlib import Path

from llmlean.parsers import Finding
from llmlean.scanner import FileInfo

LARGE_FUNC_THRESHOLD = 50
NESTING_THRESHOLD = 4

# Matches the start of a named function, arrow function, or method
_FUNC_START = re.compile(
    r"""
    (?:
        (?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(   # function name(
        |
        (?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(   # const name = async?(
        |
        (?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\w+\s*=>  # const name = x =>
        |
        ^\s{0,8}(?:async\s+)?(\w+)\s*\(                    # method shorthand (≤2 indents)
    )
    """,
    re.VERBOSE,
)

# Static ES module import line
_IMPORT_LINE = re.compile(
    r"""^import\s+
        (?:type\s+)?                           # optional `import type`
        (?:
            \{([^}]*)\}                        # named: { Foo, Bar as B }
            |(\w+)(?:\s*,\s*\{([^}]*)\})?     # default: Foo  or  Foo, { Bar }
            |\*\s+as\s+(\w+)                   # namespace: * as ns
        )
        \s+from\s+['"]
    """,
    re.VERBOSE,
)

_WORD_BOUNDARY = re.compile(r"\b{name}\b")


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
    func_stack: list[tuple[str, int, int]] = []  # (name, start_lineno, brace_depth_at_start)
    brace_depth = 0

    for lineno, line in enumerate(lines, 1):
        # Count net braces on this line (ignoring strings/comments is a heuristic)
        opens = line.count("{") - line.count("\\{")
        closes = line.count("}") - line.count("\\}")

        m = _FUNC_START.search(line)
        if m and "{" in line:
            name = next(g for g in m.groups() if g is not None)
            func_stack.append((name, lineno, brace_depth))

        brace_depth += opens - closes

        # Close functions whose opening brace depth is now exceeded
        while func_stack and brace_depth <= func_stack[-1][2]:
            name, start, _ = func_stack.pop()
            length = lineno - start + 1
            if length > LARGE_FUNC_THRESHOLD:
                results.append(Finding(file=rel, line=start, detail=f"{name} — {length} lines"))

    # Functions never closed (edge case)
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
    func_base_depths: list[int] = []  # brace depth at the start of each enclosing function

    for lineno, line in enumerate(lines, 1):
        opens = line.count("{") - line.count("\\{")
        closes = line.count("}") - line.count("\\}")

        m = _FUNC_START.search(line)
        if m and "{" in line:
            func_base_depths.append(brace_depth)

        if func_base_depths:
            relative_depth = brace_depth - func_base_depths[-1]
            stripped = line.strip()
            if relative_depth > NESTING_THRESHOLD and stripped and not stripped.startswith("//"):
                results.append(Finding(file=rel, line=lineno, detail=f"depth {relative_depth}"))

        brace_depth += opens - closes

        # Pop closed functions
        while func_base_depths and brace_depth <= func_base_depths[-1]:
            func_base_depths.pop()

    return results


# ---------------------------------------------------------------------------
# dead_imports
# ---------------------------------------------------------------------------

_INDEX_FILES = {"index.ts", "index.js", "index.tsx", "index.jsx"}


def dead_imports(fi: FileInfo, root: Path) -> list[Finding]:
    # Skip index files — they exist to re-export
    if fi.path.name in _INDEX_FILES:
        return []

    try:
        source = fi.path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    lines = source.splitlines()
    imported: list[tuple[int, str]] = []  # (lineno, local_name)

    for lineno, line in enumerate(lines, 1):
        m = _IMPORT_LINE.match(line.strip())
        if not m:
            continue
        named_group, default_name, extra_named, namespace = m.groups()
        if namespace:
            imported.append((lineno, namespace))
        if default_name:
            imported.append((lineno, default_name))
        if named_group:
            for part in named_group.split(","):
                part = part.strip()
                if not part:
                    continue
                # Handle `Name as alias`
                alias_match = re.match(r"\w+\s+as\s+(\w+)", part)
                name = alias_match.group(1) if alias_match else part.split()[0]
                if name:
                    imported.append((lineno, name))
        if extra_named:
            for part in extra_named.split(","):
                part = part.strip()
                if not part:
                    continue
                alias_match = re.match(r"\w+\s+as\s+(\w+)", part)
                name = alias_match.group(1) if alias_match else part.split()[0]
                if name:
                    imported.append((lineno, name))

    if not imported:
        return []

    # Build the source text without import lines for usage search
    import_linenos = {ln for ln, _ in imported}
    body = "\n".join(l for i, l in enumerate(lines, 1) if i not in import_linenos)

    rel = str(fi.path.relative_to(root))
    results: list[Finding] = []
    for lineno, name in imported:
        if not re.search(r"\b" + re.escape(name) + r"\b", body):
            results.append(Finding(file=rel, line=lineno, detail=f"unused import: {name}"))

    return results
