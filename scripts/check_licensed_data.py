"""Block Low Carbon London (LCL) smart-meter data from git and images (DRG-168).

    python scripts/check_licensed_data.py FILE [FILE ...]   # pre-commit
    python scripts/check_licensed_data.py --all              # every tracked file (CI)

Exit 0 when clean, 1 when a licensed-looking file is found.
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
from pathlib import Path

NAME_PATTERNS = ["*lcl*", "*smartmeter*", "*smart_meter*"]
HEADER_MARKERS = ("lclid", "stdortou", "kwh/hh")
DATA_SUFFIXES = {".csv", ".tsv", ".txt", ".dat", ".parquet", ".gz", ".zip", ".xlsx"}
SCANNED_SUFFIXES = {".csv", ".tsv", ".txt", ".dat"}
EXEMPT = {"scripts/check_licensed_data.py"}
# nothing under these folders is ever committed, whatever it is called (DRG-146, AC-16)
WORKING_AREAS = ("data/raw/", "data/interim/")


def violations(path: Path) -> list[str]:
    name = path.name.lower()
    if path.as_posix().lower().startswith(WORKING_AREAS) and name != ".gitkeep":
        return [f"{path}: raw and household-level working files are never committed"]
    if path.suffix.lower() in DATA_SUFFIXES and any(fnmatch.fnmatch(name, p) for p in NAME_PATTERNS):
        return [f"{path}: filename looks like licensed smart-meter data"]
    if path.suffix.lower() not in SCANNED_SUFFIXES or not path.is_file():
        return []
    head = path.open("rb").read(4096).decode("utf-8", errors="ignore").lower()
    if any(marker in head for marker in HEADER_MARKERS):
        return [f"{path}: header matches the LCL extract layout"]
    return []


def tracked_files() -> list[Path]:
    out = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout
    return [Path(line) for line in out.splitlines()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reject licensed smart-meter data")
    parser.add_argument("files", nargs="*")
    parser.add_argument("--all", action="store_true", help="check every git-tracked file")
    args = parser.parse_args(argv)

    paths = tracked_files() if args.all else [Path(f) for f in args.files]
    found: list[str] = []
    for path in paths:
        if path.as_posix() in EXEMPT:
            continue
        found.extend(violations(path))

    for line in found:
        print(f"BLOCKED: {line}")
    if found:
        print(f"{len(found)} licensed-data violation(s); see docs/runbooks/data-licence.md")
        return 1
    print("licence guard: clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
