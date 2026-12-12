"""Share of fallback and synthetic values per pipeline run and per output (DRG-243)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from drg.analysis.fallback_share import (
    DASHBOARD_DATASETS,
    OUTPUT_TABLES,
    check_values,
    classify_source,
    classify_sources,
    count_sources,
    flag_runs,
    share_by_output,
    share_per_run,
    write_fallback_report,
)

PERIOD = {"start": "2013-01-01", "end": "2013-12-31"}


def _values() -> pd.DataFrame:
    """Four runs.

    run_A  live sources with a few interpolated weather and carbon values (4% and 6.25% fallback)
    run_B  offline: everything synthetic
    run_C  live, but a weather source the module does not know and no carbon values at all
    run_D  a large real demand table and ten synthetic weather values
    """
    rows = [
        ("run_A", "demand", "low-carbon-london", 1000),
        ("run_A", "weather", "open-meteo-era5", 480),
        ("run_A", "weather", "interpolated", 20),
        ("run_A", "carbon_intensity", "measured", 450),
        ("run_A", "carbon_intensity", "interpolated", 30),
        ("run_B", "demand", "synthetic", 1000),
        ("run_B", "weather", "synthetic", 500),
        ("run_B", "carbon_intensity", "synthetic", 500),
        ("run_C", "demand", "low-carbon-london", 1000),
        ("run_C", "weather", "open-meteo-era5", 450),
        ("run_C", "weather", "mystery-feed", 50),
        ("run_D", "demand", "low-carbon-london", 1000),
        ("run_D", "weather", "synthetic", 10),
        ("run_D", "carbon_intensity", "measured", 500),
    ]
    return pd.DataFrame(rows, columns=["run_id", "kind", "source", "n_values"])


def test_values_with_the_right_columns_pass():
    checked = check_values(_values())
    assert len(checked) == 14
    assert checked["n_values"].dtype.kind == "i"


def test_a_missing_column_is_rejected():
    with pytest.raises(ValueError, match="missing"):
        check_values(_values().drop(columns="source"))


def test_an_unknown_kind_is_rejected():
    values = _values()
    values.loc[0, "kind"] = "gas_price"
    with pytest.raises(ValueError, match="unknown kind"):
        check_values(values)


def test_a_negative_or_missing_count_is_rejected():
    values = _values()
    values.loc[0, "n_values"] = -1
    with pytest.raises(ValueError, match="zero or more"):
        check_values(values)
    values.loc[0, "n_values"] = None
    with pytest.raises(ValueError, match="zero or more"):
        check_values(values)


def test_sources_are_classified_by_kind():
    assert classify_source("weather", "open-meteo-era5") == "real"
    assert classify_source("weather", "climatology") == "fallback"
    assert classify_source("carbon_intensity", "measured") == "real"
    assert classify_source("carbon_intensity", "interpolated") == "fallback"
    assert classify_source("demand", "synthetic") == "fallback"
    assert classify_source("demand", "low-carbon-london") == "real"


def test_the_same_label_can_mean_different_things_for_different_kinds():
    assert classify_source("weather", "measured") == "unclassified"
    assert classify_source("carbon_intensity", "observed") == "unclassified"


def test_an_unknown_source_is_never_counted_as_real():
    origins = classify_sources(_values()).set_index("source")["origin"]
    assert origins["mystery-feed"] == "unclassified"


def test_counting_the_source_labels_of_a_pipeline_table():
    weather = pd.DataFrame({"source": ["open-meteo-era5"] * 7 + ["synthetic"] * 3})
    rows = count_sources("run_X", "weather", weather).set_index("source")
    assert rows["n_values"].to_dict() == {"open-meteo-era5": 7, "synthetic": 3}
    assert (rows["run_id"] == "run_X").all()


def test_a_table_without_labels_is_counted_as_unknown():
    rows = count_sources("run_X", "demand", pd.DataFrame({"demand_kwh": [1.0, 2.0, 3.0]}))
    assert rows["source"].tolist() == ["unknown"]
    assert rows["n_values"].tolist() == [3]
    assert classify_sources(rows)["origin"].tolist() == ["unclassified"]


def test_counted_rows_can_be_stacked_into_the_values_table():
    demand = pd.DataFrame({"source": ["low-carbon-london"] * 4})
    carbon = pd.DataFrame({"source": ["measured", None, "synthetic", "synthetic"]})
    stacked = pd.concat(
        [count_sources("r", "demand", demand), count_sources("r", "carbon_intensity", carbon)]
    )
    assert check_values(stacked)["n_values"].sum() == 8


def test_share_of_fallback_per_run_and_kind():
    shares = share_per_run(_values()).set_index(["run_id", "kind"])
    assert shares.loc[("run_A", "demand"), "share_fallback"] == 0.0
    assert shares.loc[("run_A", "weather"), "share_fallback"] == pytest.approx(0.04)
    assert shares.loc[("run_A", "carbon_intensity"), "share_fallback"] == pytest.approx(30 / 480)
    assert shares.loc[("run_B", "weather"), "share_fallback"] == 1.0
    assert shares.loc[("run_B", "weather"), "n_values"] == 500


def test_unclassified_values_are_reported_beside_the_fallback_share():
    shares = share_per_run(_values()).set_index(["run_id", "kind"])
    assert shares.loc[("run_C", "weather"), "unclassified_values"] == 50
    assert shares.loc[("run_C", "weather"), "share_unclassified"] == pytest.approx(0.1)
    assert shares.loc[("run_C", "weather"), "share_fallback"] == 0.0


def test_a_kind_with_no_rows_is_not_in_the_table():
    shares = share_per_run(_values())
    assert ("run_C", "carbon_intensity") not in set(zip(shares["run_id"], shares["kind"]))


def test_only_the_offline_run_is_above_the_limit():
    runs = flag_runs(share_per_run(_values())).set_index("run_id")
    assert runs["above_limit"].to_dict() == {"run_A": False, "run_B": True, "run_C": False, "run_D": True}
    assert runs.loc["run_B", "kinds_above_limit"] == "carbon_intensity; demand; weather"
    assert runs.loc["run_B", "share_fallback"] == 1.0
    assert runs.loc["run_A", "worst_kind"] == "carbon_intensity"
    assert runs.loc["run_A", "worst_share"] == pytest.approx(30 / 480)


def test_one_bad_input_is_enough_to_flag_a_run():
    runs = flag_runs(share_per_run(_values())).set_index("run_id")
    # the weather of run_D is all synthetic, though demand and carbon are real and make up most of the values
    assert runs.loc["run_D", "kinds_above_limit"] == "weather"
    assert runs.loc["run_D", "share_fallback"] < 0.01


def test_the_limit_can_be_changed():
    shares = share_per_run(_values())
    assert not flag_runs(shares, limit=0.07).set_index("run_id").loc["run_A", "above_limit"]
    assert flag_runs(shares, limit=0.05).set_index("run_id").loc["run_A", "above_limit"]
    with pytest.raises(ValueError, match="between 0 and 1"):
        flag_runs(shares, limit=1.5)


def test_a_run_with_no_values_for_an_input_is_incomplete():
    runs = flag_runs(share_per_run(_values())).set_index("run_id")
    assert runs["incomplete"].to_dict() == {"run_A": False, "run_B": False, "run_C": True, "run_D": False}
    assert runs.loc["run_C", "kinds_missing"] == "carbon_intensity"
    # an incomplete run is not a failing one
    assert not runs.loc["run_C", "above_limit"]


def test_the_expected_inputs_can_be_narrowed():
    shares = share_per_run(_values())
    runs = flag_runs(shares, expected_kinds=("weather", "demand")).set_index("run_id")
    assert not runs["incomplete"].any()


def test_the_share_of_an_output_comes_from_its_inputs():
    shares = share_per_run(_values())
    table = share_by_output(shares, OUTPUT_TABLES).set_index(["run_id", "output"])
    assert table.loc[("run_A", "stress_events"), "share_fallback"] == 0.0
    assert table.loc[("run_B", "stress_events"), "share_fallback"] == 1.0
    assert not table.loc[("run_A", "feature_table"), "above_limit"]
    assert table.loc[("run_B", "feature_table"), "above_limit"]
    assert (table["layer"] == "output_table").all()


def test_dashboard_datasets_use_their_own_inputs():
    shares = share_per_run(_values())
    table = share_by_output(shares, DASHBOARD_DATASETS, "dashboard_dataset").set_index(["run_id", "output"])
    assert table.loc[("run_B", "live_context"), "share_fallback"] == 1.0
    assert not table.loc[("run_A", "live_context"), "above_limit"]
    assert (table.reset_index()["layer"] == "dashboard_dataset").all()


def test_a_small_input_does_not_outweigh_a_large_one():
    shares = share_per_run(_values())
    table = share_by_output(shares, OUTPUT_TABLES).set_index(["run_id", "output"])
    # run_D: 10 synthetic weather values with 1000 real demand values is 1%, not the 50% an average gives
    assert table.loc[("run_D", "feature_table"), "share_fallback"] == pytest.approx(10 / 1010)
    assert table.loc[("run_A", "feature_table"), "share_fallback"] == pytest.approx(20 / 1500)
    assert table.loc[("run_A", "scenario_results"), "n_values"] == 1980


def test_an_output_built_from_a_missing_input_says_which():
    table = share_by_output(share_per_run(_values()), OUTPUT_TABLES).set_index(["run_id", "output"])
    assert table.loc[("run_C", "scenario_results"), "inputs_missing"] == "carbon_intensity"
    assert table.loc[("run_C", "stress_events"), "inputs_missing"] == ""
    # the share is worked out from the inputs that were recorded
    assert table.loc[("run_C", "scenario_results"), "n_values"] == 1500


def test_report_writes_the_tables_and_the_run_report_section(tmp_path):
    result = write_fallback_report(_values(), tmp_path, period=PERIOD)
    for name in ("fallback_share_by_input", "fallback_share_by_run", "fallback_share_by_output"):
        assert (tmp_path / f"{name}.csv").exists()
    section = json.loads((tmp_path / "run_report.json").read_text())["fallback_share"]
    assert section["data_period"] == PERIOD
    assert section["limit"] == 0.1
    assert section["runs"] == 4
    assert section["runs_above_limit"] == ["run_B", "run_D"]
    assert section["runs_incomplete"] == ["run_C"]
    assert section["share_fallback_by_run"]["run_B"] == 1.0
    assert section["unclassified_values"] == 50
    assert "output_table/stress_events" in section["outputs_above_limit"]["run_B"]
    assert "dashboard_dataset/live_context" in section["outputs_above_limit"]["run_B"]
    assert "run_A" not in section["outputs_above_limit"]
    assert len(result["by_output"]) == 4 * (len(OUTPUT_TABLES) + len(DASHBOARD_DATASETS))


def test_report_accepts_other_output_lists(tmp_path):
    result = write_fallback_report(
        _values(),
        tmp_path,
        period=PERIOD,
        outputs={"stress_events": ("demand",)},
        datasets={"live_context": ("weather",)},
    )
    assert set(result["by_output"]["output"]) == {"stress_events", "live_context"}
    assert len(result["by_output"]) == 8
