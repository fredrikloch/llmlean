"""Check functions — each dispatches to the appropriate language parser."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TypedDict

from llmlean.parsers import Finding
from llmlean.parsers import fallback, python, rust
from llmlean.parsers import js_ts
from llmlean.scanner import FileInfo

# Re-export Finding so callers only need to import from checks
__all__ = ["CheckResult", "Finding", "run_all"]


class CheckResult(TypedDict):
    id: str
    label: str
    score: int
    summary: str
    findings: list[Finding]


# ---------------------------------------------------------------------------
# Parser dispatch
# ---------------------------------------------------------------------------

def _parser(fi: FileInfo):
    if fi.language == "python":
        return python
    if fi.language in ("js", "ts"):
        return js_ts
    if fi.language == "rust":
        return rust
    return fallback


# ---------------------------------------------------------------------------
# 1. large_files
# ---------------------------------------------------------------------------

LARGE_FILE_THRESHOLD = 300


def check_large_files(files: list[FileInfo], root: Path) -> CheckResult:
    flagged = [f for f in files if f.line_count > LARGE_FILE_THRESHOLD]
    if not flagged:
        return _pass("large_files", "Large files (>300 lines)")
    findings = [
        Finding(file=str(f.path.relative_to(root)), line=0, detail=f"{f.line_count} lines")
        for f in flagged
    ]
    return CheckResult(
        id="large_files",
        label="Large files (>300 lines)",
        score=max(0, 100 - len(flagged) * 10),
        summary=f"{len(flagged)} file(s) over {LARGE_FILE_THRESHOLD} lines",
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 2. no_llmignore
# ---------------------------------------------------------------------------

def check_no_llmignore(files: list[FileInfo], root: Path) -> CheckResult:
    names = {p.name for p in root.iterdir() if p.is_file()}
    if ".llmignore" in names or ".claudeignore" in names:
        return _pass("no_llmignore", "LLM ignore file present")
    return CheckResult(
        id="no_llmignore",
        label="LLM ignore file present",
        score=0,
        summary="No .llmignore or .claudeignore found — run `llmlean init`",
        findings=[],
    )


# ---------------------------------------------------------------------------
# 3. no_agents_md
# ---------------------------------------------------------------------------

_AGENTS_MD_NAMES = {"AGENTS.md", "CLAUDE.md", "CURSOR_RULES", "AGENT.md"}


def check_no_agents_md(files: list[FileInfo], root: Path) -> CheckResult:
    names = {p.name for p in root.iterdir() if p.is_file()}
    if names & _AGENTS_MD_NAMES:
        return _pass("no_agents_md", "Agent context file present")
    return CheckResult(
        id="no_agents_md",
        label="Agent context file present",
        score=0,
        summary="No AGENTS.md / CLAUDE.md / CURSOR_RULES found — run `llmlean init`",
        findings=[],
    )


# ---------------------------------------------------------------------------
# 4. dead_imports
# ---------------------------------------------------------------------------

def check_dead_imports(files: list[FileInfo], root: Path) -> CheckResult:
    findings: list[Finding] = []
    for fi in files:
        findings.extend(_parser(fi).dead_imports(fi, root))
    if not findings:
        return _pass("dead_imports", "Dead imports")
    file_count = len({f["file"] for f in findings})
    return CheckResult(
        id="dead_imports",
        label="Dead imports",
        score=max(0, 100 - len(findings) * 5),
        summary=f"{len(findings)} unused import(s) across {file_count} file(s)",
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 5. deep_nesting
# ---------------------------------------------------------------------------

NESTING_THRESHOLD = 4


def check_deep_nesting(files: list[FileInfo], root: Path) -> CheckResult:
    findings: list[Finding] = []
    for fi in files:
        findings.extend(_parser(fi).deep_nesting(fi, root))
    if not findings:
        return _pass("deep_nesting", "Deep nesting (>4 levels)")
    return CheckResult(
        id="deep_nesting",
        label="Deep nesting (>4 levels)",
        score=max(0, 100 - len(findings) * 2),
        summary=f"{len(findings)} instance(s) of nesting depth > {NESTING_THRESHOLD}",
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 6. large_functions
# ---------------------------------------------------------------------------

LARGE_FUNC_THRESHOLD = 50


def check_large_functions(files: list[FileInfo], root: Path) -> CheckResult:
    findings: list[Finding] = []
    for fi in files:
        findings.extend(_parser(fi).large_functions(fi, root))
    if not findings:
        return _pass("large_functions", "Large functions (>50 lines)")
    return CheckResult(
        id="large_functions",
        label="Large functions (>50 lines)",
        score=max(0, 100 - len(findings) * 8),
        summary=f"{len(findings)} function(s) over {LARGE_FUNC_THRESHOLD} lines",
        findings=findings,
    )


# ---------------------------------------------------------------------------
# 7. binary_or_generated
# ---------------------------------------------------------------------------

_LOCK_FILES = {
    "package-lock.json", "poetry.lock", "Pipfile.lock", "yarn.lock",
    "pnpm-lock.yaml", "composer.lock", "Gemfile.lock", "Cargo.lock",
}
_GENERATED_EXTENSIONS = {".pyc", ".pyo", ".min.js", ".map", ".min.css"}
_MIGRATION_PATTERN = re.compile(r"(^|\/)(\d{4}_|[0-9]{14}_|V\d+__)", re.IGNORECASE)


def check_binary_or_generated(files: list[FileInfo], root: Path) -> CheckResult:
    findings: list[Finding] = []
    for fi in files:
        rel = str(fi.path.relative_to(root))
        reason: str | None = None
        if fi.path.name in _LOCK_FILES:
            reason = "lock file"
        elif fi.extension in _GENERATED_EXTENSIONS:
            reason = f"generated/compiled ({fi.extension})"
        elif _MIGRATION_PATTERN.search(rel):
            reason = "ORM migration file"
        if reason:
            findings.append(Finding(file=rel, line=0, detail=reason))
    if not findings:
        return _pass("binary_or_generated", "Binary/generated files not ignored")
    return CheckResult(
        id="binary_or_generated",
        label="Binary/generated files not ignored",
        score=max(0, 100 - len(findings) * 10),
        summary=f"{len(findings)} generated/binary file(s) not gitignored",
        findings=findings,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pass(check_id: str, label: str) -> CheckResult:
    return CheckResult(id=check_id, label=label, score=100, summary="", findings=[])


_ALL_CHECKS = [
    check_large_files,
    check_no_llmignore,
    check_no_agents_md,
    check_dead_imports,
    check_deep_nesting,
    check_large_functions,
    check_binary_or_generated,
]


def run_all(files: list[FileInfo], root: Path) -> list[CheckResult]:
    return [check(files, root) for check in _ALL_CHECKS]
