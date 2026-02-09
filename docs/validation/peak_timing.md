# Peak demand timing by season and neighbourhood (DRG-218)

Module: `drg.analysis.peak_timing`. Tests: `tests/test_peak_timing.py`.

## Method

1. The highest half-hour of each neighbourhood and day is the **daily peak**. A day
   with fewer than 40 of its 48 half-hours is left out, since its true peak may be
   one of the missing readings.
2. Each day carries a **season** (winter is December to February, with December
   counted in the winter that ends the following year) and a **day type**
   (`weekday`, `saturday`, `sunday` or `bank_holiday`, from the England and Wales
   calendar in `drg.data.uk_calendar`).
3. Peaks are summarised by neighbourhood, season and day type: median slot, most
   common slot and mean peak size. A slot is a half-hour from 0 (00:00) to 47 (23:30).
4. **Movement over the years** uses weekday peaks only: the median slot per
   season and year, the move from the first to the last year, and a fitted trend
   in minutes per year.
5. **Neighbourhoods that differ** are those whose median peak is more than
   `TOLERANCE_SLOTS = 2` slots (one hour) from the median of all neighbourhoods
   for the same season and day type. With fewer than three neighbourhoods no
   comparison is made.

## Outputs

`peak_timing_by_season.csv`, `peak_timing_by_year.csv`, `peak_timing_drift.csv`
and `peak_timing_comparison.csv` in the report folder, and a `peak_timing`
section in `run_report.json` with the winter weekday peak per neighbourhood, the
differing neighbourhoods and the dates of the data.

## Reading the results

* A trend over only two seasons of data is two points; treat `minutes_per_year`
  as a direction, not a forecast.
* A season present for only part of a year (an extract that starts in June has a
  short first summer) has few days; check the `days` column.
* Peaks that fall around midnight would wrap around the clock; the median slot is
  not circular, which is acceptable while evening peaks stay between 16:00 and 21:00.
