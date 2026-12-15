---
name: lessons-qa-proving-acceptance-lines
description: Use when you write, change or report a test of an acceptance line A to G in tests/e2e, the full acceptance pass on the built application included, which is nearly every run of this role.
---

# proving-acceptance-lines

An acceptance test can pass over the fault it was written for: the model ran while the feature had left its group, the test was claimed to catch a defect it gives the same answer for, a line the product cannot meet turned every role's check red, or a test kept asserting the behaviour a decision has since replaced. These rules keep each line's verdict true, which is what W4-acceptance reports to the other roles.

## Do first

- Assert how the result is made (`enters`, true coefficients within 4 SE, rows equal), not only that it runs.
- Show it can fail: run each named fault through it with the role's switch; report what it misses.
- One row per line: pass, FAIL, expected failure or not shown, the number, where shown, and the role a fail goes to.

## Rules

### Assert how the result is made, not only that it runs: how each feature enters, the true coefficients, the rows

For a data or model line, assert how every feature enters the table (`report["enters"]`: structure, site_mean, site), that each true coefficient of truth.json is recovered within 4 SE, and the row counts or equality the line names, besides that a model trains and predicts. Print the measured numbers so the handoff's table can quote them.

Why: with 5 ERR cells GLR_BSW_L0 still trained and predicted, but it had left the structure group and entered as the site mean; LOWO gave 0.177 for a true 0.8 (se 0.095) and RMSE 0.393 against noise 0.30. Only the coefficient and `enters` assertions caught it, and D-35 fixed it.

Example: `tests/e2e/test_e_edge.py` `test_E22_a_feature_with_ERR_cells_still_trains_and_predicts` and `..._stays_at_the_TEM_positions`; `test_e_per_wafer.py` `test_E18_training_table_and_lowo_recover_the_true_model` (FSW 2.478 for 2.5, se 0.030).

Lessons: L-133

### Show the test can fail: run each named fault through it with the owning role's switch and report what it misses

For each faulty behaviour the dispatch or the line names, switch it on with the switch the owning role left (`prune=False`, `semlab.ml.select._PRUNE_REPEAT = False`, `replace(spec, anchor=None)`, a patched `load_sem_collection`), run the test, and list in the handoff what it catches and what it does not. Name the unit test that covers what it misses; do not tune a test to a seed to make it catch something.

Why: E25's test catches `prune=False` (8 features; 2 to 7 zero features per fold), but with `_PRUNE_REPEAT = False` per_wafer (seed 7) gives the very same folds and final model. Claimed as covered, the single-pass defect would have had no test at all; it is covered by builder-ml's `tests/ml/test_nested.py`.

Example: `AutoPruneTest.faults(t, case, df, res)` returns the faults of one result and the test asserts that `prune=False` gives some; the anchor tests in `AnchorTest` assert that `anchor=None` would have read two rows off.

Lessons: L-171

### Mark a line the product cannot meet yet expectedFailure, name the role, and report it as not met

Give the line a test of its own with `@unittest.expectedFailure` and a docstring that names the role and the request, so `checks/qa.py` stays OK for every other role and the fix shows as an unexpected success. In the report an expected failure is a line not met, never a pass. Remove the marker when the fix lands. If the main dispatches the fix in the same wave and wants the check red by design (E22, D-35), it says so; follow the dispatch.

Why: the E21 NOTE line failed on the product as built (builder-data's fault); a plain failing test would have blocked every role's integration, and a skipped one would have hidden the line.

Example: `test_e_per_wafer.py` `test_E21_a_text_column_empty_at_first_is_kept` carried the marker until W3-qa-catchup; `checks/qa.py` then read `OK (expected failures=1)`, which a W4 report counts as one line FAIL.

Lessons: L-98

### When a decision changes what the product does, change the test to the decision instead of reporting the product

Before filing a failure, read the decisions and contracts named by the line. If a decision since the test was written says the product now does otherwise, change the test to the decision and cite it in the docstring; report the old assertion as the test's error, not the product's.

Why: D-39 (contracts 1.6) makes prediction on a collection go one csv at a time: a member whose own grid lacks the anchored TEM row gets empty predictions and a note, rows at grid cells a member lacks are no longer made, and a DIE prediction may differ in the last digit (4.3e-14). An end-to-end test that expected the stacked output is now wrong, not the product.

Example: `FeatureOrColumnTest.collection_output` predicts on the stacked frame `p.frames[CA][0]`; under D-39 compare each member's `_pred.csv` with the one written from that csv alone, as `test_E24_each_members_output_from_the_collection_equals_its_output_alone` does. In the app the per-csv path is `semlab/ui/predict_jobs.py` `predict_job` and `_member`.

### Prove each line in the built application through the App test hook and say per line where it was shown

In W4-acceptance a line counts as shown in the application only when a test drove the window: `App(workspace, test_mode=True)` (backgrounded by itself), `select_tab`, `set_context`, `wait_idle`, `tab(name).test_state()` / `test_action()`, `close`, with `App.errors` empty at the end. A line tested at package level says so in its docstring and in the report. Run with `SEMLAB_E2E_STRICT=1` so a missing name fails instead of skipping, and the E26 large case once with `SEMLAB_SLOW=1`.

Why: until W4 the UI parts of E18-E21, E26 and others were tested only at contract level (no hook); a report that says "pass" without where hides the window part, which is where the owner meets the product.

Example: the W3 tables have a column "result" per line and a docstring "tested at contract level; the App test hook arrives in W4"; the E26 window test needs the Model tab's `build_tables` dies and table sizes from `test_state()`, the warm time from Build tables to tables shown, and Tk-thread gaps.

### Keep a new helper or child to what A1 allows and smoke it on a small set before a slow case

A helper or child under tests/e2e imports only the modules `test_A1_py38_and_allowed_imports_only` allows; a Windows-only call (ctypes, psapi) is imported inside the function behind `sys.platform == "win32"`, and the other branch returns NaN instead of importing a POSIX module. Before a slow case, run the new child on a small set in the run's scratch folder.

Why: `_few_dies_child.py` imported `resource` and A1 refused it on a line that never runs here; and the first `SEMLAB_SLOW=1` run of E26 failed only after the 60 s generation of about 620 MB, on an untested ctypes call (`peak_mb` without `argtypes`) that a 2-csv set shows in 10 s.

Example: `python -m tests.e2e._few_dies_child warm <root> <ws>` on `tools.synth.many_large.make(<scratch>/e26s, n_csv=2)` first; then `LargeFewDiesTest` once on a quiet machine (it writes the set with `tempfile.mkdtemp(prefix="semlab-e26-")` and removes it by `addCleanup`).

Lessons: L-170, L-172

## Before hand-back

- The handoff's table has one row per line touched: result (pass, FAIL, expected failure, not shown), measured numbers, "before the fix" where a switch exists, where shown (window or package), and the role a fail goes to.
- Each fault the dispatch named is listed as caught or not caught, with the probe that showed it.
- `checks/qa.py` read OK; `expected failures=N` and every `SKIPPED` line are named in the report as lines not met or not shown.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `docs/spec/acceptance.md` (the lines) and `docs/spec/contracts.md` 1.6 / 2.3 (D-39, D-38) before changing a test's expectation.
