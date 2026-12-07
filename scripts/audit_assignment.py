"""Print the DRG-144 assignment audit for the configured settings.

Usage: python scripts/audit_assignment.py
Uses illustrative household ids and random reads; it checks the rule, not data.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from drg.analysis.assignment_audit import balance_report, reproducibility_check, salt_sensitivity
from drg.config import load_config
from drg.data.aggregation import assign_neighbourhoods
from drg.data.assignment import assignment_report, assignment_settings


def main() -> None:
    cfg = load_config()
    s = assignment_settings(cfg)
    n, size, salt = s["n_neighbourhoods"], s["households_per_neighbourhood"], s["salt"]
    ids = [f"MAC{i:06d}" for i in range(int(n * size * 1.25))]
    rng = np.random.default_rng(cfg.seed)
    reads = pd.DataFrame({"household_id": ids, "demand_kwh": rng.gamma(2.0, 0.1, len(ids))})

    print("rule:", assignment_report(cfg)["rule"], "\n")
    print("reproducibility:", reproducibility_check(ids, n, size, salt))
    print("\nsalt sensitivity:\n", salt_sensitivity(ids, n, size, [salt, salt + "-b", salt + "-c"]))
    print("\nbalance:\n", balance_report(reads, assign_neighbourhoods(ids, n, size, salt)))


if __name__ == "__main__":
    main()
