## as of
- run 20261216-092359-54d6fb (written by the hook at the hand-back)
- 2026-12-16 (run started 09:24)

## did
- W6-qa-after-data (answers E-406 and E-407), one part: done.
  - E-406: `tests/e2e/test_c_features.py` `test_C2_a_line_csv_of_one_wafer_reads_its_600_columns` lost its expectedFailure mark and passes. It now reads each line csv alone, whole and per care area: LOT04_W01 both / LE1000 / LE500 = (1, 600); LOT04_W02 both / LE1000 / LE500 = (1, 600) (truth 1 x 600). `test_C2_position_grids_in_every_preset` no longer leaves out LOT04_W02 (`LINE_ONE_WAFER` comment updated).
  - E-407: new `tests/e2e/test_d_layouts.py` `TwoLayoutsTest` (package level, preset `real` from `S.fixture`, not `sample_data`), 3 tests, OK in 11.9 s:
    - `test_D_layouts_the_note_names_both_layouts_csv`: exactly one layouts note in `collection_facts(ALL_SEM, carearea="LE500").warnings`; its parts read off the note equal truth.json's grids A ({30 x 20: LOT01_W01, LOT01_W02, LOT02_W01, LOT02_W02}, {1 x 600: LOT04_W01, LOT04_W02}, {28 x 20: LOT03_W01}); "one grid of 31 x 2" (a grid none has); group A's notes hold the same note; `facts.layout_note(feature="GLR_FSW_L0")` equals it.
    - `test_D_layouts_no_candidate_on_the_facts_path`: `search_alignment` on `facts.feature_grid` points: best None, candidates [], the note in messages. Without facts (plain `position_grid` of every row): grid 31 x 2, best Column 0, reversed, offset +4, with "The position grid puts 10 points of a die in one cell ... merges positions".
    - `test_D_layouts_sem_alone_says_nothing_and_finds_row_7`: sem/ alone: no layouts note in warnings or any group, `layout_note` "", grid 30 x 20; both paths Row 7, forward, offset +2, R2 0.8872 (truth grid_row expected), no "merges positions".
  - R-120, five faults planted in `semlab.data` in a scratch process (`faults.py`), each caught: search ignores the note -> no_candidate test; merge message dropped -> no_candidate test; warnings lose the note -> note test; note drops LOT04_W02 -> note test; a one-layout collection warns -> sem-alone test.
- Check repair (in scope of part 3): the first check failed on G3 "jobs cancelled by a switch: none; restarted: Saving settings". Not builder-data's change. The bench counted any later job of a name seen before the first switch as a restart; the first "Saving settings" (keyed, a newer one would have cancelled it, cancelled = none) had finished and a new save followed. `tools/bench/scenarios.py` `g2_stall_during_work`: a name counts as restarted only when a job of that name seen before the first switch did not end "done". The test alone had passed before the fix (Ran 1 in 50.7 s, restarted: none).

## checks
- `tests.e2e.test_d_layouts` + C2 line test: Ran 4 in 12.8 s; the layouts errors were my own (a function stored on the class got bound); after the fix test_d_layouts Ran 3 in 11.9 s, OK (`layouts.log`, `new_tests.log`).
- Faults: `faults.log`, five lines "FAULT <name>: ran 3, caught by [...]", none "NOTHING".
- `py -3.12 -I checks/qa.py` from Bash, run 1 (`qa_check.log`): Ran 148 in 453.9 s, FAILED (failures=1, skipped=1, expected failures=1): G2/G3 `test_G2_G3_run_in_the_application_and_no_switch_cancels_a_job`, "restarted: Saving settings". semlab/ unchanged in the tree (git status: only my tests and plan.json). Rerun alone OK (`g2g3_rerun.log`).
- Run 2 after the bench fix (`qa_check_2.log`), last lines:
  - `Ran 148 tests in 377.702s`
  - `OK (skipped=1, expected failures=1)`
  - `SKIPPED tests.e2e.test_e_few_dies.LargeFewDiesTest.test_E26_twenty_large_csv_a_few_dies_each_under_10_s_and_half_a_GB: 'E26 large case ... set SEMLAB_SLOW=1'`
  - `[background] 6037 window poll(s), 0 violation(s)`, `OK (qa)`, `OK desktop scan: 52 file(s), 0 finding(s)`, exit 0.
  - The one expected failure: `tests.e2e.test_bench.BenchTest.test_G2_G3_budgets_with_three_jobs_and_30_switches` (G2/G3 budgets, as before). C2's line test is no longer an expected failure. Limit 660 s.
- Scratch folder `<scratch>/crew/qa/20261216-092359-54d6fb/`: `new_tests.log`, `layouts.log`, `faults.py`, `faults.log`, `qa_check.log`, `g2g3_rerun.log`, `qa_check_2.log`.

## left
- The window side of E-407 (the Alignment tab showing the note) is builder-ui's next item; no window test of it here.
- The bench's new restart rule was not fault-probed (R-120): a job restarted after a cancel is caught by "cancelled"; a restart that keeps the old job's state not done is caught by the new rule; neither was planted.
- W4-acceptance's open parts are untouched: D12 real pixels on per_wafer and by_dataset, E26 in the window, the strict run, 20,000 images and 50 csv, D13 on grid_row in the window; W4-acceptance parts 4, 5, 7, 8, 11; D11, D12, G8.
- R-120 fault probes of SampleShapeTest and test_w_sample: still not run.

## Discovered
- tests/e2e/test_d_layouts.py: `TwoLayoutsTest`, `_Collection(data, root, subs)` (workspace, ALL_SEM facts, grid_row TEM, the facts and plain searches), `_layout_parts(note, marker)` (reads {(rows, cols): csv names} off a layouts note).
- tests/e2e/test_c_features.py: `LINE_ONE_WAFER` stays as a name; the C2 line test loops both line csv and each care area.
- tools/bench/scenarios.py `g2_stall_during_work`: `restarted` counts only names whose job seen before the first switch did not end "done".
- Product: "Saving settings" is a keyed job (`settings:<path>`); a tab switch can save again after an earlier save finished.

## Requests
- none

## Lessons
- G3 failed once in the suite with "restarted: Saving settings" and passed alone: the bench called a second, later save a restart of the first, which had finished => rule: a bench line that judges jobs counts a restart only from the first job's own end state, never from a name seen twice.
- A function stored as a class attribute in setUpClass became a bound method and the tests erred on their first call => rule: store a module (or wrap with staticmethod) when a test class keeps a product function.
