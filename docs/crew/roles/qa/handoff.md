## as of
- run 20261215-170105-08ca01 (written by the hook at the hand-back)
- 2026-12-15

## did
- W5-qa-by-dataset:
  - part 1 (preset `by_dataset` and truth.json): done.
  - part 2 (package-level tests of D13, D14, E27): written. They run and pass on the live tree, because builder-data's `wafer_by`, `tem_for`, `assign_tem`, `TemMapping.default_dataset` and `only=(axis, None)` were already there. Main still has to confirm them once builder-data hands back.
  - part 3 (window tests of B13, B14, E27, E28): not started; it waits for builder-ui.
- Preset `by_dataset` (`tools/synth/by_dataset.py`, registered in `generate.PRESETS` and `make_fixtures --preset by_dataset`):
  - 6 csv `sem/W01_LE.csv` .. `W06_LE.csv`. Every one says LOT01/W01 on the same 16 central dies, with care areas 500 and 1000.
  - The data comes from per_wafer's `_wafer`, so it has per_wafer's features and TEM cut: row 7 forward +2 in 500, row 4 reversed +3 in 1000.
  - TEM is on 6, 5, 4, 4, 3 and 3 dies. Sites 2, 6, 8, 14 and 16 have TEM in two or more csv.
  - `W04_LE` has a GLR_FSW_L0 slope of 2.2 instead of 2.5, with the intercept moved so the two relations meet at FSW 40.
  - Columns: RECIPE is A on dies of index 2, 5, 8, 11 and 14 and B on the rest, so every csv has TEM on both values. TOOL has one value per csv. NOTE is kept from per_wafer.
  - TEM is written three ways:
    - `tem/with_dataset.csv`: a `Dataset` column (W05 spelled `W05_LE.csv`, W06 spelled `w06_le`), plus LOTID/WAFERID, plus 2 dies naming `W07_LE`, a name no csv has;
    - `tem/per_csv/<csv>_tem.csv`: die and T columns only;
    - `tem/lot_wafer.csv`: 25 rows, 11 distinct dies, 5 of them listed by more than one csv.
  - `dup/a/SAME.csv` holds 2 dies of W01; `dup/b/SAME.csv` holds 3 dies of W02.
  - truth.json holds: the alignment, the coefficients per csv, the TEM dies, sites and recipes per csv, the matched counts of each TEM form, the unknown name and its dies, rows per RECIPE and care area, the LOFO group counts, the `ids` expectations, the verify checks and a one-csv-out OLS `model_check`.
  - Size and time: 13.0 MB, written in 3.1 s. `sample_data` was not regenerated, and no copy was made: sample_data is the `real` preset.
- Tests:
  - `tests/e2e/test_fixtures.py` `ByDatasetFixtureTest`, 4 tests: files and size, the three TEM forms hold equal values, identifiability per csv and pooled (rows only and columns only), relation and LOFO sites.
  - `tests/e2e/test_d_alignment.py` `test_D13_rows_only_columns_only` on real grid_row:
    - Auto and Rows only both give Row 7 fwd +2 with the same R2, 0.8872 (900 candidates against 300).
    - Columns only gives Col 17 fwd +8, R2 0.325, the same as qa's numpy (0.325), over 600 candidates.
    - `set_alignment_series(tid, "LE500", ("col", None))` survives reopening, and LE1000 stays None.
    - `suggest_main_feature(only=("col", None))` lists no row.
  - `tests/e2e/test_e_by_dataset.py`:
    - D14 (5 tests): Dataset column matched csv by csv (coverage 6/6, 5/5, 4/4, 4/4, 3/3, 3/3; note "TEM names the csv 'W07_LE' and no member has that name"); an assigned file matched only to its csv, append, and `assign_tem` moving 96 rows to W03_LE; lot and wafer only giving 0 matched ("lot LOT01 wafer W01 is in 6 csv: name the csv in a Dataset column"); the assigned TEM equal to the Dataset-column TEM (400 rows), with the pooled search finding the truth in both care areas and the project alignment inherited per csv; on per_wafer, lot+wafer TEM and assigned TEM giving equal tem_for, 900 equal candidates and an equal model table (336 rows).
    - E27 (5 tests): the default collection has wafer_by "dataset", 6 wafers named by the csv and every row (500: 63,552); LOWO 6 folds R2 0.994 and LOFO 25 groups R2 0.994, with site 6 in 6 groups (no LOFO group spans two csv); `wafer_by="ids"` keeps W01_LE (10,592 rows) and warns with "one per csv"; per_wafer LOWO R2 is 0.5751 under both rules, equal to 1e-9; real `LOT01_grid` gives `LOT01_grid:W01` and `:W02`.
    - E28 (1 test, package half): skipped, "needs semlab.data.filter_rows: not there yet".
  - `tests/e2e/_support.py` `need_call(owner, name, *params)`: skips only when the call or one of its parameters is not there.
- Expected before the runs and then measured: every check has best_is_expected True (measured: all 14 True, margins 0.44 to 0.52); size under 15 MB (measured 13.0); LOWO R2 over 0.9 (measured 0.994; qa's OLS gave 0.9944).

## checks
- `.venv python -m unittest tests.e2e.test_fixtures.ByDatasetFixtureTest`: 4 OK, 3.5 s.
- `test_d_alignment.ProjectReuseTest.test_D13_rows_only_columns_only`: OK, 8.2 s.
- `tests.e2e.test_e_by_dataset`: `Ran 11 tests in 26.544s`, `OK (skipped=1)` (the E28 skip above).
- `py -3.12 -I checks\qa.py` once: `Ran 124 tests in 197.985s`, `FAILED (failures=5, errors=23, skipped=2, expected failures=1)`, `[background] 3192 window poll(s), 0 violation(s)`, `OK desktop scan: 45 file(s), 0 finding(s)`.
  - Skips: E26 large (SEMLAB_SLOW) and E28 (filter_rows).
  - Every failure is in an older test on per_wafer: test_e_per_wafer E18 to E21 (14), test_e_edge E22 to E25 (9), test_e_few_dies E26 equality (1 test, 3 subtests), and the `PerWaferWindowTest` setUpClass.
  - Cause, verified on E18 and E21: these tests take TEM from `ws.tem_values` (WAFERID W01) and frames from ALL_SEM, whose WAFERID is now the csv name (LOT01_W01) under D-45. So no TEM row finds its die ("0 != 21", "missing 100 %").
  - This is the decision, not a product fault. None of the failures is in a test written in this run.
  - Not chased further, as the brief says. Builder-data's tree was changing during the run.
- Probe (scratch `probe_real_allsem.py`), expected before the run: grid_row is matched to nothing on ALL_SEM of the real preset under the default. Measured: `dataset matched 0 of 24` ("lot LOT01 wafer W01 is in 2 csv", from LOT01_grid and LOT01_line) and `ids matched 24 of 24`.
- No timing claimed in this run, so no CPU baseline was taken.

## left
- Part 3: the window tests of B13 (`dup/a|b/SAME.csv`), B14, E27 ("A wafer is:" and its hint) and E28 (the Rows line and the experiment's details), after builder-ui's parts. Find each chart through `chart.shown` (E-332).
- Move E18 to E26 and `PerWaferWindowTest` to D-45: TEM through `tem_for`, wafer keys spelled as the SEM side spells them (`LOT01_W01`), and per-wafer overrides keyed `(lot, csv name)`. Settle E21's output wafer cell first (see Requests). Do this after builder-data hands back.
- E28 at package level runs as soon as `filter_rows`, `meta_values` and `load_sem_collection(where=)` exist.
- R-120 fault probes for the new tests: not run. No builder switch was available.
- From before: W4-acceptance parts 4, 5, 7, 8 and 11; a `SEMLAB_E2E_STRICT=1` run; D11, D12, G8.
- integration deferred (20261215-170105-08ca01): its 11 new tests pass; the check fails 28 older per_wafer tests that read TEM by tem_values against a collection now named by csv (D-45), while builder-data is still in W5-data-wafer-by; W5-qa-d45 moves them and its check closes this

## Discovered
- tools/synth/by_dataset.py:
  - `make(out, seed)`, `relation(name)`, `_model_check(pairs)`;
  - constants `NAMES`, `TEM_DIES`, `DIFFERENT_CSV`, `UNKNOWN_CSV`, `SPELLING`, `DUP`;
  - truth keys `csv_names`, `tem_files["with_dataset"|"per_csv/<csv>_tem"|"lot_wafer"]`, `checks["<csv>@<ca>"|"pooled@<ca>"]` (pooled has `rows_only_*`, `cols_only_*`), `model_check`, `shared_sites`, `tem_sites`, `lofo`, `collection.ids`, `n_rows_by_recipe_carearea`, `n_tem_values_by_recipe`.
- tests/e2e/test_e_by_dataset.py:
  - `Project(data, preset)`: one workspace, the sem folder, a collection made with no choice touched; `frame(ca, cid)`, `values(rel, default_dataset, no_lot_wafer)`, `tem(name, frames, structures)`, `struct_group`;
  - `project()` and `per_wafer_project()`; `coverage_by_csv(cov)`.
- tests/e2e/_support.py: `need_call(owner, name, *params)`.
- Product: `tem_coverage` rows of a matched csv have `SOURCE` = the csv and `WAFERID` = the csv name. `tem_for(...).attrs["unmatched"]` is one tuple `(dataset, lot, wafer, x, y, why)` per die. Under `ids`, the warning names every left-out csv and ends with "one per csv".

## Requests
- to main: acceptance E27 says "On `sample_data` ... every metric under the default equals the one under Lot + Wafer id", but sample_data's LOT01_grid.csv and LOT01_line.csv both hold LOT01/W01 and W02. Under the default, grid_row.csv (lot and wafer only) matches 0 of 24 dies on ALL_SEM, against 24 of 24 under ids (probe above). D11 and D12 walk sample_data with that TEM. => done when: the line names the collection the equality holds on (for example LOT01_grid + LOT02_grid), or sample_data gains a Dataset column or another wafer id, and D11/D12 say which.
- to main: after builder-data hands back, plan a qa run that moves E18 to E26 and PerWaferWindowTest to D-45. Say first what E21's `_pred.csv` holds in WAFERID under the default: the csv's own cell (WAFERID_CSV) or the csv name. Contracts 1.8 says "every `_pred.csv` wafer cell differs", and E21 asserts the file's own cells. => done when: the decision on the output wafer cell is written, and checks/qa.py is OK with those tests on the default collection.

## Lessons
- The first RECIPE split (die parity) put the TEM dies of four of six csv all on B, because the TEM picks follow the radius ranking => rule: when a fixture adds a condition column, cross it with the TEM dies per csv in truth.json and assert that every condition value has TEM in every csv that needs it.
- D-45 turned 25 older per_wafer tests red (28 failure entries with subtests) without touching a line of them: they read `tem_values` against collection frames => rule: when a decision renames the keys a collection produces, list every test that pairs stored values with a collection frame, and plan their move to the new reader in the same item.
