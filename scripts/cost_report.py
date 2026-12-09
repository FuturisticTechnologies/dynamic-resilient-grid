"""Monthly cost summary for the DRG resource group (DRG-177, NFR-12).

    python scripts/cost_report.py --resource-group rg-drg-prod \
        --start 2026-03-01 --end 2026-03-31 --out cost_report.md

Reads `az consumption usage list` output (JSON on stdin or from a file) and writes a
markdown table of cost per resource type for the resource group.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def summarise(rows: list[dict], resource_group: str) -> dict[str, float]:
    """Sum pre-tax cost per resource type for rows in the given resource group."""
    totals: dict[str, float] = defaultdict(float)
    for row in rows:
        if str(row.get("resourceGroup", "")).lower() != resource_group.lower():
            continue
        kind = row.get("consumedService") or row.get("meterCategory") or "other"
        totals[kind] += float(row.get("pretaxCost") or 0)
    return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))


def render(totals: dict[str, float], resource_group: str, start: str, end: str) -> str:
    lines = [
        f"### Cost report: {resource_group} ({start} to {end})",
        "",
        "| Service | Cost |",
        "|---|---|",
    ]
    lines += [f"| {service} | {cost:,.2f} |" for service, cost in totals.items()]
    lines += ["", f"**Total: {sum(totals.values()):,.2f}**"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monthly cost report for a resource group")
    parser.add_argument("--resource-group", required=True)
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--usage-json", default=None, help="read usage from a file instead of Azure")
    parser.add_argument("--out", default="cost_report.md")
    args = parser.parse_args(argv)

    if args.usage_json:
        rows = json.loads(Path(args.usage_json).read_text(encoding="utf-8"))
    else:
        raw = subprocess.run(
            ["az", "consumption", "usage", "list", "--start-date", args.start,
             "--end-date", args.end, "-o", "json", "--only-show-errors"],
            capture_output=True, text=True, check=True,
        ).stdout
        rows = json.loads(raw)

    report = render(summarise(rows, args.resource_group), args.resource_group, args.start, args.end)
    Path(args.out).write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
