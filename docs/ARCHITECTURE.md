# DRG architecture

This document explains *why* the system is built the way it is. For how to run it, see the
[README](../README.md).

---

## 1. Design principles

1. **Stages are pure functions over tables.** Each stage reads a parquet table, returns a parquet
   table, and caches its output. Any stage can be re-run alone (`python -m drg.cli features`), and
   the Azure ML job and the local CLI call the *same* functions — there is no second code path for
   the cloud.
2. **One feature builder.** Training, streaming replay and the API all call
   `drg.features.engineering`. Train/serve skew is a class of bug that cannot occur here, and the
   replay engine deliberately reloads the cached carbon-intensity series so that even the exogenous
   columns match.
3. **Never claim data you do not have.** Every derived series carries a `source` column, and the
   pipeline degrades in documented steps (measured → climatology proxy → synthetic) rather than
   failing or silently fabricating.
4. **Thresholds are fixed before scenarios run.** Stress is measured against the historical
   baseline, so electrification raises the measured stress rather than moving the goalposts.
5. **Physical sanity is asserted, not assumed.** The simulation reports ADMD per technology and
   kWh per car per day; tests assert charger and heat-pump ratings are never exceeded and that
   daily EV energy stays in the range implied by UK average mileage.

---

## 2. Data flow

### 2.1 Ingestion (`drg.data`)

The Low Carbon London half-hourly release is several GB of CSV with columns
`LCLid, stdorToU, DateTime, KWH/hh (per half hour)`. `lcl_loader` reads it with
`pandas.read_csv(chunksize=...)` and **aggregates inside the chunk loop**, so peak memory is
proportional to `chunk_size`, not to the file — this is what keeps the 8 GB requirement in the
proposal honest.

Households become "neighbourhoods" through a stable BLAKE2b hash of the meter id modulo the
configured group count. The hash is stable across processes and runs (unlike Python's `hash()`,
which is salted per process), so group membership is reproducible.

Cleaning then: regularises the 30-minute grid, excludes whole days with fewer than `min_coverage`
of their 48 readings present (judged before any repair), flags readings more than
`outlier_mad_threshold` x MAD from the median and sets them to missing (never clipped), and
interpolates runs of at most `max_gap_periods` missing half-hours. Longer runs stay missing. Counts
per neighbourhood go to `data_quality.json` (DRG-143).

### 2.2 Context APIs (`drg.data.external_apis`)

| Service | Why this one |
|---|---|
| Open-Meteo ERA5 archive | free, no key, and its archive genuinely covers 2011–2014, so historical temperature for the study period is observed rather than modelled |
| Open-Meteo forecast | free live conditions and short-term forecast |
| National Grid ESO Carbon Intensity | the authoritative GB source; free, no key, half-hourly, national and regional |
| OpenWeatherMap | used for live conditions when a key is configured |

Every call is retried with exponential backoff (`tenacity`), disk-cached (`requests-cache`), and
falls back deterministically. The carbon API archive starts in 2018; for earlier study periods the
client pulls one reference year and projects a **month × half-hour median climatology** onto the
study index, tagging every row `climatology-proxy`.

### 2.3 Features (`drg.features.engineering`)

| Group | Columns |
|---|---|
| Calendar | hour, `period_of_day` (0–47), day of week, month, season, week of year, weekend flag, UK bank-holiday flag, evening-peak flag |
| Cyclical | sin/cos of period, day of week and day of year — so linear models see periodicity as smoothly as trees do |
| Lags | t-1, t-2, t-3, t-48 (yesterday), t-96, t-336 (last week) |
| Rolling | mean / std / min / max over 3 h, 1 day and 1 week, all computed on `shift(1)` |
| Dynamics | ramp rate, ramp acceleration, daily and weekly deltas, load factor |
| Exogenous | temperature, heating degrees, cooling degrees, lagged and smoothed temperature, HDD × evening interaction, carbon intensity |

Two invariants are enforced and tested: rolling statistics are built from **shifted** values (never
including the current observation), and `groupby("neighbourhood_id")` means no lag ever crosses a
site boundary.

### 2.4 Model-ready dataset (`drg.features.dataset`, DRG-51)

The feature table is materialised once, as **one artefact per neighbourhood**:
`data/processed/model_ready/model_ready_<site>_<config hash>.parquet`. Each artefact is
feature-complete (every engineered feature plus `target`) and carries a `split` column
(`train` / `validation` / `test`). The label is assigned once from `models.val_size_days` and
`models.test_size_days`, so no stage can choose its own split. `train_models` and the SHAP stage
read it back with `split_frames`, so every model is fitted, early-stopped and scored on the same
rows.

`manifest.json` records the config hash, a SHA-256 fingerprint of each upstream table (cleaned
demand, weather, carbon), the split boundaries, row counts per split and the feature columns. The
hash covers only the settings that shape the dataset (data, features, split windows, location
and context switches, the heat-pump base temperature and the seed). Training runs reuse the
artefacts until that hash or an upstream fingerprint changes, or a file is missing.
`drg features --force` rebuilds them unconditionally.

---

## 3. Forecasting (`drg.models`)

The ladder exists so that the headline number means something: a 3.4 % MAPE is only impressive
against the 7.7 % that a seasonal-naive rule achieves on the same window.

- **Splitting** is chronological and defined once in config (`drg.models.windows.SplitWindows`):
  train from the start of the usable series, a validation window for early stopping and champion
  selection, then a held-out 60-day test window used only for final reporting. Every model
  in the harness uses the same windows, and the resolved dates are saved to
  `reports/split_windows.json` for later stages to reuse.
- **Rolling-origin cross-validation** (`TimeSeriesSplit`) re-fits the champion on five expanding
  windows to show the test result is stable.
- **Metrics** go beyond accuracy: MAE, RMSE, MAPE, sMAPE, R², bias, P95 absolute error, and then
  the two that matter operationally — accuracy restricted to the evening peak, and
  precision/recall/F1 when the forecast is used as a stress alarm against the P95 threshold.
- **The served champion is always a tabular model.** Sequence models take a frame, not a design
  matrix; if one wins on RMSE the trainer says so in the log and still saves XGBoost as
  `best_model.joblib`, because that is what the API and replay engine can call.

`ModelBundle` stores the estimator together with its feature column order, kind, training window
and metrics, plus a JSON sidecar. The same artifact is loaded by the CLI, the dashboard, the
FastAPI service and the Azure ML online endpoint.

---

## 4. Stress detection (`drg.stress`)

Stress is defined statistically because the dataset carries no transformer ratings:

- **primary**: demand ≥ the 95th percentile of that neighbourhood's history;
- **sensitivity**: demand ≥ mean + 2 standard deviations.

Consecutive flagged half-hours collapse into **events** (minimum 2 periods = 1 hour), each carrying
duration, peak, exceedance in kWh and %, energy above threshold, season and start period. Site
summaries report frequency, hours per week, event counts and durations, peak-to-threshold ratio and
load factor; profiles break stress down by season and by half-hour of day.

By construction the primary threshold flags ~5 % of history — that is the definition, not a result.
The interesting numbers are how that 5 % moves under electrification, and *when* it occurs.

---

## 5. Electrification simulation (`drg.simulation`)

### Electric vehicles

Each adopting household owns a charger of `charger_kw` (7 kW default) and is simulated on its own
(`simulate_ev_households` returns a half-hours × EVs matrix; `simulate_ev_load` sums it). Sessions
come from distributions, not a fixed schedule (`draw_ev_sessions`, DRG-74):

- **plug-in**: a weekday / weekend probability per car per day;
- **arrival**: a truncated normal around 18:30 on weekdays and 17:30 at weekends, bounded by the
  15:00–23:30 charging window;
- **energy**: lognormal around the mean session energy implied by mileage (`annual_miles` /
  `miles_per_kwh`, spread over the plug-in days), capped at `battery_kwh`;
- **duration** = energy ÷ `charger_kw`. Sessions may run past the window into the night, which is
  what uncontrolled domestic charging does.

Because duration comes from energy, **charger power changes the shape, not the energy**: a 22 kW
charger delivers the same daily kWh as a 7 kW one in shorter, sharper sessions, so the coincident
peak and the ADMD rise. Partial half-hour overlap is computed analytically, so a session starting
at 18:12 contributes the correct fraction to the 18:00 period, and the fleet is vectorised with
`np.add.at`.

**Calibration and reporting.** 6,800 miles/year at 3.5 miles/kWh is ~1,940 kWh/year, about 5.3 kWh
per car per day, or ~18 kWh per session at roughly one plug-in in three days (~2.6 h at 7 kW).
Every scenario summary reports, via `ev_planning_metrics`, the charger power, the
after-diversity maximum demand per EV (each neighbourhood's peak half-hourly EV load ÷ its EVs),
kWh per car per day and per year, the implied annual mileage, and its ratio to `annual_miles`.
The scenario studio shows these next to the charger-rating slider, so the assumption a planner
checks first is on screen.

### Heat pumps

Electrical input rises with heating degrees below the balance-point temperature, is shaped by
morning and evening occupancy peaks with an overnight setback, is scaled by a per-household
efficiency spread, shifted by a per-household schedule offset, modulated by that household's own
thermostat cycling (plus a small fleet-wide term), and is **clipped at the unit rating** — the
clip is applied after cycling, so no unit can ever draw more than it is rated for. Without a
temperature series the model degrades to a winter-seasonal proxy.

### Aggregation (DRG-80)

`drg.simulation.household` keeps every load as a `(half-hours x households)` matrix. EV and
heat-pump load is **superimposed per household, then summed to the neighbourhood exactly once**.
Summing each technology to the neighbourhood first and combining afterwards would throw away the
time offsets between households, and the combined peak would come out additive.
Per-technology series are kept only as an attribution of the same draws.

Each technology has its own seeded random stream, so EV-only, heat-pump-only and combined
scenarios share identical draws and can be compared directly. The configured per-technology
`diversity_factor` is applied to each household as a linear energy calibration; it never stands in
for timing diversity.

`check_peak_diversity` encodes the physical rule: with both technologies present, the combined
EV + heat-pump peak must be strictly below the EV peak plus the heat-pump peak, or the scenario
raises `DiversityError`. Peak amplification is measured against the base peak, which can fall at
another time, so a super-additive *amplification* is only logged as a warning.

The whole simulation is repeated `monte_carlo_runs` times so a headline scenario carries a
distribution rather than a single draw. Each scenario reports peak amplification, the EV-only,
heat-pump-only and additive amplification, `diversity_gain_pp`, energy growth, per-technology
ADMD and kWh/car/day.

---

## 6. Sensitivity analysis (`drg.analysis.sensitivity`)

The 5 × 5 adoption grid re-runs stress detection under every combination against the fixed
historical thresholds and reports peak amplification, stress frequency in percentage points and as
a multiple of the base case, event-duration growth, energy above threshold and the winter split.

`elasticity_curve` differentiates peak amplification with respect to adoption to give a marginal
"% peak per 10 percentage points" figure, and `summarise_amplification` reports the combined case
against the sum of the two single-technology cases of the same draws (`combined_vs_additive_pp`,
`worst_case_diversity_gain_pp`) — the two loads peak at overlapping but not
identical times, so the combination is consistently *less* than additive, which is a planning-
relevant result in itself.

### Scenario reporting artefacts (`drg.analysis.scenario_report`)

`stage_scenarios` calls `write_scenario_report` on every run, so `run-all` always regenerates the
figures and tables behind the finding into `artifacts/figures` and `artifacts/reports`:

- **peak amplification** — the EV × heat-pump adoption matrix, as a CSV and an annotated heatmap;
- **diversity gap** — per combined scenario, EV alone, heat pumps alone, their sum and the
  combined peak, plus a bar chart along the adoption ladder;
- **stress frequency and duration** — against the fixed thresholds, with a two-panel figure;
- **load-shape overlay** — the mean winter day for the base case and the adoption ladder (the
  ladder is re-run with the grid's seed, so the profiles are the draws the grid scored), with a
  summary of peak time, hours above today's peak and the evening share of the added energy.

`scenario_report.md` gathers the tables, and `scenario_artefacts.json` is the manifest; the
artefact paths are also recorded in `sensitivity_summary.json` and `run_report.json`, and CI
fails if any of them is missing after `run-all`.

---

## 7. Explainability (`drg.explain`)

TreeSHAP gives exact Shapley values for the XGBoost champion. Two views are produced:

- **global** — mean |SHAP| over a sample of the test window;
- **stress-conditional** — the same, restricted to observations above the stress threshold.

The second is the one a network planner needs: it answers "what drives the half-hours I care
about", not "what drives demand on average". A `KernelExplainer` fallback covers non-tree models.

---

## 8. Near-real-time layer (`drg.streaming`)

`StreamingReplayEngine` is pull-based and synchronous, so the CLI demo, the dashboard and the API
share one implementation. Each tick appends the newly "arrived" observation, rebuilds features from
the rolling window, issues a fresh one-step-ahead forecast, and compares **both** the observation
and the forecast to the threshold — raising a *pre-emptive* alert when the forecast breaches before
the measurement does, which is the only kind of alert with operational value.

Ticks carry severity bands (normal / watch / elevated / high / critical), headroom in kWh and %,
optionally the top drivers of the forecast (`explain=True`, `drg.explain.local`), and optionally
the live weather and carbon snapshot.

### Replay page (DRG-117)

- `ReplaySession` (`drg.streaming.session`) wraps the engine with play / pause / step / seek /
  reset and a speed ratio (simulated / wall time). `advance(elapsed_s)` turns wall time into whole
  half-hour periods and carries the remainder, so the replay keeps its pace whatever the page
  refresh rate. `label()` is the "HISTORICAL REPLAY - not a live feed" text the page and CLI show.
- `AlarmManager` (`drg.streaming.alarms`) turns ticks into a control-room alarm list. Each alarm is
  raised once, escalated as severity rises (an escalation needs re-acknowledging), acknowledged,
  and cleared. A pre-emptive forecast alarm is cleared when the forecast falls back and superseded
  when measured stress arrives. All alarm times are replay timestamps.
- The Streamlit **Replay (historical)** tab keeps one session per browser session and redraws in an
  `st.fragment(run_every=1s)` while playing. Controls use button callbacks so their labels are
  never stale.

---

## 9. Serving

**FastAPI** (`drg.api`) loads the demand table, thresholds and champion model lazily behind
`lru_cache`, returns 503 with the exact CLI command to run when an artifact is missing, and
validates scenario requests with pydantic (adoption bounded to [0, 1], charger rating to 22 kW).

**Streamlit** (`drg.dashboard`) renders five panels against a validated chart theme:
a fixed categorical hue order checked for colour-vision-deficiency separation, one blue ramp for
magnitude, a reserved status palette that always ships with an icon and a label, single y-axes,
recessive grid and axes, and a data table beside every chart.

---

## 10. Azure

```
GitHub Actions ──OIDC──▶ Azure
     │
     ├─ az acr build ─────▶ Container Registry ──▶ drg-api / drg-dashboard / drg-pipeline
     └─ az deployment ────▶ Container Apps environment
                              ├── drg-api        (scale-to-zero, health probes)
                              ├── drg-dashboard  (sticky sessions)
                              └── drg-pipeline   (nightly cron job)
                                      │
                    all three mount the same Azure Files share
                                      │
                              Storage (ADLS Gen2 + Files)
                              Key Vault ── secrets by managed identity
                              Log Analytics + Application Insights
                              Azure ML workspace (optional managed training)
```

Design choices worth noting:

- **Container Apps over AKS** — the workload is three small services and a nightly batch job;
  scale-to-zero and a cron job type cover it without a cluster to operate.
- **One shared Azure Files volume** — the batch job writes data and models; the API and dashboard
  read them immediately. No separate model-sync step.
- **Managed identity everywhere** — ACR pull, blob/file access and Key Vault secret references all
  go through a user-assigned identity. The only key in the template is the storage account key the
  Files mount requires.
- **ACR Tasks builds** — deployment needs no local Docker daemon, which matters for a
  Windows-first analyst workstation.
- **Azure ML is optional** (`deployMachineLearning: false` turns it off). It earns its place when
  the real Low Carbon London extract needs a compute cluster, MLflow tracking and a versioned
  model registry.

---

## 11. Known limitations

- **No power-flow modelling.** Stress is statistical. Real reinforcement decisions need transformer
  ratings and network topology, which this dataset does not carry.
- **The carbon-intensity series for 2011–2014 is a climatology proxy**, not measurements, because
  the API archive begins in 2018. It is tagged as such in the data and contributes little to the
  model (< 1 % of SHAP attribution).
- **Neighbourhood groups are hash-derived**, not geographic feeders. Real LV-feeder assignment
  would need network data.
- **Uncontrolled charging only.** Smart tariffs and managed charging would flatten these peaks
  substantially; modelling them is the natural next extension, and the EV configuration already
  isolates the parameters that would change.
