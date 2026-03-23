"""Language-specific parsers for llmlean checks.

Each parser module (python, js_ts, rust, fallback) exports:

    large_functions(fi: FileInfo, root: Path) -> list[Finding]
    deep_nesting(fi: FileInfo, root: Path) -> list[Finding]
    dead_imports(fi: FileInfo, root: Path) -> list[Finding]

Finding = {"file": str, "line": int, "detail": str}
"""

from __future__ import annotations

from typing import TypedDict


class Finding(TypedDict):
    file: str
    line: int    # 0 when not line-specific
    detail: str
