"""Walk a file tree respecting .gitignore, .llmignore, and .claudeignore."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pathspec

ALWAYS_SKIP = {
    ".git", ".venv", "node_modules", "__pycache__", "dist", "build", "target",
    ".mypy_cache", ".pytest_cache", ".tox", ".eggs",
}

_EXT_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".js": "js",
    ".jsx": "js",
    ".ts": "ts",
    ".tsx": "ts",
    ".rs": "rust",
}


@dataclass
class FileInfo:
    path: Path
    extension: str
    line_count: int
    size_bytes: int
    language: str  # "python" | "js" | "ts" | "rust" | "other"


def _load_spec(root: Path, *filenames: str) -> pathspec.PathSpec:
    lines: list[str] = []
    for name in filenames:
        candidate = root / name
        if candidate.is_file():
            lines.extend(candidate.read_text(encoding="utf-8", errors="ignore").splitlines())
    return pathspec.PathSpec.from_lines("gitwildmatch", lines)


def _count_lines(path: Path) -> int:
    try:
        text = path.read_bytes()
        if b"\x00" in text[:8192]:
            return 0
        return text.decode("utf-8", errors="replace").count("\n") + 1
    except OSError:
        return 0


def scan(root: Path) -> list[FileInfo]:
    root = root.resolve()
    ignore_spec = _load_spec(root, ".gitignore", ".llmignore", ".claudeignore")
    files: list[FileInfo] = []

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        rel_current = current.relative_to(root)

        dirnames[:] = [
            d for d in dirnames
            if d not in ALWAYS_SKIP
            and not d.startswith(".")
            and not ignore_spec.match_file(str(rel_current / d) + "/")
        ]

        for name in filenames:
            abs_path = current / name
            rel_path = abs_path.relative_to(root)
            if ignore_spec.match_file(str(rel_path)):
                continue
            ext = abs_path.suffix.lower()
            size = abs_path.stat().st_size if abs_path.exists() else 0
            line_count = _count_lines(abs_path)
            files.append(FileInfo(
                path=abs_path,
                extension=ext,
                line_count=line_count,
                size_bytes=size,
                language=_EXT_TO_LANGUAGE.get(ext, "other"),
            ))

    return files


def language_counts(files: list[FileInfo]) -> dict[str, int]:
    """Return per-language file counts, collapsing to display keys."""
    counts: dict[str, int] = {}
    for fi in files:
        key = {"python": "py", "js": "js", "ts": "ts", "rust": "rs"}.get(fi.language, "other")
        counts[key] = counts.get(key, 0) + 1
    return counts
