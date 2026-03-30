"""Load factor and diversity factor by neighbourhood (DRG-224)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.load_diversity import (
    diversity_from_assumption,
    diversity_from_household_peaks,
    explain_flags,
    factor_table,
    flag_outside_range,
    group_table,
    seasonal_load_factors,
    write_factor_report,
)


def _site(nid: str, base: float, spike: float, households: int = 100) -> pd.DataFrame:
    """One hundred half-hours: ``base`` kWh everywhere except one half-hour at ``spike``."""
    values = [base] * 99 + [spike]
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2013-01-07", periods=100, freq="30min"),
            "neighbourhood_id": nid,
            "demand_kwh": values,
            "n_households_registered": households,
            "n_households_reporting": households,
        }
    )


def _demand() -> pd.DataFrame:
    """N01 load factor 0.505, N02 0.109 (one extreme half-hour), N03 1.0 (flat)."""
    return pd.concat(
        [_site("N01", 5.0, 10.0), _site("N02", 1.0, 10.0), _site("N03", 5.0, 5.0)], ignore_index=True
    )


def test_load_factor_is_mean_over_peak():
    table = group_table(_demand()).set_index("neighbourhood_id")
    assert table.loc["N01", "load_factor"] == pytest.approx((99 * 5.0 + 10.0) / 100 / 10.0)
    assert table.loc["N02", "load_factor"] == pytest.approx(1.09 / 10.0)
    assert table.loc["N03", "load_factor"] == pytest.approx(1.0)
    assert table.loc["N01", "peak_kw"] == pytest.approx(20.0)  # 10 kWh in half an hour


def test_seasonal_load_factor_has_one_row_per_neighbourhood_and_season():
    seasonal = seasonal_load_factors(_demand())
    assert seasonal["season"].unique().tolist() == ["winter"]
    assert len(seasonal) == 3


def test_half_hours_with_too_few_households_reporting_are_ignored():
    demand = _demand()
    spike = (demand["neighbourhood_id"] == "N01") & (demand["demand_kwh"] == 10.0)
    demand.loc[spike, "n_households_reporting"] = 10  # 10% of homes: the spike is a partial reading
    table = group_table(demand).set_index("neighbourhood_id")
    assert table.loc["N01", "load_factor"] == pytest.approx(1.0)
    assert table.loc["N01", "half_hours"] == 99


def test_assumed_household_maximum_gives_the_implied_diversity():
    diversity = diversity_from_assumption(group_table(_demand()), household_max_kw=6.0)
    assert diversity["N01"] == pytest.approx(100 * 6.0 / 20.0)
    assert diversity["N03"] == pytest.approx(100 * 6.0 / 10.0)


def _household_peaks() -> pd.DataFrame:
    """One hundred N01 homes, each with a 0.4 kWh half-hour at its own maximum."""
    return pd.DataFrame(
        {"neighbourhood_id": "N01", "household_id": [f"H{i}" for i in range(100)], "peak_kwh": 0.4}
    )


def test_household_peaks_give_the_measured_diversity():
    diversity = diversity_from_household_peaks(_household_peaks(), group_table(_demand()))
    assert diversity["N01"] == pytest.approx(100 * 0.4 / 0.5 / 20.0)  # 80 kW of own maxima over a 20 kW peak
    assert list(diversity.index) == ["N01"]


def test_factor_table_says_which_method_each_figure_used():
    table = factor_table(_demand(), _household_peaks()).set_index("neighbourhood_id")
    assert table.loc["N01", "diversity_method"] == "household peaks"
    assert table.loc["N02", "diversity_method"] == "assumed household maximum"
    assert table.loc["N01", "diversity_factor"] == pytest.approx(4.0)
    assert table.loc["N01", "admd_kw_per_household"] == pytest.approx(0.2)


def test_factors_outside_the_range_are_flagged():
    flagged = flag_outside_range(factor_table(_demand(), _household_peaks())).set_index("neighbourhood_id")
    assert flagged["load_factor_status"].to_dict() == {"N01": "within", "N02": "below", "N03": "above"}
    assert flagged.loc["N01", "diversity_factor_status"] == "within"
    assert bool(flagged.loc["N01", "outside_range"]) is False
    assert bool(flagged.loc["N02", "outside_range"]) is True


def test_a_range_can_be_changed():
    flagged = flag_outside_range(factor_table(_demand()), {"load_factor": (0.05, 1.0)}).set_index(
        "neighbourhood_id"
    )
    assert flagged["load_factor_status"].eq("within").all()


def test_each_flag_is_explained_from_the_numbers():
    flagged = explain_flags(flag_outside_range(factor_table(_demand(), _household_peaks()))).set_index(
        "neighbourhood_id"
    )
    assert flagged.loc["N01", "explanation"] == ""
    assert "extreme half-hours" in flagged.loc["N02", "explanation"]
    assert "unusually flat" in flagged.loc["N03", "explanation"]
    assert "assumed household maximum" in flagged.loc["N03", "explanation"]


def test_a_small_group_is_explained_by_its_size():
    small = pd.concat([_site("N09", 5.0, 10.0, households=20)], ignore_index=True)
    flagged = explain_flags(flag_outside_range(factor_table(small), {"diversity_factor": (30.0, 40.0)}))
    assert "only 20 households" in flagged["explanation"].iloc[0]


def test_report_lists_flagged_neighbourhoods_with_the_range_source(tmp_path):
    write_factor_report(_demand(), tmp_path, household_peaks=_household_peaks())
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))["load_diversity"]
    assert sorted(section["flagged"]) == ["N02", "N03"]
    assert section["ranges"]["load_factor"] == [0.3, 0.55]
    assert "confirm" in section["range_source"]
    assert section["data_period"] == {"start": "2013-01-07", "end": "2013-01-09"}
    assert section["diversity_methods"] == ["assumed household maximum", "household peaks"]
    assert (tmp_path / "load_factor_by_season.csv").exists()


def test_missing_columns_are_reported():
    with pytest.raises(ValueError, match="demand_kwh"):
        group_table(_demand().drop(columns=["demand_kwh"]))
