"""Carbon intensity projection compared with measured values (DRG-221)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.carbon_projection_check import (
    CARBON,
    difference_summary,
    error_by_year,
    indicative_values,
    monthly_comparison,
    monthly_means,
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


def test_projection_only_years_and_their_distance_from_the_overlap():
    measured, projection = _pair()
    only = projection_only_years(projection, _compare(measured, projection), periods_per_day=1)
    assert only["year"].tolist() == [2011, 2012, 2013, 2014]
    assert only["years_from_overlap"].tolist() == [4, 3, 2, 1]


def test_indicative_values_remove_the_overlap_bias_and_add_a_band():
    measured, projection = _pair()
    comparison = _compare(measured, projection)
    only = projection_only_years(projection, comparison, periods_per_day=1)
    values = indicative_values(
        projection, only, seasonal_bias(comparison), half_width=10.0, periods_per_day=1
    )
    july = values[values["month"] == "2012-07"].iloc[0]
    assert len(values) == 48
    assert july["projection"] == pytest.approx(245.0)
    assert july["bias_removed"] == pytest.approx(235.0)
    assert (july["lower"], july["upper"]) == pytest.approx((225.0, 245.0))


def test_trust_grade_bands():
    assert trust_grade(4.0) == "good"
    assert trust_grade(15.0) == "usable with caution"
    assert trust_grade(35.0) == "not reliable"


def test_statement_names_the_years_the_error_and_the_limit_of_the_evidence():
    measured, projection = _pair()
    comparison = _compare(measured, projection)
    only = projection_only_years(projection, comparison, periods_per_day=1)
    text = trust_statement(difference_summary(comparison), only)
    assert "2011-2014" in text
    assert "good" in text
    assert "+30.0 in 2016-03" in text
    assert "carried back, not demonstrated" in text


def test_statement_when_every_year_is_checked():
    measured, projection = _pair()
    projection = projection[projection["timestamp"] >= "2015-01-01"]
    comparison = _compare(measured, projection)
    only = projection_only_years(projection, comparison, periods_per_day=1)
    assert "Every year" in trust_statement(difference_summary(comparison), only)


def test_no_overlap_is_reported():
    measured = _daily("2015-01-01", "2015-12-31")
    projection = _daily("2011-01-01", "2013-12-31")
    with pytest.raises(ValueError, match="no month"):
        _compare(measured, projection)


def test_series_without_the_carbon_column_is_rejected():
    with pytest.raises(ValueError, match="needs"):
        monthly_means(pd.DataFrame({"timestamp": pd.date_range("2015-01-01", periods=3)}))


def test_report_writes_tables_and_a_dated_run_report_section(tmp_path):
    measured, projection = _pair()
    write_carbon_report(measured, projection, tmp_path, periods_per_day=1)
    section = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))[
        "carbon_projection_check"
    ]
    assert section["data_period"] == {"start": "2011-01-01", "end": "2016-12-31"}
    assert section["trust_grade"] == "good"
    assert section["projection_only_years"] == [2011, 2012, 2013, 2014]
    assert "2011-2014" in section["trust_statement"]
    assert (tmp_path / "carbon_projection_by_month.csv").exists()
