# W4-ui-budgets: the quiet-machine rule in tests/ui, Predict's shortcuts, and what main found in the W5-ui-meta-filter captures

For builder-ui. Plan item `W4-ui-budgets`. Your W5-ui-meta-filter run is integrated; main read the
captures at both sizes (the counts you gave are what the pictures show).

G2/G3 (`W4-ui-stall`) stays paused by the owner's order: do not work on it here.

## 1. tests/ui takes the quiet-machine rule from tests/_timing.py (part 1)

- `tests/ui/helpers.py` keeps its own `CPU_LOADED_PCT = 30.0`. `tests/_timing.py` scales the limit
  to the core count (`_cpu_loaded_pct`: 20.5 on 16 CPUs) and has `quiet_baseline`, `is_loaded`,
  `check_budget`, `SLEEP_LATE_LOADED_MS`. Read the limit and the CPU baseline from
  `tests/_timing.py`; the Tk-loop baseline (idle p95) stays yours, since only a window can take it.
- Done when: one place holds the CPU rule; a stall or budget test on a machine that is not quiet
  says "budget not shown" with the measured load (it does not fail and does not pass silently),
  and on a quiet machine it passes or fails on its number. Quote one run of each kind from a log.

## 2. Predict uses what builder-data built (part 2; E-334, E-347)

- `predict_jobs._member` passes neither the member's groups nor the predict table.
  `build_predict_table(..., groups=)` and `inference_output(..., predict_table=)` exist
  (contract 1.6, W3-data-predict-time): builder-data measured Predict per csv 1.15 s to
  0.38-0.41 s with them.
- Done when: `inference_output` is under 0.58 s and `build_predict_table` under 0.45 s a csv on the
  20-csv set, and the kept output files are byte-equal to those of before (compare them; say how
  many). Then rerun the Predict trace of E-316 (20 csv) and quote the stall figures of before
  and after (E-347).

## 3. Small things from the captures

1. Model tab, Training dies table (`s2048_05_model_rows_applied.png`): the Wafer cell reads
   "LOT01 / W01." (cut) next to a csv cell "W01_LE", with free room further right. Under Each csv
   the wafer's name is the csv's name, so the two cells say the same thing and the one the user
   reads first is cut. Show the wafer's name whole; where every wafer of the table is one csv of
   the same name, the csv column can go (your call; say which you took).
2. Model tab at 1280 by 775 at 100 %: the feature table shows 1 row (your finding). Take your own
   proposal or a better one, so that it shows at least 4 rows there with the Rows line closed, and
   nothing at 2048 by 1152 gets worse. Captures at both sizes.
3. "Treat as SEM csv" in the Registry asks for roles its own way; if `RoleList` fits there with
   little work, use it, otherwise say why not and leave it.

Not asked: the Registry at 1280 by 775 on a 125 % display (not a target size), the Jobs popover
(opens on the user's action only).

## Check

`checks/builder-ui.py` (limit 540 s). Tests stay in the background: no visible window, no take of
the foreground.
