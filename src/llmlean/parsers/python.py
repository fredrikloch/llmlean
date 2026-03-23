"""AST-based parser for Python files."""

from __future__ import annotations

import ast
from pathlib import Path

from llmlean.parsers import Finding
from llmlean.scanner import FileInfo

LARGE_FUNC_THRESHOLD = 50
NESTING_THRESHOLD = 4

# Control-flow node types that add a nesting level
_NESTING_TYPES = (ast.For, ast.While, ast.If, ast.With, ast.Try,
                  ast.AsyncFor, ast.AsyncWith)


# ---------------------------------------------------------------------------
# large_functions
# ---------------------------------------------------------------------------

def large_functions(fi: FileInfo, root: Path) -> list[Finding]:
    try:
        source = fi.path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(fi.path))
    except SyntaxError:
        return []

    rel = str(fi.path.relative_to(root))
    results: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", None)
            if end is not None:
                length = end - node.lineno + 1
                if length > LARGE_FUNC_THRESHOLD:
                    results.append(Finding(
                        file=rel,
                        line=node.lineno,
                        detail=f"{node.name} — {length} lines",
                    ))
    return results


# ---------------------------------------------------------------------------
# deep_nesting
# ---------------------------------------------------------------------------

def deep_nesting(fi: FileInfo, root: Path) -> list[Finding]:
    try:
        source = fi.path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(fi.path))
    except SyntaxError:
        return []

    rel = str(fi.path.relative_to(root))
    results: list[Finding] = []

    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        _walk_nesting(func, depth=0, rel=rel, results=results)

    return results


def _walk_nesting(
    node: ast.AST, depth: int, rel: str, results: list[Finding]
) -> None:
    for child in ast.iter_child_nodes(node):
        child_depth = depth + (1 if isinstance(child, _NESTING_TYPES) else 0)
        if child_depth > NESTING_THRESHOLD and isinstance(child, _NESTING_TYPES):
            lineno = getattr(child, "lineno", 0)
            results.append(Finding(file=rel, line=lineno, detail=f"depth {child_depth}"))
        _walk_nesting(child, child_depth, rel, results)


# ---------------------------------------------------------------------------
# dead_imports
# ---------------------------------------------------------------------------

def dead_imports(fi: FileInfo, root: Path) -> list[Finding]:
    # Skip files that are purely re-exports
    if fi.path.name in ("__init__.py",):
        try:
            source = fi.path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(fi.path))
        except SyntaxError:
            return []
        # If __all__ is defined, skip — names may be re-exported
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "__all__":
                        return []
    else:
        try:
            source = fi.path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(fi.path))
        except SyntaxError:
            return []

    # Skip TYPE_CHECKING blocks — imports inside are intentionally unused at runtime
    type_checking_locals: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            test = node.test
            is_tc = (
                (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING")
                or (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING")
            )
            if is_tc:
                for child in ast.walk(node):
                    if isinstance(child, ast.Import):
                        for alias in child.names:
                            local = alias.asname or alias.name.split(".")[0]
                            type_checking_locals.add(local)
                    elif isinstance(child, ast.ImportFrom):
                        for alias in child.names:
                            if alias.name != "*":
                                type_checking_locals.add(alias.asname or alias.name)

    # Collect all imports (local_name → display_name)
    imported: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname if alias.asname else alias.name.split(".")[0]
                if local not in type_checking_locals:
                    imported[local] = alias.asname or alias.name
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname if alias.asname else alias.name
                if local not in type_checking_locals:
                    imported[local] = alias.asname or alias.name

    # Collect all usages outside import statements
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            root_node: ast.AST = node
            while isinstance(root_node, ast.Attribute):
                root_node = root_node.value
            if isinstance(root_node, ast.Name):
                used.add(root_node.id)

    rel = str(fi.path.relative_to(root))
    return [
        Finding(file=rel, line=0, detail=f"unused import: {display}")
        for local, display in imported.items()
        if local not in used
    ]
