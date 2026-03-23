"""Entry point for the llmlean CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from llmlean.checks import run_all
from llmlean.report import print_json, print_text
from llmlean.scanner import scan


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 1

    files = scan(root)
    results = run_all(files, root)

    if args.json:
        print_json(root, files, results)
    else:
        print_text(root, files, results)

    return 0


def cmd_init(args: argparse.Namespace) -> int:
    import importlib.resources as pkg_resources

    root = Path(args.path).resolve()
    root.mkdir(parents=True, exist_ok=True)

    templates_pkg = "llmlean.templates"

    written: list[str] = []
    skipped: list[str] = []

    for dest_name, tmpl_name in [(".llmignore", "llmignore.txt"), ("AGENTS.md", "agents_md.txt")]:
        dest = root / dest_name
        try:
            ref = pkg_resources.files(templates_pkg).joinpath(tmpl_name)
            content = ref.read_text(encoding="utf-8")
        except Exception as exc:
            print(f"warning: could not read template {tmpl_name}: {exc}", file=sys.stderr)
            continue

        if dest.exists():
            skipped.append(dest_name)
        else:
            dest.write_text(content, encoding="utf-8")
            written.append(dest_name)

    for name in written:
        print(f"  created  {root / name}")
    for name in skipped:
        print(f"  skipped  {root / name}  (already exists)")

    if not written and not skipped:
        print("  nothing to do")

    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="llmlean",
        description="Token-efficiency scanner for LLM-assisted development.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # scan
    p_scan = sub.add_parser("scan", help="Scan a directory and print a report.")
    p_scan.add_argument("path", nargs="?", default=".", help="Directory to scan (default: cwd)")
    p_scan.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    # init
    p_init = sub.add_parser("init", help="Write .llmignore and AGENTS.md stubs.")
    p_init.add_argument("path", nargs="?", default=".", help="Directory to initialise (default: cwd)")

    args = parser.parse_args()

    if args.command == "scan":
        sys.exit(cmd_scan(args))
    elif args.command == "init":
        sys.exit(cmd_init(args))
