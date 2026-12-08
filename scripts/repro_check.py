"""Nightly reproducibility check (DRG-176).

Runs the offline pipeline twice on synthetic data, each run in its own data and
artifact folders. It then compares the run report and key outputs by SHA-256 and
fails on any difference. Each run is also timed against the one-hour limit (AC-01).

    python scripts/repro_check.py --out artifacts/repro
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RUNTIME_LIMIT_S = 3600
RUN_COMMAND = [sys.executable, "-m", "drg.cli", "run-all", "--offline", "--no-lstm"]

# fields that change between runs for reasons other than the result
VOLATILE_KEYS = {"generated_at", "started_at", "finished_at", "created_at", "runtime_seconds", "elapsed_seconds"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalise(obj):
    """Drop volatile fields recursively so two identical runs hash the same."""
    if isinstance(obj, dict):
        return {k: normalise(v) for k, v in obj.items() if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [normalise(v) for v in obj]
    return obj


def report_hash(path: Path) -> str:
    payload = json.dumps(normalise(json.loads(path.read_text(encoding="utf-8"))), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


KEY_OUTPUTS = {
    "reports/run_report.json": report_hash,
    "reports/model_metrics.json": report_hash,
    "reports/sensitivity_grid.parquet": sha256_file,
}


def compare(run_a: Path, run_b: Path) -> list[str]:
    """Return one line per key output that is missing or differs between the runs."""
    problems: list[str] = []
    for rel, hasher in KEY_OUTPUTS.items():
        a, b = run_a / rel, run_b / rel
        if not a.exists() or not b.exists():
            problems.append(f"{rel}: missing in run {'A' if not a.exists() else 'B'}")
        elif hasher(a) != hasher(b):
            problems.append(f"{rel}: differs between runs")
    return problems


def runtime_problems(runtimes: dict[str, float], limit: float = RUNTIME_LIMIT_S) -> list[str]:
    """Flag any run that took longer than the limit."""
    return [
        f"{label} took {seconds:.0f}s, over the {limit:.0f}s limit"
        for label, seconds in runtimes.items()
        if seconds > limit
    ]


def run_once(label: str, out: Path) -> float:
    """Run the pipeline into out/<label> and return the wall-clock seconds it took."""
    base = out / label
    env = {
        **os.environ,
        "DRG_DATA_DIR": str(base / "data"),
        "DRG_ARTIFACT_DIR": str(base / "artifacts"),
        "MPLBACKEND": "Agg",
    }
    started = time.monotonic()
    subprocess.run(RUN_COMMAND, check=True, env=env)
    return time.monotonic() - started


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the pipeline twice and compare the outputs")
    parser.add_argument("--out", default="artifacts/repro", help="Folder for both runs and the summary")
    args = parser.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    runtimes = {"run A": run_once("run_a", out), "run B": run_once("run_b", out)}
    differences = compare(out / "run_a" / "artifacts", out / "run_b" / "artifacts")
    slow = runtime_problems(runtimes)

    summary = {
        "runtimes_seconds": runtimes,
        "runtime_limit_seconds": RUNTIME_LIMIT_S,
        "differences": differences,
        "over_limit": slow,
        "passed": not differences and not slow,
    }
    (out / "repro_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for line in differences + slow:
        print(f"FAIL {line}")
    print("reproducibility: PASSED" if summary["passed"] else "reproducibility: FAILED")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
