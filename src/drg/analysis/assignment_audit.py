"""Analyst audit of the household -> neighbourhood assignment (DRG-144).

Answers three questions an analyst is asked about the grouping:

* is it reproducible (same ids and settings -> same table, any order)?
* how sensitive is it to the salt (share of households that change group)?
* are the groups balanced (size and mean demand per group)?

Used by ``scripts/audit_assignment.py``; it reads nothing but what is passed in.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import pandas as pd

from drg.data.aggregation import assign_neighbourhoods, registered_counts


def reproducibility_check(ids: Iterable[object], n: int, size: int, salt: str) -> dict[str, bool]:
    ids = list(ids)
    base = assign_neighbourhoods(ids, n, size, salt)
    return {
        "same_on_rerun": base == assign_neighbourhoods(ids, n, size, salt),
        "same_when_reversed": base == assign_neighbourhoods(ids[::-1], n, size, salt),
    }


def salt_sensitivity(ids: Iterable[object], n: int, size: int, salts: Sequence[str]) -> pd.DataFrame:
    """Share of households whose group differs from the first salt's."""
    ids = list(ids)
    ref = assign_neighbourhoods(ids, n, size, salts[0])
    rows = []
    for salt in salts:
        other = assign_neighbourhoods(ids, n, size, salt)
        shared = ref.keys() & other.keys()
        moved = sum(ref[h] != other[h] for h in shared)
        rows.append(
            {
                "salt": salt,
                "households_compared": len(shared),
                "share_changed_group": moved / len(shared) if shared else 0.0,
            }
        )
    return pd.DataFrame(rows)


def balance_report(readings: pd.DataFrame, membership: dict[str, str]) -> pd.DataFrame:
    """Group size and mean demand per read, by neighbourhood."""
    df = readings.assign(household_id=readings["household_id"].astype(str))
    df["neighbourhood_id"] = df["household_id"].map(membership)
    df = df.dropna(subset=["neighbourhood_id"])
    demand = df.groupby("neighbourhood_id")["demand_kwh"].mean().rename("mean_kwh_per_read")
    size = pd.Series(registered_counts(membership), name="n_households")
    return pd.concat([size, demand], axis=1).rename_axis("neighbourhood_id").reset_index()
