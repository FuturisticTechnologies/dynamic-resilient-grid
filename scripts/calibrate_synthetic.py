"""Calibrate the synthetic smart-meter generator and write the report (DRG-24).

    python scripts/calibrate_synthetic.py            # two years, fits the diversity exponent
    python scripts/calibrate_synthetic.py --quick    # one year, two neighbourhoods, no diversity fit

Exit status is 0 when every required calibration target and the data contract
pass, 1 otherwise. The report is written to ``artifacts/reports/calibration``
unless ``--out`` is given.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from drg.config import PROJECT_ROOT
from drg.data.synthetic import generate_synthetic_neighbourhoods
from drg.reporting.calibration_report import build_calibration_report

DEFAULT_OUT = PROJECT_ROOT / "artifacts" / "reports" / "calibration"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calibrate the synthetic demand generator.")
    parser.add_argument("--quick", action="store_true", help="one year, two neighbourhoods, no diversity fit")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder for the report")
    parser.add_argument("--seed", type=int, default=42, help="generator seed")
    args = parser.parse_args(argv)

    if args.quick:
        df = generate_synthetic_neighbourhoods(
            start="2013-01-01", end="2014-01-01", n_neighbourhoods=2, seed=args.seed
        )
    else:
        df = generate_synthetic_neighbourhoods(seed=args.seed)

    report = build_calibration_report(df, args.out, include_diversity=not args.quick)
    print(
        f"calibration: {'PASS' if report.passed else 'FAIL'} | "
        f"data contract: {'PASS' if report.contract_passed else 'FAIL'} | "
        f"report: {report.report_path}"
    )
    return 0 if report.passed and report.contract_passed else 1


if __name__ == "__main__":
    sys.exit(main())
