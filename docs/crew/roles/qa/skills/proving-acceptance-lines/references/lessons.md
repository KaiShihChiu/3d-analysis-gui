# Lessons behind lessons-qa-proving-acceptance-lines

## L-98 — 2026-12-15 — [crew-qa] An acceptance line the product cannot meet would have left the role ch
- What: [crew-qa] An acceptance line the product cannot meet would have left the role check red for every role => rule: give it a test of its own with `@unittest.expectedFailure` and a docstring naming the role, so the check stays OK and the fix shows up as an unexpected success.
- Why: the E21 NOTE line failed on the product as built (builder-data's fault); a plain failing test would have turned `checks/qa.py` red for every role's integration until the fix, and a skipped one would have hidden the line
- How to apply: `test_E21_a_text_column_empty_at_first_is_kept` carried `@unittest.expectedFailure` with the role and the request in its docstring and was unmarked when the fix landed (W3-qa-catchup); in a report an expected failure is a line not met, never a pass; where the main wants the check red instead (E22, D-35) it says so in the dispatch
- Rule: An acceptance line the product cannot meet yet gets a test of its own marked expectedFailure with a docstring naming the role, and is reported as not met
- Source: handoff-rule of run 20261215-012410-ec25f7#56fbd18f10

## L-133 — 2026-12-15 — [crew-qa] The dispatch wanted a feature with ERR to "still train and predict". I
- What: [crew-qa] The dispatch wanted a feature with ERR to "still train and predict". It did both, but only an assertion on the coefficient and on `report["enters"]` showed that the feature had left its location group => rule: an acceptance test for a data fault also asserts how the feature enters the table and recovers its true coefficient, not only that a model runs.
- Why: with 5 ERR cells GLR_BSW_L0 still trained and predicted, but it had left the structure group and entered as the site mean: LOWO gave 0.177 for a true 0.8 (se 0.095) and RMSE 0.393 against noise 0.30; a "runs" assertion passed over the fault that D-35 then fixed
- How to apply: in tests/e2e assert `report["enters"]` per feature (structure, site_mean, site) and each true coefficient of truth.json within 4 SE (`test_e_edge.py` E22, `test_e_per_wafer.py` E18), besides the row counts and that a prediction exists
- Rule: An acceptance test for a data fault asserts how the feature enters the table and that its true coefficient is recovered, not only that a model runs
- Source: handoff-rule of run 20261215-043442-9c932b#f79bc16f5f

## L-170 — 2026-12-15 — [crew-qa] My first SLOW run of E26 failed only after the 60 s generation, becaus
- What: [crew-qa] My first SLOW run of E26 failed only after the 60 s generation, because of an untested ctypes call in the child; a 2-csv smoke of the child would have caught it in 10 s => rule: smoke a new child or helper on a small set before running a slow case that costs a minute of the machine.
- Why: the E26 large case generates about 620 MB for 60 s before its child runs; `_few_dies_child.peak_mb` called psapi without `argtypes`, the -1 pseudo-handle overflowed and the run failed after the generation, a minute of a shared machine for a bug a 2-csv set shows in 10 s
- How to apply: run a new child (`python -m tests.e2e._few_dies_child warm|measure ROOT WS`) on `tools.synth.many_large.make(out, n_csv=2)` in the run's scratch folder first; only then run `SEMLAB_SLOW=1` once on a quiet machine
- Rule: A new helper or child under tests/e2e imports only what the A1 scan allows on Windows and passes a small smoke run before any slow case
- Source: handoff-rule of run 20261215-092513-dd585a#92a85b94ae

## L-171 — 2026-12-15 — [crew-qa] The E25 fixture gives the same folds with the single prune pass as wit
- What: [crew-qa] The E25 fixture gives the same folds with the single prune pass as with the repeat, so the acceptance test cannot show that defect => rule: when asked to show a test can fail, run each named faulty behaviour through it with the role's switch and report the ones it does not catch, instead of claiming them.
- Why: E25's test catches `prune=False` (8 features, 2 to 7 zero features per fold) but a probe with `semlab.ml.select._PRUNE_REPEAT = False` gave the very same folds and final model on per_wafer (seed 7): claimed as covered, the single-pass defect would have had no acceptance test at all
- How to apply: for each fault the dispatch names, switch it on with the role's own switch (`prune=False`, `_PRUNE_REPEAT`, `anchor=None`, a patched `load_sem_collection`) in a scratch probe or inside the test, run the test, and list caught and not caught in the handoff, naming the unit test that covers the rest (tests/ml/test_nested.py for the single pass)
- Rule: To show a test can fail, run each named faulty behaviour through it with the switch of the role that owns it and report the ones it does not catch
- Source: handoff-rule of run 20261215-092513-dd585a#455f1e1a2a

## L-172 — 2026-12-15 — [crew-qa] `resource` is in the standard library but not on Windows, and A1's sca
- What: [crew-qa] `resource` is in the standard library but not on Windows, and A1's scan refused it => rule: a helper in tests/e2e imports only what the A1 scan allows on Windows; branch on platform without importing POSIX modules.
- Why: `_few_dies_child.py` imported `resource` for its non-Windows branch; A1 (`test_A1_py38_and_allowed_imports_only`) scans every .py under tests/ statically and refused it, so the first check of the run failed on a line that never runs on this machine
- How to apply: in a helper under tests/e2e import only the standard modules A1 allows and the project's own; a Windows-only call (ctypes, psapi) is imported inside the function behind `sys.platform == "win32"`, and the other branch returns NaN rather than importing a POSIX module
- Rule: A new helper or child under tests/e2e imports only what the A1 scan allows on Windows and passes a small smoke run before any slow case
- Source: handoff-rule of run 20261215-092513-dd585a#224d14d39d

## L-225 — 2026-12-15 — [crew-qa] builder-ui reported an unseen-wafer RMSE of 0.68 and 0.72; qa's own re
- What: [crew-qa] builder-ui reported an unseen-wafer RMSE of 0.68 and 0.72; qa's own recomputation from the generator's formula gives 0.087 and 0.036 on the 6-wafer run => rule: a number another role quotes is reproduced with its setup written down, never copied into a verdict.
- Why: in W4-acceptance (run 20261215-150911-5f2353) builder-ui's walk quoted unseen-wafer RMSE 0.68 and 0.72 on per_wafer; qa recomputed the truth of the saved `_pred.csv` from the generator's formula (equal to `truth_by_col` to 2.8e-14) and got 0.087 (LOT02|W02) and 0.036 (LOT03|W02) over 30,000 positions with 6 training wafers, 8 to 20 times smaller; the other setup was never written down, so the two could not be compared
- How to apply: before another role's number goes into the acceptance table or a request, rerun it in qa's own test or probe (`tests/e2e/test_w_app_flow.py` `recompute(root, truth, saved)` for saved predictions) and write its setup beside it (preset, wafers trained, scheme, care area); a number that does not reproduce is reported with both setups, never as a verdict
- Rule: Base a verdict or a request to another role on a run of your own: reproduce its number with the setup written down, and run a change to its test on a copy of the tree
- Source: handoff-rule of run 20261215-150911-5f2353#857241f3d5

## L-226 — 2026-12-15 — [crew-qa] The bench had stubbed G2 and G3 since W2 ("needs an App test hook"), a
- What: [crew-qa] The bench had stubbed G2 and G3 since W2 ("needs an App test hook"), and the check stayed green with them => rule: when a hook a stub waited for lands, the stub turns into a measurement in the same run, and a stub line counts as "no test" in the acceptance table.
- Why: tools/bench/scenarios.py had G2 and G3 as `stub(...)` lines ("needs an App test hook") from W2 until W4-acceptance, and the check stayed green on them, so the two lines looked covered while nothing measured them; once the App test hook was used (run 20261215-150911-5f2353) both failed on a quiet machine (G2 p99 63 to 77 ms against 50, max 129 to 136 against 100; 3 to 4 of 30 switches over 50 ms)
- How to apply: when a dispatch or a decision lands the hook a stub names, replace the stub with the measurement in the same run (`g2_stall_during_work`, `g3_tab_switching`); in the acceptance table a stub line is "no test", and `test_stub_line_says_not_measured` keeps any stub left saying so
- Rule: When the hook a stub waited for lands, turn the stub into a measurement in the same run; until then a stub line counts as no test
- Source: handoff-rule of run 20261215-150911-5f2353#3d62f57903

## L-235 — 2026-12-15 — [crew-qa] D-45 turned 25 older per_wafer tests red (28 failure entries with subt
- What: [crew-qa] D-45 turned 25 older per_wafer tests red (28 failure entries with subtests) without touching a line of them: they read `tem_values` against collection frames => rule: when a decision renames the keys a collection produces, list every test that pairs stored values with a collection frame, and plan their move to the new reader in the same item.
- Why: D-45 made a collection name each wafer by its csv (WAFERID LOT01_W01); 25 older per_wafer tests (28 failure entries with subtests) went red in run 20261215-170105-08ca01 with no line of them changed, because they took TEM from `ws.tem_values` (WAFERID W01) and frames from ALL_SEM, so no TEM row found its die ("0 != 21", "missing 100 %"); their move needed an item of its own, W5-qa-d45
- How to apply: when a decision changes the keys a collection produces (WAFERID, SOURCE, group keys), grep tests/e2e for every test that pairs stored values (`tem_values`, truth.json keys) with a collection frame, list them in the handoff and move them to the new reader (`tem_for`) in the same item, or ask main for one
- Rule: When a decision changes the keys a collection produces, list every test that pairs stored values or truth keys with its frames, and map the keys through one helper read from the frame
- Source: handoff-rule of run 20261215-170105-08ca01#916bf482b8

## L-258 — 2026-12-16 — [crew-qa] The per_wafer tests read truth.json's `LOT|W0n` keys straight against
- What: [crew-qa] The per_wafer tests read truth.json's `LOT|W0n` keys straight against collection frames; one mapping read off the frame by SOURCE (`ckey`) made them pass under both wafer rules with no other change => rule: when a test pairs truth keys with product frames, map the keys through one helper read from the frame, so the test runs under either rule and the numbers can be diffed.
- Why: in W5-qa-d45 (run 20261215-200947-e4f4c9) test_e_per_wafer read truth.json's `LOT01|W03` against collection frames, which spell it `LOT01|LOT01_W03` under D-45; `PerWafer.ckey` and `cwafer`, built off the frame by SOURCE, made all 20 tests pass under the default and under `wafer_by="ids"`, and a diff of the 15 printed number lines (19 for test_e_edge and test_e_few_dies) said SAME
- How to apply: in a test that pairs truth keys with a product frame, map the keys through one helper built from the frame's LOTID, WAFERID and SOURCE (`PerWafer.wafer_of_source`, `ckey`, `cwafer` in test_e_per_wafer.py; `tem_of(p, name)` in test_e_edge.py), never spell the key in the test; then run once with `wafer_by="ids"` pinned and diff the printed numbers
- Rule: When a decision changes the keys a collection produces, list every test that pairs stored values or truth keys with its frames, and map the keys through one helper read from the frame
- Source: handoff-rule of run 20261215-200947-e4f4c9#75f0cffe59

## L-259 — 2026-12-16 — [crew-qa] The Csv line given "W01_LE" stayed empty without an error, and the TEM
- What: [crew-qa] The Csv line given "W01_LE" stayed empty without an error, and the TEM matched nothing ("('', '')": 6 dies, 0 matched) => rule: after setting a dialog field in a window test, assert the dialog's state shows it before pressing Create.
- Why: in W5-qa-d45 (run 20261215-200947-e4f4c9) test_w_by_dataset gave the TEM dialog's Csv line "W01_LE"; the line takes the file name (`W01_LE.csv`), stayed empty without an error, and the TEM matched nothing ("('', '')": 6 dies, 0 matched), which read like a D14 failure of the product
- How to apply: after setting a dialog field in a window test (the Csv line, a role picker, the Rows values), read the dialog's state back and assert it shows the value before pressing Create or Apply; `_Base.tem_dialog(file_name, dataset_name, csv=None, add_to=None)` in test_w_by_dataset.py sets the Csv line to `<csv>.csv`
- Rule: After setting a dialog field in a window test, assert the dialog's state shows it before pressing Create
- Source: handoff-rule of run 20261215-200947-e4f4c9#451c39b616

## L-260 — 2026-12-16 — [crew-qa] Five window errors in one check run all came from one product file tha
- What: [crew-qa] Five window errors in one check run all came from one product file that builder-ui rewrote minutes before; a copy with the last commit's semlab passed, as did the live tree 3 minutes later => rule: when window tests fail inside semlab/ui, compare the file mtimes with the run's start, and run the modules on a `git archive` copy of the last commit before reporting anything.
- Why: in W5-qa-d45 (run 20261215-200947-e4f4c9) check run 3 gave 5 errors, every one `AttributeError: 'SearchList' object has no attribute 'top'` from `model.py _build_setup`; builder-ui rewrote searchlist.py at 07:07:01 and model.py at 07:08:50, during the run. The two window modules on a copy with semlab from commit 7caa112 ran 13 OK in 88.7 s, and the live tree at 07:11 ran 13 OK in 85.4 s
- How to apply: on an error inside semlab/ in a window test, list the mtimes of the files in the traceback against the run's start; then make a copy of the last commit's tree in the run's scratch folder (`git archive HEAD` unpacked there, with qa's own tests and tools) and run the failing modules on it under the scratch Watcher; report to the owning role only a failure that repeats on the committed code
- Rule: When window tests fail inside semlab/, compare the file mtimes with the run's start and rerun the modules on a git archive copy of the last commit before reporting
- Source: handoff-rule of run 20261215-200947-e4f4c9#24ed89423c

## L-267 — 2026-12-16 — [crew-qa] Every change asked of another role's test was made and run in a scratc
- What: [crew-qa] Every change asked of another role's test was made and run in a scratch copy of the tree with the new data, and five failures turned into exact numbers (1768 rows, 408 rows, (24, 0), Row 8) => rule: write the brief of another role's test change from a run of that change on a copy, never from reading the test.
- Why: W6-qa-sample (run 20261216-072931-743d9a) listed what tests/data and tests/ui must change for the new sample; each change was made and run in a scratch copy of the tree with the new preset as sample_data, and the five failures (KeyErrors, "(24, 0) != (0, 24)", "0 != 8") became exact expectations (1768 rows, 408 rows, (24, 0), Row 8), 18 tests OK on the copy, so builder-data got requests it could apply without a probe of its own
- How to apply: for a request to change another role's test, copy the tree to the run's scratch folder, put the new data in it, make the change there and run that role's tests; write the request from the diff and the numbers the run printed, and say it was shown on the copy
- Rule: Base a verdict or a request to another role on a run of your own: reproduce its number with the setup written down, and run a change to its test on a copy of the tree
- Source: handoff-rule of run 20261216-072931-743d9a#b9037df0b0
