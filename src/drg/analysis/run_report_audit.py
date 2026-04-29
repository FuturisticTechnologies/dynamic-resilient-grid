"""Run report completeness audit (DRG-232).

A reader of ``run_report.json`` should be able to tell which configuration, which data and
which parameters a number came from. The audit reads the report and lists, for each item
that must be there, whether it is present, incomplete or missing:

* the config stamp (seed, config hash, package version, run time),
* the provenance counts for every data source,
* the parameter audit result,
* the dates of the data behind every section of the report.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from drg.analysis.report_io import update_run_report, write_report_table

PRESENT = "present"
INCOMPLETE = "incomplete"
MISSING = "missing"

CONFIG_STAMP_KEYS = ("master_seed", "config_hash", "package_version", "run_started")
DEFAULT_SOURCES = ("lcl", "weather", "ev_assumptions", "heat_pump_assumptions", "carbon_intensity")
PARAMETER_AUDIT_KEYS = ("status", "n_parameters", "n_unsourced")
AUDIT_STATUSES = ("passed", "passed with open items", "failed")
NON_ANALYST_SECTIONS = ("config_stamp", "provenance", "parameter_audit", "run_report_audit")


def load_run_report(path: str | Path) -> dict[str, Any]:
    """The report as a dict; a missing or unreadable file is an error, not an empty report."""
    file = Path(path)
    if not file.exists():
        raise FileNotFoundError(f"run report not found: {file}")
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"run report is not valid JSON: {file} ({error})") from error


def _blank(value: Any) -> bool:
    """None, an empty string and an empty container count as not filled in."""
    if value is None:
        return True
    if isinstance(value, (str, list, dict, tuple)) and len(value) == 0:
        return True
    return False


def _row(item: str, status: str, detail: str) -> dict[str, str]:
    return {"item": item, "status": status, "detail": detail}


def check_config_stamp(report: Mapping[str, Any], section: str = "config_stamp") -> list[dict[str, str]]:
    """Each stamp key must be present and filled in."""
    stamp = report.get(section)
    if not isinstance(stamp, Mapping):
        return [_row(f"{section}", MISSING, "no config stamp in the report")]
    rows = []
    for key in CONFIG_STAMP_KEYS:
        if key not in stamp:
            rows.append(_row(f"{section}.{key}", MISSING, "key not in the stamp"))
        elif _blank(stamp[key]):
            rows.append(_row(f"{section}.{key}", INCOMPLETE, "key is empty"))
        else:
            rows.append(_row(f"{section}.{key}", PRESENT, str(stamp[key])))
    return rows


def check_provenance(
    report: Mapping[str, Any], sources: tuple[str, ...] = DEFAULT_SOURCES, section: str = "provenance"
) -> list[dict[str, str]]:
    """Every expected source needs a row count; a count of zero is incomplete, not present."""
    provenance = report.get(section)
    if not isinstance(provenance, Mapping):
        return [_row(section, MISSING, "no provenance section in the report")]
    rows = []
    for source in sources:
        entry = provenance.get(source)
        if entry is None:
            rows.append(_row(f"{section}.{source}", MISSING, "source not listed"))
            continue
        count = entry.get("n_records") if isinstance(entry, Mapping) else entry
        if not isinstance(count, (int, float)) or isinstance(count, bool):
            rows.append(_row(f"{section}.{source}", INCOMPLETE, "no numeric record count"))
        elif count <= 0:
            rows.append(_row(f"{section}.{source}", INCOMPLETE, f"record count is {count}"))
        else:
            rows.append(_row(f"{section}.{source}", PRESENT, f"{int(count)} records"))
    extra = sorted(set(provenance) - set(sources))
    if extra:
        rows.append(_row(f"{section}.other_sources", PRESENT, ", ".join(extra)))
    return rows


def check_parameter_audit(
    report: Mapping[str, Any], section: str = "parameter_audit"
) -> list[dict[str, str]]:
    """The audit must say how many parameters it checked and how many have no source."""
    audit = report.get(section)
    if not isinstance(audit, Mapping):
        return [_row(section, MISSING, "no parameter audit result in the report")]
    rows = []
    for key in PARAMETER_AUDIT_KEYS:
        if key not in audit:
            rows.append(_row(f"{section}.{key}", MISSING, "key not in the audit result"))
        elif _blank(audit[key]):
            rows.append(_row(f"{section}.{key}", INCOMPLETE, "key is empty"))
        elif key == "status" and audit[key] not in AUDIT_STATUSES:
            rows.append(_row(f"{section}.{key}", INCOMPLETE, f"unknown status {audit[key]!r}"))
        else:
            rows.append(_row(f"{section}.{key}", PRESENT, str(audit[key])))
    unsourced = audit.get("n_unsourced")
    if isinstance(unsourced, (int, float)) and unsourced > 0:
        rows.append(
            _row(f"{section}.open_items", INCOMPLETE, f"{int(unsourced)} parameter(s) without a source")
        )
    return rows


def check_run_dates(report: Mapping[str, Any]) -> list[dict[str, str]]:
    """Each analyst section needs ``data_period`` with start and end dates, start not after end."""
    rows = []
    for name, section in report.items():
        if not isinstance(section, Mapping) or name in NON_ANALYST_SECTIONS:
            continue
        period = section.get("data_period")
        if not isinstance(period, Mapping):
            rows.append(_row(f"{name}.data_period", MISSING, "section has no data period"))
            continue
        try:
            start, end = pd.Timestamp(period["start"]), pd.Timestamp(period["end"])
        except (KeyError, ValueError, TypeError):
            rows.append(_row(f"{name}.data_period", INCOMPLETE, "start or end is missing or not a date"))
            continue
        if start > end:
            rows.append(
                _row(f"{name}.data_period", INCOMPLETE, f"start {start.date()} is after end {end.date()}")
            )
        else:
            rows.append(_row(f"{name}.data_period", PRESENT, f"{start.date()} to {end.date()}"))
    if not rows:
        rows.append(_row("sections", MISSING, "no analyst sections in the report"))
    return rows


def audit_run_report(report: Mapping[str, Any], sources: tuple[str, ...] = DEFAULT_SOURCES) -> pd.DataFrame:
    """One row per item that should be in the report."""
    rows = (
        check_config_stamp(report)
        + check_provenance(report, sources)
        + check_parameter_audit(report)
        + check_run_dates(report)
    )
    return pd.DataFrame(rows, columns=["item", "status", "detail"])


def completeness(table: pd.DataFrame) -> dict[str, Any]:
    """Counts by status and the percentage of items that are present."""
    counts = table["status"].value_counts().to_dict()
    total = int(len(table))
    present = int(counts.get(PRESENT, 0))
    return {
        "n_items": total,
        "n_present": present,
        "n_incomplete": int(counts.get(INCOMPLETE, 0)),
        "n_missing": int(counts.get(MISSING, 0)),
        "pct_present": round(100.0 * present / total, 1) if total else 0.0,
        "complete": bool(total) and present == total,
        "open_items": table.loc[table["status"] != PRESENT, "item"].tolist(),
    }


def write_run_report_audit(
    report_path: str | Path,
    report_dir: str | Path,
    *,
    sources: tuple[str, ...] = DEFAULT_SOURCES,
    run_date: str,
) -> dict[str, Any]:
    """Audit ``report_path``, write ``run_report_audit.csv`` and add a ``run_report_audit`` section.

    ``run_date`` (YYYY-MM-DD) dates the audit. The section is added after the audit is computed,
    so it does not audit itself.
    """
    report = load_run_report(report_path)
    table = audit_run_report(report, sources)
    summary = completeness(table)
    write_report_table(table, report_dir, "run_report_audit")
    update_run_report(report_path, "run_report_audit", summary, {"start": run_date, "end": run_date})
    return {"table": table, "summary": summary}


def unexpected_sources(report: Mapping[str, Any], sources: tuple[str, ...] = DEFAULT_SOURCES) -> list[str]:
    """Provenance entries for sources outside the expected list, so a renamed source is noticed."""
    provenance = report.get("provenance")
    if not isinstance(provenance, Mapping):
        return []
    return sorted(set(provenance) - set(sources))
