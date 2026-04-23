# Holiday and special-day demand effect (DRG-230)

Module: `drg.analysis.special_days`. Tests: `tests/test_special_days.py`.

## Method

1. Half-hourly demand is summed to a daily total per neighbourhood. Days without all
   48 half-hours are dropped, so a clock-change day (46 or 50) or a gap is never read
   as a low or high day.
2. Each day gets a class. In order: `bank_holiday` (England and Wales calendar in
   `drg.data.uk_calendar`), `christmas_week` (24 to 31 December, bank holidays
   excluded), `school_holiday` (dates from a calendar file with a `date` column),
   otherwise `normal`. A day takes the first class that applies.
3. A special day is compared with the mean of **normal days of the same day type
   (weekday, Saturday or Sunday) in the same month** in the same neighbourhood. The
   effect is the mean of those ratios; 1.10 means 10% above normal.
4. A special day with fewer than 5 comparable days is left out. A neighbourhood needs
   at least 2 special days in a class to be reported.

## Outputs

* `special_day_effect_by_neighbourhood.csv`: ratio, percent, spread and standard error.
* `special_day_effect_overall.csv`: weighted by special days, with the range across
  neighbourhoods and a `thin_evidence` flag when fewer than 8 special days are behind it.
* `christmas_week_profile.csv`: each day from 24 December against a normal weekday.
* a `special_day_effect` section in `run_report.json` with the date of the data.

## Limits

* The school calendar is not part of the repository. Without it the school holiday
  class is absent and the report says `school_holidays_supplied: false`.
* Local school holiday dates differ by council; one calendar is applied to all
  neighbourhoods.
* The ratio is against the same month, so a holiday in a month with few normal days of the
  same type may be skipped rather than compared with a distant month.
