## as of
- run 20261215-043442-9c932b (written by the hook at the hand-back)
- 2026-12-15 (W3-qa-catchup; decisions D-33, D-34; inbox E-136, E-146, E-153)

## did
- W3-qa-catchup, part 1 (inbox): done.
  - E-136 and E-146: I removed the `@unittest.expectedFailure` marker from `test_E21_a_text_column_empty_at_first_is_kept`. It now passes as an ordinary test.
  - E-153: the 1 s budget for the STR training table stays as an acceptance line. The test now takes the median of 3 samples, with gc before each, and prints all three.
    - In a fresh process: 0.807, 0.825, 0.829, 0.832, 0.915 s (median 0.83 s). The baseline was quiet: CPU 6-20 % (39 % once), lateness 15.1-15.6 ms.
    - Inside the suite, with both per_wafer projects in memory: 0.947 to 0.981 s (median 0.96 s), also quiet (CPU 4-23 %, lateness 15.0-15.5 ms). The budget is met with about 4 % to spare, so I filed a Request to builder-data.
    - Where the time goes (cProfile): `location_groups` takes 0.27 s alone and 0.44 of 0.98 s under the profiler. Most of it is pandas factorizing the string die keys again and again (82 StringHashTable factorizes, 0.12 s) and `position_grid` (0.32 s over 5 groups).
- W3-qa-catchup, part 2 (acceptance tests on the packages): done. 10 new tests are in `tests/e2e/test_e_edge.py`, and the fixture test `PerWaferEdgeFixtureTest` is in `tests/e2e/test_fixtures.py`.
  - Generator: new preset `per_wafer_edge` (`per_wafer.make(out, seed, variant="edge")`, also on the CLI). It writes per_wafer's cells unchanged (the test checks this cell by cell; truth `checks`, `model`, `wafers` and `tem_files` are identical) plus the following:
    - LAYER_CODE (0500/0510/0520), STAMP (a timestamp) and OPERATOR (numbers on the first 600 rows, then words) in every csv.
    - 5 ERR cells in GLR_BSW_L0 of LOT01_W03, at data rows 3, 3217, 3218, 25900 and 50772. Two of them are on the TEM row of TEM die (1,-4).
    - Two extra grid rows below row 0 of care area 500 in LOT01_W01 (2,000 rows).
    - LOT03_W02 without the TEM row (row 7 of 500, 1,000 rows).
    - truth key `edge` records the roles the load should decide, the ERR rows, and the series in grid numbers: Row 9 on the collection and on LOT01_W01, Row 7 on every other member.
  - "Before" column of the table below: what each test gives against the behaviour before the fix.
    - Where the role left a switch (`prune=False`, a spec with `anchor=None`), the old behaviour is asserted inside the test.
    - D-33 has no switch. A scratch run gave the load the roles a 50-row sniff proposes, as the old loader decided them: E22 "roles" then failed 16 subtests.

| acceptance line (package level) | result | measured | before the fix | fail goes to |
|---|---|---|---|---|
| E22 the load decides roles over the whole file; warning counts | pass | 8 csv: features = the 10 designed + LAYER_CODE; meta RECIPE, NOTE, STAMP, OPERATOR. One OPERATOR warning ("holds text in 50600 of 51200"), one NOTE warning, none for STAMP or LAYER_CODE. One "Feature GLR_BSW_L0: 5 cells hold text (data row 4: 'ERR')" in LOT01_W03 only. Valid count = truth | fails (16 subtests, simulated) | |
| E22 a feature with ERR still trains and predicts | FAIL | it trains and predicts (TEM_PRED on all 20 cells of the ERR die's TEM row), but GLR_BSW_L0 has coefficient 0.177 (true 0.8, se 0.095, bar 4 se) and LOWO RMSE is 0.393 (noise 0.30) | fails (BSW not a common feature) | builder-data |
| E22 a feature with ERR cells stays at the TEM positions | FAIL | `location_groups` splits GLR_BSW_L0 off the structure group because of 5 cells: the group key changes from FSW+BSW+TCD+HGT to FSW+TCD+HGT, BSW enters as `site_mean`, and its ERR cells are not missing in the table | (new) | builder-data |
| E22 a hand-set role survives reload, reopen, rescan; its text written | pass | LAYER_CODE is a feature by the load. Set as meta by hand, it stays meta after reload, reopen and rescan. LOT01_W01_pred.csv: 35,100 rows, 15 non-feature columns equal to the file cell for cell ("0500" kept) | fails (the load overwrote the role) | |
| E22 the output holds every column that is not a feature with values | pass | 8 files, 265,800 rows: NOTE, STAMP, OPERATOR, RECIPE and the keys cell for cell; LAYER_CODE and GLR_BSW_L0 left out | fails (NOTE and OPERATOR were features) | |
| E23 collection and member name the same place | pass | collection "Row 9, forward, offset +2"; LOT01_W03 alone "Row 7 ..."; LOT01_W01 alone "Row 9 ...". All three: place_label "Row at y 2.95, forward, first TEM structure at x 1.4" | labels differ (Row 9 / Row 7) | |
| E23 a stored alignment builds the member's own table | pass | stored and read back with its anchor. LOT01_W03: 48 rows, LOT01_W01: 128 rows, equal to the member's own alignment to 1e-12 | anchor=None: LOT01_W03 off by up to 3.79 in FSW | |
| E23 a member without the anchored row is refused, not shifted | pass | "No row at y 2.95 (within 0.09) in this grid: the nearest is row 7 at y 3.30; this grid's rows run from y 0.50 to 10.65." Predict table: 0 rows, one warning | anchor=None: 1,000 structure values placed 2 rows off | |
| E24 each member's _pred.csv from the collection = alone in ROW, COL, ORD, STRUCTURE | pass | 8 of 8 files equal. 900 rows on the TEM series per member (800 for the shifted wafer, 0 for LOT03_W02) | the frame's numbers: LOT01_W03 TEM row 9 against its own 7 | |
| E25 LOWO auto: six wafers and without LOT03-W01 give the true three, every coefficient within 4 SE, no fold keeps a zero feature | pass | six wafers: FSW 2.478, BSW 0.847, SITE_AVG_CD 1.524, RMSE 0.3018, fold sizes 3,3,3,3,3,3. Without LOT03-W01: 2.469, 0.871, 1.529, RMSE 0.3044, folds all 3 | prune=False without LOT03-W01: 8 features (FSW, BSW, EDGE_RGH, OVL_X, HGT, SITE_AVG_CD, EDGE_LWR, SITE_AVG_HGT) | |
| E18 budget, STR training table (E-153) | pass | median of 3: 0.96 s in the suite (0.83 s in a fresh process), budget 1 s, quiet baseline | | (headroom: Request to builder-data) |

- W3-qa-catchup, part 3 (proposed text for `docs/spec/acceptance.md`, after E21; main puts it in):

```
- E22. **Feature or column of the file (decision D-33).** On `per_wafer_edge` (per_wafer with LAYER_CODE
  `0500`/`0510`/`0520`, a timestamp STAMP, OPERATOR numeric on its first 600 rows and words after, and
  five `ERR` cells in GLR_BSW_L0 of one csv, two of them on the TEM row of a TEM die):
  - loaded without roles, every csv has the ten features and LAYER_CODE as features and RECIPE, NOTE,
    STAMP, OPERATOR as columns of the file; one warning names OPERATOR ("holds text in n of m filled
    cells"), one NOTE, none STAMP or LAYER_CODE; the ERR csv has one warning "Feature GLR_BSW_L0: 5
    cells hold text (data row 4: 'ERR')", the others none;
  - GLR_BSW_L0 stays in the structure group, enters the STR table at the TEM positions with its two ERR
    cells missing, and LOWO recovers its coefficient within 4 standard errors; the model predicts every
    cell of the ERR die;
  - LAYER_CODE set by hand as a column of the file stays so after a reload, a reopen and a rescan, and
    its `_pred.csv` holds "0500" as written;
  - every `_pred.csv` holds each non-feature column cell for cell as the file wrote it, and no feature
    with values.
- E23. **A stored alignment names the same structures on any SEM data of its care area.** On
  `per_wafer_edge` (one member with two more grid rows at the low end, one without the TEM row): the
  alignment found on "All SEM csv" (Row 9) and the one found on a member alone (Row 7) have the same
  `place_label()`; stored and read back, the collection's builds on the member alone the same STR table
  as the member's own, value for value; on the member without the TEM row it is refused naming the
  coordinate and the nearest row, and no value is placed.
- E24. **ROW and COL of the inference output are each csv's own.** Each member's `_pred.csv` written
  from "All SEM csv" equals its `_pred.csv` written alone in ROW, COL, ORD and STRUCTURE, the member
  without the TEM row included.
- E25. **Auto selection prunes (decision D-34).** On `per_wafer`, LOWO with auto selection, on the six
  wafers with TEM and without the one-die wafer LOT03-W01: the final model holds exactly
  GLR_FSW_L0, GLR_BSW_L0 and SITE_AVG_CD, each coefficient within 4 standard errors of `truth.json`,
  and no fold keeps a feature `truth.json` calls zero.
```

- W3-qa-catchup, part 4 (B11, renamed images): not done. It was optional ("if context is left"), and I put the time into confirming the E22 fault.

## checks
- `py -3.12 -I checks\qa.py`: `Ran 101 tests in 158.895s`, `FAILED (failures=4, skipped=1)`, `[background] 2558 window poll(s), 0 violation(s)`, `FAIL (qa)`, `OK desktop scan: 35 file(s), 0 finding(s)`. Log: scratch `qa.log`.
  - The 4 failures are the two E22 ERR tests above, both for builder-data (3 subtests of the group test, plus the coefficient). Nothing else failed.
  - No expected failure and no unexpected success are left.
  - The check prints only its tail, so the one skip there is not named.
- To name that skip I ran the same discovery verbosely under .venv: 101 tests, `FAILED (failures=4)`, no skip. So the qa.py skip was a timing taken on a loaded machine ("budget not shown"). Which budget, the tail does not say.
- New tests this run: 11 (90 before, 101 now), all ran, none skipped.
  - test_e_edge: E22 x5, E23 x3, E24 x1, E25 x1.
  - test_fixtures: PerWaferEdgeFixtureTest x1.
- Before the check, under .venv (pandas 2.0.3): test_fixtures.PerWaferEdgeFixtureTest, test_e_edge and test_e_per_wafer gave 31 tests with failures=4 (the same 4). E21 NOTE passed. E18 budgets: collection 0.26 s, STR table 0.96 s, inference output of 8 csv 4.15 s.
- The fixture-design and acceptance-timing skills have no `scripts/`.
- `sample_data` was not touched, no window was opened, and nothing ran in the app.

## left
- Builder-data has to fix the E22 ERR fault. Then the two failing tests pass as they stand, and the check goes back to OK.
- B11 (renamed images) is not built: generator `renamed/images/` and the B11 tests.
- E18-E21 parts in the application (Care area box, status card, Predict refused on a 1000-only csv, clipboard, Output table, Cancel, Tk-thread gaps) wait for W4-acceptance.
- `sample_data` still has no `renamed/` (Request below, unchanged).
- From last run, still open with main: acceptance.md E18 "two lots" and E20 `LE500`/`LE1000`.
- integration deferred (20261215-043442-9c932b): check is red by design: 4 failures of the two new E22 tests name builder-data (E-180, decision D-35); W3-data-group-missing is running; main reruns checks\qa.py when it lands

## Discovered
- tools/synth/per_wafer.py: `_edge`, `_edge_rows`, the constants EDGE_COLUMNS, ERR_WAFER, EXTRA_ROWS_WAFER, MISSING_ROW_WAFER; `make(out, seed, variant)`; truth key `edge`. Preset `per_wafer_edge` in tools/synth/generate.py `PRESETS` and in the make_fixtures CLI.
- tests/e2e/test_e_edge.py: `edge()` (the PerWafer of per_wafer_edge with the collection's anchored specs), `specs(p, df)` (keys the specs by each frame's own structure group), `member()`, `predicted()`, `edge_model()`. `PerWafer(data, preset=...)` in test_e_per_wafer.
- semlab/data/features.py `location_groups` / `_source_buckets`: two features share a group only when present on exactly the same rows (per member in a collection). One missing cell, whether ERR, -999 or empty, splits a feature off its group and changes the group key.
- `Workspace.project_alignments(carearea)` returns key -> (spec, features), not key -> spec.
- `build_predict_table(positions="series")` gives the 20 cells of the TEM row per die. `build_model_table` on one member with the whole TEM dataset gives rows for every TEM die (336), not only the member's.
- semlab/data/semcsv.py `load_sem_csv` emits a pandas DtypeWarning ("Columns (16) have mixed types") on a feature column with ERR cells.

## Requests
- to builder-data: 5 ERR cells in GLR_BSW_L0 of one csv of eight (`per_wafer_edge`, LOT01_W03) split it off the structure group in `location_groups`, because same rows means same group. Its group key changes, so a stored alignment no longer applies. It enters the STR table as the site mean, and LOWO gets a coefficient of 0.177 for a true 0.8, with RMSE 0.393 against noise 0.30. One -999 or empty cell does the same. D-33 says one ERR does not remove a feature, but here it removes the feature's position. => done when: `tests/e2e/test_e_edge.py` `test_E22_a_feature_with_ERR_cells_stays_at_the_TEM_positions` and `test_E22_a_feature_with_ERR_cells_still_trains_and_predicts` pass, and `py -3.12 -I checks\qa.py` reads OK (qa).
- to builder-data: the per_wafer STR training table meets its 1 s budget (E18, E-153) with 4 % to spare inside the qa suite: median 0.96 s, 0.83 s in a fresh process. About half the time is in `location_groups` (string die keys factorized 82 times, 0.12 s; `position_grid` 0.32 s over 5 groups). => done when: `test_E18_budgets_collection_and_training_table` prints a median under 0.7 s in the qa suite.
- to main: put E22-E25 (proposed text under ## did, part 3) into `docs/spec/acceptance.md` after E21. => done when: the four lines are in acceptance.md.
- to main: regenerate `sample_data` (`python -m tools.synth.make_fixtures --out sample_data --preset real`) once builder-ui's walk no longer reads it, so it gains `renamed/`. => done when: `sample_data/renamed/sem_other_names.csv` exists.

## Lessons
- The dispatch wanted a feature with ERR to "still train and predict". It did both, but only an assertion on the coefficient and on `report["enters"]` showed that the feature had left its location group => rule: an acceptance test for a data fault also asserts how the feature enters the table and recovers its true coefficient, not only that a model runs.
- `qa.py` prints only the tail of unittest's output, so a skip there cannot be named. A verbose rerun outside the check ran without the watcher => rule: name skips from a run of checks/qa.py's own log (ask main for a verbose flag in qa.py) and never run the full e2e suite outside checks/qa.py.
- The STR table took 0.83 s in a fresh process and 0.96 s inside the suite on equally quiet baselines => rule: quote a budget's headroom from the suite's own run, since the measurement that counts is taken in that process.
