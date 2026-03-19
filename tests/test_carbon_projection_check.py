"""Carbon intensity projection compared with measured values (DRG-221)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.carbon_projection_check import (
    CARBON,
    difference_summary,
    error_by_year,
    monthly_comparison,
    monthly_means,
    indicative_values,
    projection_only_years,
    seasonal_bias,
    trust_grade,
    trust_statement,
    write_carbon_report,
)


def _daily(start: str, end: str, extra: float = 0.0) -> pd.DataFrame:
    """One value a day: 200 plus 5 for each month number, so every month has its own level."""
    days = pd.date_range(start, end, freq="D")
    return pd.DataFrame({"timestamp": days, CARBON: 200.0 + 5.0 * days.month + extra})


def _pair() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Measured 2015-2016; projection 2011-2016 that runs 10 high, and 30 high in March 2016."""
    measured = _daily("2015-01-01", "2016-12-31")
    projection = _daily("2011-01-01", "2016-12-31", extra=10.0)
    march = (projection["timestamp"] >= "2016-03-01") & (projection["timestamp"] < "2016-04-01")
    projection.loc[march, CARBON] += 20.0
    return measured, projection


def _compare(measured, projection):
    return monthly_comparison(measured, projection, periods_per_day=1)


def test_monthly_means_report_coverage():
    table = monthly_means(_daily("2015-01-01", "2015-02-14"), periods_per_day=1)
    assert table.loc["2015-01", "coverage"] == pytest.approx(1.0)
    assert table.loc["2015-02", "coverage"] == pytest.approx(14 / 28)


def test_overlap_months_are_compared_with_the_known_difference():
    comparison = _compare(*_pair())
    assert len(comparison) == 24
    assert comparison["year"].unique().tolist() == [2015, 2016]
    assert comparison.loc[comparison["month"] == "2015-06", "difference"].iloc[0] == pytest.approx(10.0)


def test_summary_gives_average_and_largest_difference():
    summary = difference_summary(_compare(*_pair()))
    assert summary["mean_difference"] == pytest.approx((23 * 10 + 30) / 24)
    assert summary["largest_difference"] == pytest.approx(30.0)
    assert summary["largest_difference_month"] == "2016-03"
    assert summary["overlap_years"] == [2015, 2016]


def test_a_thinly_covered_month_is_left_out():
    measured, projection = _pair()
    measured = measured[~((measured["timestamp"] >= "2015-01-11") & (measured["timestamp"] < "2015-02-01"))]
    comparison = _compare(measured, projection)
    assert len(comparison) == 23
    assert "2015-01" not in comparison["month"].tolist()


def test_seasonal_bias_shows_the_march_excess():
    bias = seasonal_bias(_compare(*_pair())).set_index("calendar_month")
    assert bias.loc[3, "mean_difference"] == pytest.approx(20.0)
    assert bias.loc[7, "mean_difference"] == pytest.approx(10.0)


def test_error_by_year():
    by_year = error_by_year(_compare(*_pair())).set_index("year")
    assert by_year.loc[2015, "mean_abs_difference"] == pytest.approx(10.0)
    assert by_year.loc[2016, "mean_abs_difference"] == pytest.approx((11 * 10 + 30) / 12)
