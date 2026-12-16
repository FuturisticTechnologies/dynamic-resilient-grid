"""Household identifiers must never leave the pipeline (DRG-146).

The LCL licence allows neighbourhood aggregates only. This module is the check that
every artefact, API payload and dashboard dataset passes before it is written, so
the licence is honoured by construction rather than by care.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

import pandas as pd

# identifiers compared after lower-casing and dropping every non-alphanumeric character,
# so ``household_id``, ``Household ID`` and ``LCLid`` are all caught
HOUSEHOLD_IDENTIFIERS = frozenset({"householdid", "household", "lclid", "meterid", "mpan", "mprn"})
_NON_ALNUM = re.compile(r"[^a-z0-9]")


class HouseholdDataLeak(ValueError):
    """Raised when an output would carry a household-level value."""


def _normal(name: object) -> str:
    return _NON_ALNUM.sub("", str(name).lower())


def household_columns(columns: Iterable[object]) -> list[str]:
    """The column names that identify a household, as they were written."""
    return sorted(str(c) for c in columns if _normal(c) in HOUSEHOLD_IDENTIFIERS)


def assert_no_household_columns(table: pd.DataFrame, destination: object = "output") -> None:
    """Refuse to write ``table`` when it carries a household identifier column."""
    leaked = household_columns(table.columns)
    if leaked:
        raise HouseholdDataLeak(f"{destination} carries household identifiers: {leaked}")


def suppress_small_counts(table: pd.DataFrame, minimum: int | None = None) -> pd.DataFrame:
    """Blank every value built from fewer than ``minimum`` households.

    A table with no household count column is returned unchanged: it holds no
    neighbourhood half-hour values for the rule to apply to.
    """
    from drg.analysis.small_number_check import MIN_HOUSEHOLDS, apply_suppression

    needed = {"neighbourhood_id", "timestamp"}
    counted = {"n_households_reporting", "n_households"} & set(table.columns)
    if not needed <= set(table.columns) or not counted:
        return table
    return apply_suppression(table, MIN_HOUSEHOLDS if minimum is None else minimum)


def guard_table(table: pd.DataFrame, destination: object = "output") -> pd.DataFrame:
    """The table that may be written: no household column, small counts suppressed."""
    assert_no_household_columns(table, destination)
    return suppress_small_counts(table)


def assert_payload_aggregate(payload: Any, destination: object = "payload") -> Any:
    """Check an API payload's keys, at any depth, for household identifiers."""
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            leaked = household_columns(item.keys())
            if leaked:
                raise HouseholdDataLeak(f"{destination} carries household identifiers: {leaked}")
            stack.extend(item.values())
        elif isinstance(item, (list, tuple)):
            stack.extend(item)
    return payload
