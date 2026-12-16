# builder-ui handoff

## as of
2026-12-16, W4-ui-budgets (begun 2026-12-15, cut by the usage limit at about 20:55, resumed 07:03; items 4 and 5 added by the coordinator at about 07:25). Python 3.8 from `.venv`. S = <scratch>/crew/builder-ui/20261215-203037-623463. Not committed (main's snapshot 7caa112 holds helpers.py, test_budget_rule.py and predict_jobs.py as at 20:40; the rest below is uncommitted).

## did
- W4-ui-budgets. Status of each part:
  - part 1, the quiet-machine rule in tests/ui: **done**.
    - `tests/ui/helpers.py` reads the CPU limit and the CPU reading from `tests/_timing.py` (`CPU_LOADED_PCT = _timing.CPU_LOADED_PCT`, 20.5 on 16 CPUs; its own `_system_times` and the fixed 30.0 are gone). The idle Tk p95 (15 ms) stays ours.
    - `check_budget` prints `[budget met]` or `[budget not shown]` with both baselines every time; a miss on a loaded machine raises `_timing._skip` (a failure under SEMLAB_E2E_STRICT); a miss on a quiet one fails. New `is_loaded`, `baseline_text`.
    - New tests/ui/test_budget_rule.py (6 tests, no window).
    - Not shown (loaded), S/suite1.log: `[budget not shown] repaint of 240,000 rows under 50 ms; idle Tk loop p95 6.8/6.5 ms (quiet under 15), CPU 100/100 % (quiet under 20.5)` (skipped). Met, S/suite1.log: `[budget met] tab switch during a run (median 39, worst 59 ms); idle Tk loop p95 6.6/6.4 ms (quiet under 15), CPU 17/25 % (quiet under 20.5)`. A miss on a quiet machine (a fail) was not seen.
  - part 2, Predict passes groups= and predict_table= (E-334, E-347): **done**.
    - `predict_jobs._member`: `build_predict_table(..., groups=list(gmap.values()) or None)` and `inference_output(..., predict_table=tbl)`. A single csv and the `_Whole` stack keep `groups=None`.
    - E-334, 20 x 237,780 set (S/set20, S/probe20.py, S/summary20_1.log), per csv, median (max): inference_output 0.901 (1.160) s -> 0.455 (0.585) s; build_predict_table 0.575 (0.707) -> 0.439 (0.562) s; location_groups 60 calls -> 20; whole collection 41.1 -> 28.0 s; peak 370 -> 369 MB. CPU 53-75 %: not quiet, not a budget claim.
    - Byte-equal against S/before_src (its predict_jobs.py byte-equal to S/bak/predict_jobs.py): 20 set 44 of 44 files (S/compare20.log), sample_data 16 of 16 (S/compare_sample.log); notes equal on 3 and 5 targets. Total 60 of 60.
    - E-347 trace rerun (data level, 2 ms sleeper at 0.5 ms switch interval): before n 13,486, p99 6.5 ms, max 31.0 ms, 0 over 50; after n 13,120, p99 7.4 ms, max 37.4 ms, 0 over 50. No semlab.ml call is innermost over any late wake above 20 ms; predict_report 24-40 ms wall per csv.
  - part 3 items 1-3: **done** (Training dies drops the csv column where wafer == csv, the Wafer whole; feature table 1 -> 5 rows at 1280x775/100 %, 2 -> 6 at 2048x1152/125 %; Treat as SEM csv on `RoleList`). Walk S/walk8, see the previous handoff's figures, unchanged.
  - item 4, the Alignment fit's "R2 =" caption: **done**.
    - Why: the caption gives way first when the plot would not fit (`Chart._give_way`). At 1280x775/100 % the fit was 467 x 133 px with its title (the title rule kept it from 130 px) and the line under it; at 1280x775/125 % (qa's setting) 309 px wide, where the three-field caption lost "slope", and the line under the chart wrapped to two lines and took the caption's row.
    - Fix (semlab/ui/tabs/alignment.py): the fit keeps its title only from 155 px (`CHART_TITLE_HEIGHT["fit"]`, was 130; the feature stands in the card head "5 Fit: <feature>"); the caption is two fields `R2 = 0.99 (chance 0.04)   n = 400`; the slope moved to the line under the chart (`Row 7, forward, offset +2   slope +0.345`), and that line folds on a short Die card as the positions' line already did (the slope is also the selected row's Slope in 4 Candidates). No builder-plot change needed.
    - Walk S/walk45d: caption in `outside`, `left_out` empty, at 1280x775/96 (fit 467x154), 2048x1152/120 (817x164) and 1280x775/120 (309x191); capture 1280_125/01_alignment.png shows "R2 = 0.99 (chance 0.04)   n = 400" whole.
    - Test: `AlignmentRoomTest.test_no_chart_says_too_small_...` now runs at 1280x775 (96 dpi) and 2048x1152 (120 dpi, was 1280x775) and asserts OUT_CAPTION in `fit.shown.outside`, not in `left_out`, and no field dropped (`fit_annotation` at the chart's width equals `fit_text`).
  - item 5, wafer maps and Stability heat map "too small" at 1280x775: **done**.
    - Reproduced only at 1280x775 at 125 % (walk45a: six maps 161 x 237 "too small", heat map 528 x 150 "too small"); at 100 % they drew. A WaferMap draws from about 180 x 180 px at 125 %, the heat map (10 x 6) from about 200 px high (S/probe_map120.log).
    - Features (semlab/ui/tabs/features.py): the maps of "All wafers" sit in a canvas with a vertical scroll bar; `Tab.map_grid(n, w, h, cw, ch)` picks the columns (cells at least `MAP_CELL_W` x `MAP_CELL_H` = 150 x 160 px at 100 %, the largest smaller side wins; when no count fits, as many columns as fit and the rows scroll). Six maps: 3 x 2 at all three settings (216 x 237 at 1280/125 %). test_state keys `multiples_grid`, `multiples_scroll`.
    - Model Stability (semlab/ui/tabs/model.py): the heat map's row keeps `STABILITY_HEAT_MIN` = 170 px at 100 % (213 at 125 %), the table under it gives way; the title is shorter ("Coefficient per feature and fold (white: not selected)") and stands whole at 528 px.
    - Walk S/walk45d: maps and heat map `data` at all three settings (1280/96: 264x267 maps, heat 705x173; 2048/120: 471x426, 1310x365; 1280/120: 216x237, 528x213). Captures S/walk45d/<1280|2048|1280_125>/02_features_maps.png and 04_stability.png.
    - Tests: tests/ui/test_map_grid.py (4, no window); `AlignmentRoom125Test.test_wafer_maps_and_the_stability_heat_map_have_room_at_1280x775` (every map `data` and at least the cell size, heat map row at least the minimum).
    - qa's names: `charts_shown` and `inside_faults` are functions in qa's own tests/e2e/test_w_by_dataset.py that walk the widget tree for `semlab.plot` charts; nothing they read was renamed. The maps now sit one level deeper (in a canvas), still mapped and viewable.

## checks
- `py -3 checks/builder-ui.py` (S/check2.log, and S/check1.log before items 4/5): **FAIL**, only on time: "tests under tests/ui did not finish in 540 s". Its scans OK: desktop 27 files 0 findings, shadow 51 files 0, groupby 56 files 0. So the check is not green; no failing test is known.
- Full tests/ui suite after all changes, timed (S/suite2.log, S/suite2_times.json, my scratch runner timed_suite.py): **218 tests, 0 failures, 0 errors, 2 skipped, 848.5 s** (591.3 s inside tests, the rest setUpClass), 0 watcher violations. CPU sampled every 30 s during it: 20-100 %, mostly 30-70 % (qa's tests/e2e run and another crew's checks ran beside it), so not a quiet run. Slowest: test_images test_6 60.4 s, test_wafer_by test_5 40.5 s. Mine: the item 5 test 13.2 s; the room tests (setup room, caption at 2048) about 10 s each per class. The integrated W5 run was 204 tests in 492.8 s; with about 40-50 s of new tests a quiet run lands near 540 s.
- Full tests/ui suite before items 4/5, S/suite1.log: 208 tests in 1154.9 s, FAILED (1 failure, 1 error, 2 skipped), 0 watcher violations. Both under load (CPU up to 100 %, my walks ran beside it): NamesTest setUpClass `wait_idle(60)` timed out, and test_wafer_by test_5 read `scope_combo` as "". Rerun alone (S/rerun_fail.log): test_wafer_by and test_names 21 tests OK in 88 s.
- Room tests S/room3.log: AlignmentRoomTest + AlignmentRoom125Test 6 tests OK (before the item 5 test moved to the 125 class only); S/cap2.log caption tests OK; test_map_grid 4 OK.
- Walks under the watcher, 0 violations: S/walk45a..d (each 1280/, 2048/, 1280_125/ with state.json and captures), S/walk8 (part 3). shots.txt in S (the items 4/5 section written late, after the walks; it says so).
- No process of mine is left.

## left
- E-334's max per csv (0.585 s, 0.562 s) is just over its figures; the medians are under. Under 53-75 % CPU; a quiet rerun would settle it (S/runs20.ps1, S/summarise.py).
- The E-347 trace is at the data level, not the App's Tk loop.
- The wafer maps' scroll was not walked in the app (six maps fit at every size); `map_grid` is unit-tested. The mouse wheel over a map zooms the chart, it does not scroll the pane: the scroll bar does.
- The check is red on time only (see ## checks and ## Requests): 848.5 s for tests/ui under load against its 540 s; a quiet run was not possible this run.
- An App close sometimes prints `PermissionError: [WinError 5]` from the pool's queue thread; no test fails on it. Not looked into.

## Discovered
- semlab/ui/tabs/alignment.py: `CHART_TITLE_HEIGHT["fit"]` 155; `_fit_caption` folds `fit_caption` with `pos_caption`; `fit_text` is two fields, the slope in `fit_caption`.
- semlab/ui/tabs/features.py: `MAP_CELL_W`, `MAP_CELL_H`, `Tab.map_grid`, `_layout_maps`, `multi_canvas`, `multi_inner`, `multi_scroll`; test_state `multiples_grid`, `multiples_scroll`.
- semlab/ui/tabs/model.py: `STABILITY_HEAT_MIN`; part 3's `TRAIN_WAFER_W`, `TRAIN_CSV_W`, `_fit_train_columns`, `_wrap_rows_line`, `_rows_in_view`, `TRAIN_OPEN_HEIGHT` 700.
- semlab/ui/predict_jobs.py `_member`: groups= and predict_table= (E-334).
- semlab/ui/widgets/searchlist.py `SearchList.top`; semlab/ui/widgets/names.py TreatAsSemDialog on `RoleList`.
- tests/ui/helpers.py `is_loaded`, `baseline_text`; tests/ui/test_budget_rule.py; tests/ui/test_map_grid.py.

## Requests
- to main: checks/builder-ui.py fails only on its 540 s limit for tests/ui (218 tests all OK in 848.5 s under 20-100 % CPU, S/suite2_times.json; 405 s noted in the check at 2026-12-15) => done when: the check is rerun on a quiet machine and passes, or the owner of checks/ sets `test_seconds` to fit 218 tests.

## Lessons
- qa's "too small at 1280x775" did not show in my 1280x775 walk at 96 dpi; qa's App runs at this machine's 125 % => rule: a room finding from a qa log is walked at 1280x775 at both 96 and 120 dpi before it is called fixed or not reproduced.
- Moving the slope to the line under the fit made that line wrap at 309 px and the caption went out again => rule: text moved out of a chart goes to a line that folds on a short card, and the walk is rerun at the tightest setting after each move.
- I ran walks beside the full suite and the suite took 1155 s with two load failures => rule: no walk or probe runs while a suite or the check runs.
