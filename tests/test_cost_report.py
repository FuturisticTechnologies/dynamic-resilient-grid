"""Cost report (DRG-177): only the resource group's cost is counted, grouped by service."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("cost_report", ROOT / "scripts" / "cost_report.py")
cost = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cost)

ROWS = [
    {"resourceGroup": "rg-drg-dev", "consumedService": "Microsoft.App", "pretaxCost": "12.50"},
    {"resourceGroup": "RG-DRG-DEV", "consumedService": "Microsoft.App", "pretaxCost": "7.50"},
    {"resourceGroup": "rg-drg-dev", "consumedService": "Microsoft.MachineLearningServices", "pretaxCost": "3"},
    {"resourceGroup": "rg-other", "consumedService": "Microsoft.Storage", "pretaxCost": "100"},
]


def test_only_the_resource_group_is_counted_and_grouped_by_service():
    totals = cost.summarise(ROWS, "rg-drg-dev")
    assert totals == {"Microsoft.App": 20.0, "Microsoft.MachineLearningServices": 3.0}


def test_report_includes_the_total():
    report = cost.render({"Microsoft.App": 20.0}, "rg-drg-dev", "2026-03-01", "2026-03-31")
    assert "**Total: 20.00**" in report
