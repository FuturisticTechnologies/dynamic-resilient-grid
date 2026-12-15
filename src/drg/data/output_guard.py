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
