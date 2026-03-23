"""Fallback parser — structural checks are not run for unsupported file types."""

from __future__ import annotations

from pathlib import Path

from llmlean.parsers import Finding
from llmlean.scanner import FileInfo


def large_functions(fi: FileInfo, root: Path) -> list[Finding]:
    return []


def deep_nesting(fi: FileInfo, root: Path) -> list[Finding]:
    return []


def dead_imports(fi: FileInfo, root: Path) -> list[Finding]:
    return []
