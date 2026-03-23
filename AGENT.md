# AGENT.md — llmlean

## Overview

`llmlean` is a Python CLI tool that scans a local codebase and produces an actionable token-efficiency report. It helps developers reduce token usage in LLM-assisted development sessions (Claude Code, Cursor, Copilot, etc.). All analysis is local — no API calls, no network, works fully offline.

## Stack

- **Language:** Python 3.10+
- **Package manager:** `uv` (do not use pip or setup.py)
- **Key dependency:** `pathspec` (for .gitignore-style ignore patterns)
- **Dev dependencies:** `pytest`, `ruff`
- **Build backend:** `hatchling`

## File map

```
llmlean/
  src/
    llmlean/
      __init__.py         # package init
      cli.py              # entry point — argparse wiring (scan, init subcommands)
      scanner.py          # walk file tree, apply .gitignore/.llmignore rules
      checks.py           # 7 check functions, each returns {id, label, score, finding, files[]}
      report.py           # format and print text + JSON output
      templates/
        agents_md.txt     # AGENTS.md starter template written by `llmlean init`
        llmignore.txt     # .llmignore starter template written by `llmlean init`
  pyproject.toml          # managed by uv — do NOT hand-edit deps section
  README.md
```

## CLI interface

```
llmlean scan [path]         # scan a directory (default: cwd)
llmlean scan [path] --json  # machine-readable JSON output
llmlean init [path]         # write .llmignore + AGENTS.md stubs to path
```

The `scan` subcommand is the primary command. `init` is a convenience bootstrapper.

## Checks (checks.py)

Each check function signature: `check_*(files: list[FileInfo]) -> CheckResult`

Return dict shape: `{ "id": str, "label": str, "score": int, "finding": str, "files": list }`

Score is 0–100 (100 = no issues).

| ID | Rule |
|----|------|
| `large_files` | Flag source files over 300 lines |
| `no_llmignore` | Warn if `.llmignore` or `.claudeignore` is absent at root |
| `no_agents_md` | Warn if `AGENTS.md`, `CLAUDE.md`, or `CURSOR_RULES` is absent at root |
| `dead_imports` | Python only — detect imported names never used in the file body (use `ast`, no external deps) |
| `deep_nesting` | Flag functions with indentation depth > 4 levels (heuristic: leading spaces / indent_size) |
| `large_functions` | Flag functions/methods over 50 lines (use `ast` for Python, line-count heuristic for others) |
| `binary_or_generated` | Flag lock files, `*.pyc`, `*.min.js`, `*.map`, migration files that are not gitignored |

## Scanner rules (scanner.py)

- Respect `.gitignore` patterns via `pathspec`
- Also respect `.llmignore` and `.claudeignore` if present
- Always skip: `.git/`, `.venv/`, `node_modules/`, `__pycache__/`, `dist/`, `build/`, and any hidden dirs
- Per-file data collected: `path`, `extension`, `line_count`, `size_bytes`

## Report format (report.py)

Use only stdlib — no `rich`, no `colorama`.

**Text output:**
```
llmlean report — [path] — [file_count] files scanned

[PASS] no_llmignore          100
[WARN] large_files            62   3 files over 300 lines
[FAIL] dead_imports            0   14 unused imports across 6 files

Overall score: 74

--- large_files ---
  src/llmlean/checks.py  342 lines
  ...

Run `llmlean init` to generate .llmignore and AGENTS.md stubs.
```

**JSON output (`--json`):**
```json
{
  "path": "...",
  "files_scanned": 12,
  "overall_score": 74,
  "checks": [
    { "id": "...", "label": "...", "score": 100, "finding": "...", "files": [] }
  ]
}
```

Overall score = weighted average of all check scores. Keep each output line under 100 chars.

## Conventions

- No external services, no API calls, fully offline
- All file I/O goes through `scanner.py`; checks operate on the collected `FileInfo` list
- `cli.py` should be thin — parse args, call scanner, call checks, call report
- Use `ast` module for all Python AST analysis; never shell out
- Template files in `templates/` are plain text, read at runtime with `importlib.resources`
- Score thresholds: PASS ≥ 80, WARN ≥ 40, FAIL < 40
- Lines per file limit for the tool's own source: aim for < 200 lines per file

## Build order

When implementing from scratch, follow this order and verify each step:

1. Run bootstrap: `uv init llmlean --package && cd llmlean && uv add pathspec && uv add --dev pytest ruff`
2. Verify `pyproject.toml` script entry point: `llmlean = "llmlean.cli:main"`
3. `scanner.py` — file walker + ignore rules
4. `checks.py` — all 7 checks
5. `report.py` — text + JSON output
6. `cli.py` — argparse wiring
7. `templates/agents_md.txt` and `templates/llmignore.txt`
8. `README.md`

## Do not read

- `.venv/` — virtual environment managed by uv
- `__pycache__/` — compiled bytecode
- `uv.lock` — lockfile, do not edit manually
- Any `*.pyc` files
