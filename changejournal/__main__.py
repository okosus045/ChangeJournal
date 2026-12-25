from __future__ import annotations
import argparse
import json
import sys
import subprocess
from pathlib import Path
from . import __version__
from .core import capture_windows, compare, load, render, save_new

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ChangeJournal — local Windows change inventory")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("capture", help="Write a new local Windows inventory")
    capture.add_argument("output", type=Path)
    diff = commands.add_parser("compare", help="Compare existing inventory files")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("current", type=Path)
    diff.add_argument("--lang", choices=["en", "ru"], default="en")
    diff.add_argument("--json", action="store_true", help="Machine-readable diff")
    diff.add_argument("--output", type=Path, help="Save JSON report to a new file")
    args = parser.parse_args(argv)
    try:
        if args.command == "capture":
            if args.output.exists():
                raise FileExistsError("Output already exists; choose a different name")
            snap = capture_windows()
            save_new(snap, args.output)
            print("Captured", len([x for x in snap["sections"].values() if x["status"] == "ok"]), "of", len(snap["sections"]), "sections")
        else:
            report = compare(load(args.baseline), load(args.current))
            if args.output:
                save_new(report, args.output)
            print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else render(report, args.lang), end="\n" if args.json else "")
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"ChangeJournal: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
