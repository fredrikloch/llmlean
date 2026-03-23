"""Format and print llmlean scan results."""

from __future__ import annotations

import json
from pathlib import Path

from llmlean.checks import CheckResult
from llmlean.scanner import FileInfo, language_counts

PASS_THRESHOLD = 80
WARN_THRESHOLD = 40
LINE_WIDTH = 100


def _level(score: int) -> str:
    if score >= PASS_THRESHOLD:
        return "PASS"
    if score >= WARN_THRESHOLD:
        return "WARN"
    return "FAIL"


def _overall(results: list[CheckResult]) -> int:
    if not results:
        return 0
    return round(sum(r["score"] for r in results) / len(results))


def _lang_summary(files: list[FileInfo]) -> str:
    counts = language_counts(files)
    order = ["py", "js", "ts", "rs", "other"]
    parts = [f"{k}: {counts[k]}" for k in order if k in counts]
    return "  ".join(parts)


def print_text(root: Path, files: list[FileInfo], results: list[CheckResult]) -> None:
    overall = _overall(results)
    lang_str = _lang_summary(files)
    lang_part = f"  ({lang_str})" if lang_str else ""

    print(f"\nllmlean report — {root} — {len(files)} files{lang_part}\n")

    label_w = max(len(r["label"]) for r in results) + 2
    for r in results:
        level = _level(r["score"])
        label = r["label"].ljust(label_w)
        score_str = str(r["score"]).rjust(3)
        suffix = f"   {r['summary']}" if r["summary"] else ""
        line = f"  [{level}] {label} {score_str}{suffix}"
        print(line[:LINE_WIDTH])

    print(f"\n  Overall score: {overall}\n")

    for r in results:
        if _level(r["score"]) == "PASS":
            continue
        print(f"--- {r['id']} ---")
        for item in r["findings"][:20]:
            loc = f":{item['line']}" if item["line"] else ""
            line = f"  {item['file']}{loc}  {item['detail']}"
            print(line[:LINE_WIDTH])
        remaining = len(r["findings"]) - 20
        if remaining > 0:
            print(f"  ... and {remaining} more")
        print()

    print("  Run `llmlean init` to generate .llmignore and AGENTS.md stubs.\n")


def print_json(root: Path, files: list[FileInfo], results: list[CheckResult]) -> None:
    output = {
        "path": str(root),
        "files_scanned": len(files),
        "overall_score": _overall(results),
        "languages": language_counts(files),
        "checks": list(results),
    }
    print(json.dumps(output, indent=2))
