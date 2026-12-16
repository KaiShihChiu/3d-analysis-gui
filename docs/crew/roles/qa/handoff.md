## as of
- run 20261216-072931-743d9a (written by the hook at the hand-back)
- 2026-12-16 (run started 07:29)

## did
- W6-qa-sample (answers E-134 and E-329 up to main's regeneration):
  - part 1 (preset `real` writes one csv per wafer, TEM finds its csv): done. Generated into scratch `new_real`, not into `sample_data`.
  - part 2 (the exact list, test by test, of what tests/data and tests/ui must change): done. Under Requests. Each change was made and run in a scratch copy of the tree with sample_data = the new preset (18 tests OK). The diff is `others_tests.diff` in the scratch folder.
- The new `real` (tools/synth/generate.py `REAL_CSV`, `_write_dataset_tem`, `_two_wafers`):
  - `sem/LOT01_W01.csv`, `LOT01_W02`, `LOT02_W01`, `LOT02_W02` (30x20 grid), `LOT03_W01` (rows 2..29). Each csv holds one LOTID/WAFERID and is named by it.
  - `line/LOT04_W01.csv`, `LOT04_W02` (the 1x600 line). Its own folder: in one collection with the grid csv the product reads a 31x2 grid and finds Column 0 rev +4 (R2 0.463) instead of Row 7 (see Requests). Its lot was LOT01 (the grid's ids); now LOT04.
  - Every SEM value, every TEM file of before, every image and every awkward file is byte- or value-equal to HEAD's `real` (scratch `compare.log`: 4 former csv SAME, 11 TEM SAME, 250 images 0 different, 11 awkward SAME, profile_check and levels equal; only the line's LOTID differs).
  - New TEM: `tem/grid_row_by_csv.csv` (columns Dataset, die, T1..T16; no lot or wafer; 12 dies in each of LOT01_W01, LOT01_W02, LOT02_W01, LOT02_W02; numpy best Row 7 fwd +2, R2 0.8965). `tem/per_csv/<csv>_tem.csv` for the same four csv (die and T only; R2 0.904, 0.870, 0.906, 0.907).
  - The shape of before: `awkward/two_wafers.csv` (every preset; LOT08 W01 and W02, small geometry, 3432 rows, 1768 in LE500) and `awkward/two_wafers_tem.csv` (24 dies, 12 per wafer; numpy Row 0 fwd, R2 0.952, margin 0.811). truth `awkward.two_wafers`: `wafer_names` ["two_wafers:W01", "two_wafers:W02"], `tem_dies_by_wafer` 12 and 12, and a note saying what it is.
  - truth.json gains `one_wafer_per_csv`, `csv` (per csv: path, lot, wafer, geometry, n_rows, former_csv, TEM dies per file), `former` (LOT01_grid -> its csv, with pooled inheritance numbers equal to before: LOT02 0.9066, LOT01 0.8872, LOT03 0.0001), `collection` (the 5 csv of sem/), `images.csv_of_folder`. Every TEM entry has `matched_dies_by_csv`; `sem` is a list when a file spans several csv.
  - It generates in the time of before: old 9.8 s and 8.3 s, new 9.5 s and 9.0 s (two runs each, same machine, builder-ui at work). 415 files, 80 MB. `renamed/` with `sem_other_names.csv` and `renamed/images/` (125 files) is in it.
- My own tests moved to the new shape:
  - `_support.sem_files_of` returns a list; `S.former_files(truth, "LOT01_grid")`.
  - test_fixtures: new shape test, all_tem with two_wafers, inheritance per csv and pooled, levels on the list.
  - test_d_alignment: frames from `former_files`; D6/D7/D8 resolve per csv (D7 now also shows the local alignment of LOT02_W01 leaves LOT02_W02 on the project's); project scans sem/ and line/; Dataset-column files left out of the bare-frame search (they match through a collection only).
  - test_e_model, test_b_registry (B6 counts a Dataset file's dies by DATASET), test_e_few_dies (E26 real: default rule, collection of the 5 grid csv, TEM through tem_for).
  - test_c_features: C2 leaves out `line/LOT04_W02.csv` and holds it in its own expectedFailure (builder-data).
  - test_e_by_dataset: `test_E27_a_csv_of_several_wafers...` on awkward/two_wafers (wafers and its TEM matched 12+12); new `SampleShapeTest` (3 tests).
  - tools/bench: G2 makes the collection LOT01 (LOT01_W01 + LOT01_W02) and runs on it; G5 times the 11 TEM files of before (15 bench lines OK).
- New window test `tests/e2e/test_w_sample.py` (E27's sample walk, captures at both sizes). Measured, cloaked, 0 violations:
  - "sample" (the 5 csv of sem/, nothing touched): wafer_by dataset, 5 wafers; Wafer list LOT01_W01, LOT01_W02, LOT02_W01, LOT02_W02, LOT03_W01.
  - grid_row.csv (lot and wafer): status LOT01_W01 (12, 12), LOT01_W02 (12, 12); no "Assign to csv", no "is in 2 csv".
  - grid_row_by_csv.csv: the dialog guessed the Dataset column, "names 4 csv, 4 of them registered"; status 4 x (12, 12).
  - Align all: pooled Row 7, forward, offset +2, R2 0.8965, 768 pairs (truth 0.8965). Use it: origin project.
  - LOWO: 4 folds, R2 0.954, n 768, wafer_by dataset ("48 dies on 4 wafers, 768 rows; 1 wafer has no TEM").
  - Captures (8 png) read by me: registry, alignment grid_row, alignment by_csv, model LOWO, at 1280x775 and 2048x1152. Wafers read "LOT01 / LOT01_W01".

## checks
- `.venv python -m unittest tests.e2e.test_fixtures`: Ran 24 in 60.7 s, OK.
- tests.e2e test_fixtures, test_d_alignment, test_e_by_dataset, test_e_few_dies, test_c_features, test_b_registry, test_e_model (after the line/ move): Ran 79 in 114.3 s, OK (skipped=1 SEMLAB_SLOW, expected failures=1 C2 line).
- `tests.e2e.test_bench...test_g5_g7_on_real`: OK, 15 bench lines ok.
- `tests.e2e.test_w_sample` under a scratch Watcher: Ran 4 in 71.2 s, OK, 1146 polls, 0 violations (`w_sample_2.log`). The first run failed when line/ was still in sem/ (`w_sample_1.log`).
- Other roles' tests on the copy with the new sample: before my changes 5 failed or errored (`others_new.log` of the first run: test_anchor KeyError, test_single_csv KeyError, test_wafer_by KeyError and (24,0) != (0,24), test_output_rowcol 0 != 8). After: tests.data.test_anchor.SampleDataTest, test_facts_grid.SampleDataTest, test_output_rowcol.SampleDataTest, test_single_csv.SeveralWafersTest, test_wafer_by: Ran 18 in 43.1 s, OK. tests.ui.test_images unchanged: Ran 11 in 148.4 s, OK (skipped=1), 0 violations.
- `py -3.12 -I checks\qa.py`, three runs; the last counts:
  - run 1 (from PowerShell): the check itself crashed, `UnicodeDecodeError: 'cp950' codec can't decode byte 0xe2` in `_common.run`'s reader. PowerShell's environment has PYTHONIOENCODING set: the test children wrote UTF-8, and the `-I` parent read cp950. Runs 2 and 3 were started from bash, where it is not set.
  - run 2: Ran 145 in 473.7 s, 1 failure, G2/G3 `test_G2_G3_run_in_the_application...`: "the model run did not start". My G2 change had put the context on LOT01_W01 alone, one wafer, and LOWO needs two. G2 now makes the collection LOT01 (LOT01_W01 + LOT01_W02, the LOT01_grid of before). Alone: Ran 1 in 68.3 s, OK (its budget lines over budget on a loaded machine; that is the expected-failure test).
  - run 3 (08:44 to 08:52, `qa_check_3.log`): `Ran 145 tests in 445.053s`, `OK (skipped=1, expected failures=2)`, `[background] 7065 window poll(s), 0 violation(s)`, `OK (qa)`, `OK desktop scan: 51 file(s), 0 finding(s)`. The only skip is E26's large case (SEMLAB_SLOW). The expected failures: G2/G3 budgets (as before) and C2's line csv of one wafer (new, builder-data). Limit 660 s.

- Scratch folder `<scratch>/crew/qa/20261216-072931-743d9a/`:
  - `new_real/`: the generated preset.
  - `compare.log`: HEAD's real against the new one.
  - `caps/`: 8 png captures.
  - `w_sample_1.log`, `w_sample_2.log`, `pkg_tests.log`, `mix_probe.log`.
  - `others_new.log`, `ui_images_new.log`, `others_tests.diff`, and `tree/`: the copy with the other roles' tests changed.
  - `g2.log`, `g2b.log`, `qa_check_1.log` to `qa_check_3.log`.

## left
- Main's step: regenerate `sample_data` (`python -m tools.synth.make_fixtures --out sample_data --preset real`, delete the old `sample_data/sem/*.csv` first: the generator does not remove files) once builder-data's test changes are in. That also closes E-134 and E-329.
- E27's sentence in acceptance.md is main's (proposed under Requests). `test_w_sample` asserts the new sentence.
- The hand-off `## left` of W5-qa-d45 stays with W4-acceptance (not touched): D12 real pixels on per_wafer and by_dataset, E26 in the window, the strict run, 20,000 images and 50 csv, D13 on grid_row in the window, R-120 fault probes; W4-acceptance parts 4, 5, 7, 8, 11; D11, D12, G8.
- The check gains about 70 s (test_w_sample); run 3 took 445 s of 660. Selecting the Model tab waited 31.6 s in the first walk and 6.2 s in the check (builder-ui at work); not a measured budget.
- R-120 fault probes of SampleShapeTest and test_w_sample: not run. test_w_sample did fail for a real cause once (line/ still in sem/).

## Discovered
- tools/synth/generate.py: `REAL_CSV` (folder, stem, lot, wafer, geometry, former csv), `BY_CSV`, `DATASET_COLUMN`, `sem_rels(sem, all_rels)`, `_join_sems`, `_write_dataset_tem`, `_two_wafers`, `TWO_WAFERS`; tools/synth/verify.py `read_tem` reads a `dataset_column` with `dataset_of`.
- tests/e2e/_support.py `former_files(truth, name)`; test_e_by_dataset.py `SampleShapeTest`; test_c_features.py `LINE_ONE_WAFER`; tests/e2e/test_w_sample.py (`shots(name)` saves both sizes).
- Product facts:
  - A collection of the grid csv and the line csv (same feature names, two layouts) reads one position grid of both (31x2) and the search returns a wrong series with no warning.
  - line/LOT04_W02.csv alone reads group A as 1x1 (LOT04_W01 alone and both together read 1x600).
  - The TEM dialog counts dies by lot and wafer: the Dataset file with 48 dies says "768 values, 12 dies".
  - Under the default rule a raw TEM frame (LOT01/W01) does not meet a collection frame (WAFERID LOT01_W01); tests that search a bare frame pin `ids` or take TEM through `tem_for`.

## Requests
- to builder-data: tests/data/test_anchor.py SampleDataTest reads sample_data's whole folder, `LOT01_grid` and `LOT02_grid` (KeyError on the new sample) => done when: setUpClass scans `sample_data/sem` and `sample_data/awkward` only (not line/), keeps `synth.by_ids(ws)`, and makes the home frames from collections `ws.create_sem_collection(n, [ids of truth["former"][n]["files"]], wafer_by="ids")` for n in LOT01_grid, LOT02_grid, loaded with `load_sem_collection(cid, carearea="LE500")`; every number stays (all grid 32 x 25, all spec Row 8 fwd +2, home Row 7 fwd +2, model_rows_with_sem from truth 384); shown passing on the copy (scratch others_tests.diff).
- to builder-data: tests/data/test_output_rowcol.py SampleDataTest scans the whole sample (line/ makes the grid 33 x 2 under ids, spec Column 0, "0 != 8") and reads `LOT01_grid` => done when: it scans `sem` and `awkward` only with `synth.by_ids(ws)`, and `LOT01_grid` becomes `LOT01_W01` (ids lookup and `out_all["SOURCE"] == "LOT01_W01"`); numbers: spec Row 8 fwd +2 on the collection, T1..T3 at (7,2), (7,3), (7,4), as before.
- to builder-data: tests/data/test_single_csv.py SeveralWafersTest.test_lot01_grid_alone needs a csv of two wafers, which sem/ no longer has => done when: it copies `sample_data/awkward/two_wafers.csv` into a folder of its own and opens that; name `two_wafers`; wafers [("two_wafers:W01","W01"), ("two_wafers:W02","W02")]; LE500 rows 1768 (was 33050); warning "two_wafers holds 2 wafers"; TEM `sample_data/awkward/two_wafers_tem.csv`: 24 dies, unmatched []; facts wafers two_wafers:W01/W02; dies= with facts 408 rows (truth `awkward.two_wafers`).
- to builder-data: tests/data/test_wafer_by.py FourCsvTest.test_several_wafers_in_one_csv uses `LOT01_grid` and `LOT03_fewer_rows` => done when: the collection is [ids["two_wafers"], ids["LOT03_W01"]] and got == [("LOT03","LOT03_W01","W01"), ("LOT08","two_wafers:W01","W01"), ("LOT08","two_wafers:W02","W02")], warning "two_wafers holds 2 wafers", rows equal under ids as before.
- to builder-data: tests/data/test_wafer_by.py TemForTest.test_four_combinations_on_sample_data expects grid_row unmatched under the default ("is in 2 csv: LOT01_grid, LOT01_line"), which the new sample removes on purpose => done when: plain grid_row under dataset is (24, 0) with WAFERID {LOT01_W01, LOT01_W02}; named uses DATASET = "LOT01_" + WAFERID (same frame as plain), spelled its lower case + ".CSV"; nowhere W07_LE500 stays (0, 24) with its note; `tem/grid_row_by_csv.csv` gives (48, 0) on LOT01_W01, LOT01_W02, LOT02_W01, LOT02_W02; under ids plain and named (24, 0) with W01, W02 (the "is in N csv" note stays covered by by_dataset and the test's own four csv).
- to builder-data: tests/data/test_facts_grid.py SampleDataTest.test_sample_data_tem_on_lot01 passes unchanged on the new sample, but its comment says LOT01_grid and LOT01_line hold the same wafers => done when: the comment says the test pins ids because grid_row's raw LOT01/W01 keys meet the frame under ids (no number changes).
- to builder-ui: tests/ui/test_images.py reads sample_data/images/LOT01/W01, awkward/broken.tiff and Internal_Site_x_.tiff, all byte-equal in the new sample => done when: nothing to change (it ran 11 OK, 1 skip, on the copy); tests/ui/test_wafer_by.py names sample_data in a docstring only.
- to builder-data: `position_grid`'s automatic tolerance reads `line/LOT04_W02.csv` alone (one wafer of the 1x600 line, 25 dies, columns 0.015 apart, jitter 0.005) as 1x1, where LOT04_W01 alone reads 1x600 => done when: `tests.e2e.test_c_features.FeaturesTest.test_C2_a_line_csv_of_one_wafer_reads_its_600_columns` shows as an unexpected success.
- to builder-data: a collection of csv of two layouts under the same feature names (sem/ plus line/ of the new sample) reads one 31x2 grid and the search returns Column 0 rev +4 (R2 0.463) with no warning => done when: the product says the members' layouts differ (location groups or a note on the collection) instead of a silent wrong alignment; scratch `mix_probe.log` has the case.
- to builder-ui: the TEM dialog's count for a file with a Dataset column and no lot or wafer counts dies by lot and wafer ("768 values, 12 dies" for tem/grid_row_by_csv.csv, 48 dies) => done when: it counts (dataset, die) and says 48 dies.
- to main: acceptance.md E27, replace the sentence from "`sample_data` is of the other shape" to its end by: "`sample_data` is of the owner's shape: one csv per wafer, named by it (`sem/LOT01_W01` ... `LOT03_W01`; the line layout in `line/`). A collection of `sem/` made with no choice touched has one wafer per csv, named by the csv; its TEM is matched for every die with TEM with no assignment asked: `tem/grid_row.csv` by lot and wafer, `tem/grid_row_by_csv.csv` by its Dataset column, `tem/per_csv/<csv>_tem.csv` each assigned to its csv; Align all finds Row 7 forward +2 and LOWO holds out one csv a fold. A csv of several wafers (`awkward/two_wafers.csv`) gives "name:id" wafers, never one, and its TEM by lot and wafer is matched to both." => done when: the line reads so (tests: test_w_sample, test_e_by_dataset SampleShapeTest).
- to main: regenerate sample_data after builder-data's five test changes are in (delete `sample_data/sem/*.csv` and `tem/` first) => done when: `sample_data/sem` lists the 5 csv, `sample_data/line` 2, `sample_data/renamed/images` 125 files, and builder-data's and builder-ui's checks pass on it.

## Lessons
- The first window walk on the new sample, with the line csv in sem/, aligned to Column 0 (R2 0.46) instead of Row 7: a collection of two layouts reads one grid, and the old sample never showed it because its TEM matched nothing => rule: when a fixture's shape changes, walk the default flow (register, collect all, align, run) on it in the window before calling the fixture right.
- The check run from PowerShell crashed in its own reader (cp950 against UTF-8 children, PYTHONIOENCODING set there), and the same check from bash ran => rule: run `py -3.12 -I checks/qa.py` from the Bash tool, never from PowerShell.
- G2 on one csv of the new sample did not start its LOWO run: one csv is one wafer => rule: when a fixture splits a csv into one csv per wafer, any scenario that ran on the old csv runs on a collection of the new csv.
- Every change asked of another role's test was made and run in a scratch copy of the tree with the new data, and five failures turned into exact numbers (1768 rows, 408 rows, (24, 0), Row 8) => rule: write the brief of another role's test change from a run of that change on a copy, never from reading the test.
