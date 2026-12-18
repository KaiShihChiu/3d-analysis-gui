---
name: lessons-qa-proving-acceptance-lines
description: Use when you write, change or report a test of an acceptance line A to G in tests/e2e, the full acceptance pass on the built application included, which is nearly every run of this role.
---

# proving-acceptance-lines

An acceptance verdict can be wrong in both directions: a test passes over the fault it was written for, a stub keeps a line green that nothing measures, a decision turns 25 tests red without a line of them changed, a dialog field that never took its value reads as a product failure, another role's half-written file is reported as a defect, or a number copied from another role goes into the table. These rules keep each line's verdict true, which is what W4-acceptance reports to the other roles.

## Do first

- Assert how the result is made (`enters`, true coefficients within 4 SE, rows); show it can fail with the role's switch.
- A number in a verdict or request is from your own run; an error inside semlab/: mtimes, then a `git archive` copy.
- One row per line: pass, FAIL, expected failure, no test (a stub) or not shown; the number, where shown, the role.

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

A probe that drives several tests on one App calls `TestCase(name).run(result)` per test and calls the module's setUpModule once by hand: `unittest.TextTestRunner(...).run(TestSuite([...]))` runs setUpModule and tearDownModule again and drops the App the probe meant to use.

Lessons: L-171, L-355

### Mark a line the product cannot meet yet expectedFailure, name the role, and report it as not met

Give the line a test of its own with `@unittest.expectedFailure` and a docstring that names the role and the request, so `checks/qa.py` stays OK for every other role and the fix shows as an unexpected success. In the report an expected failure is a line not met, never a pass. Remove the marker when the fix lands. If the main dispatches the fix in the same wave and wants the check red by design (E22, D-35), it says so; follow the dispatch.

Why: the E21 NOTE line failed on the product as built (builder-data's fault); a plain failing test would have blocked every role's integration, and a skipped one would have hidden the line.

Example: `test_e_per_wafer.py` `test_E21_a_text_column_empty_at_first_is_kept` carried the marker until W3-qa-catchup. C2's line csv test and E31's "Every row" lost theirs the same way; on 2026-12-16 one line was left marked, `test_bench.py` `test_G2_G3_budgets_with_three_jobs_and_30_switches` (builder-ui), and the check read `expected failures=1`, which a report counts as one line FAIL.

Lessons: L-98

### Count a stub as no test, and turn it into a measurement in the run its hook lands

A bench `stub(...)` line or a skipped "not there yet" test keeps the check green while nothing is measured. In the acceptance table it is "no test". When the hook, call or file it waited for lands (a dispatch or a decision says so), replace the stub with the measurement in that same run.

Why: G2 and G3 were stub lines ("needs an App test hook") from W2 until W4-acceptance and the check stayed green on them; measured with the App test hook they failed on a quiet machine (G2 p99 63 to 77 ms against 50, max 129 to 136 against 100; 3 to 4 of 30 switches over 50 ms).

Example: `tools/bench/scenarios.py` `g2_stall_during_work` and `g3_tab_switching` replaced the stubs; `test_bench.py` `test_stub_line_says_not_measured` keeps any stub left saying so; `_support.need_call(owner, name, *params)` skips only while the call or a parameter is missing, so E28 turned into a test once `filter_rows` existed.

Lessons: L-226

### When a decision changes what the product does or the keys it produces, move every test it touches and map truth keys through one helper read from the frame

Before filing a failure, read the decisions and contracts named by the line. If a decision since the test was written says the product now does otherwise, change the test to the decision and cite it in the docstring; report the old assertion as the test's error, not the product's. When a decision changes the keys a collection produces (WAFERID, SOURCE, group keys), grep tests/e2e for every test that pairs stored values or truth.json keys with a collection frame, list them, and move them in the same item (or ask main for one). Map truth keys through one helper built from the frame's LOTID, WAFERID and SOURCE, never spell them in the test, and run once with `wafer_by="ids"` pinned to diff the printed numbers.

Why: D-39 made prediction on a collection go one csv at a time, and a test that expected the stacked output was wrong, not the product. D-45 (one csv is one wafer by default, WAFERID `LOT01_W01`) turned 25 per_wafer tests red (28 failure entries) without a changed line: they read `ws.tem_values` (WAFERID W01) against ALL_SEM frames ("0 != 21"). `PerWafer.ckey`, read off the frame by SOURCE, made all 20 pass under both rules, and the 15 printed number lines diffed SAME.

Example: `test_e_per_wafer.py` `PerWafer` takes TEM through `ws.tem_for(tid, collection_id=ALL_SEM)` and maps `LOT01|W03` to `LOT01|LOT01_W03` with `ckey` / `cwafer` (from `wafer_of_source`); `test_e_edge.py` `tem_of(p, name)`; a test that means the old shape pins `wafer_by="ids"` and says so (test_e_few_dies' `real` case before W6). `FeatureOrColumnTest.collection_output` goes one member at a time through `collection_plan` / `load_sem_member` (D-39).

Lessons: L-235, L-258

### Prove each line in the built application through the App test hook, assert each dialog field before pressing Create, and say per line where it was shown

A line counts as shown in the application only when a test drove the window: `App(workspace, test_mode=True)` (backgrounded by itself), `select_tab`, `set_context`, `wait_idle`, `tab(name).test_state()` / `test_action()`, `close`, with `App.errors` empty at the end. After setting a dialog field (the Csv line, a role picker, the Rows values), read the dialog's state back and assert it shows the value before pressing Create or Apply. A line tested at package level says so in its docstring and in the report. Run with `SEMLAB_E2E_STRICT=1` so a missing name fails instead of skipping, and the E26 large case once with `SEMLAB_SLOW=1`.

Why: until W4 the UI parts of E18-E21, E26 and others were tested only at contract level; a report that says "pass" without where hides the window part, which is where the owner meets the product. In test_w_by_dataset the Csv line given "W01_LE" stayed empty without an error (it takes `W01_LE.csv`), and the TEM matched nothing ("('', '')": 6 dies, 0 matched), which read like a D14 failure of the product.

Example: `test_w_by_dataset.py` `_Base.tem_dialog(file_name, dataset_name, csv=None, add_to=None)` sets the Csv line to `<csv>.csv`; `test_w_sample.py` walks E27 on `real` (5 wafers, Row 7 fwd +2 R2 0.8965, LOWO 4 folds) with captures at both sizes; `test_w_app_flow.py` `PerWaferWindowTest` walks per_wafer.

Two more traps of a window test. Generated presses carry their own time stamps, a second apart (`ev()` in test_w_place): Tk takes a press generated within its double-click time of the last one as `<Double-Button-1>`, which resets the view, so the second ROI drag after opening another csv did nothing. And a csv a test adds as "new" differs in its bytes and in its identity cells from every csv already registered, unless the test is about duplicates: a byte-identical copy would leave open whether a stale view came from content deduplication.

Lessons: L-259, L-358, L-346

### Before reporting an error inside semlab/, compare the file mtimes with the run's start and rerun on a git archive copy of the last commit

Other roles edit semlab/ while qa's check runs. On an error inside semlab/ in a window or package test, list the mtimes of the files in the traceback against the run's start; then unpack `git archive HEAD` into the run's scratch folder (with qa's tests and tools), run the failing modules there under the scratch Watcher, and report to the owning role only a failure that repeats on the committed code. A timeout follows the same rule (acceptance-timing).

Why: in W5-qa-d45 check run 3 gave 5 errors, every one `AttributeError: 'SearchList' object has no attribute 'top'` from `model.py _build_setup`; builder-ui rewrote searchlist.py at 07:07:01 and model.py at 07:08:50, during the run. On a copy with semlab from commit 7caa112 the two window modules ran 13 OK, and so did the live tree at 07:11.

Example: the handoff says "5 errors from builder-ui's half-state (mtimes 07:07, 07:08, run start 07:03); 13 OK on 7caa112 and on the live tree at 07:11", and files nothing.

Lessons: L-260

### Base a verdict or a request on a run of your own: reproduce another role's number with its setup, and run its test change on a copy

Before another role's number goes into the acceptance table or a request, rerun it in qa's own test or probe and write its setup beside it (preset, wafers trained, scheme, care area); a number that does not reproduce is reported with both setups, never as a verdict. A request to change another role's test is written from a run of that change on a copy of the tree with the new data: make the change in the run's scratch copy, run that role's tests, and quote the diff and the numbers the run printed.

Why: builder-ui quoted unseen-wafer RMSE 0.68 and 0.72 on per_wafer; qa's recomputation of the saved `_pred.csv` from the generator's formula gave 0.087 and 0.036 over 30,000 positions with 6 training wafers, and the other setup was never written down. In W6-qa-sample five failures of builder-data's tests on the new sample became exact expectations on a copy (1768 rows, 408 rows, (24, 0), Row 8; 18 tests OK), so builder-data could apply them without a probe of its own.

Example: `tests/e2e/test_w_app_flow.py` `recompute(root, truth, saved)` and `rmse_r(a, b)` score saved predictions against the formula; W6-qa-sample's Requests to builder-data each end with the numbers "shown passing on the copy".

A request states the steps tried and what each showed, not a guessed cause, unless a switch in the run proved it; a diagnosis step that goes into a request is rerun once alone, with the switch, before it is written as a fact. A guessed cause (the prepared-table cache, for the stale Features maps) was wrong when `app.tables` was cleared, and a later request's "clearing did not help" did not reproduce on the current tree with the drop switched off.

Lessons: L-225, L-267, L-347, L-354

### Keep a new helper or child to what A1 allows and smoke it on a small set before a slow case

A helper or child under tests/e2e imports only the modules `test_A1_py38_and_allowed_imports_only` allows; a Windows-only call (ctypes, psapi) is imported inside the function behind `sys.platform == "win32"`, and the other branch returns NaN instead of importing a POSIX module. Before a slow case, run the new child on a small set in the run's scratch folder.

Why: `_few_dies_child.py` imported `resource` and A1 refused it on a line that never runs here; and the first `SEMLAB_SLOW=1` run of E26 failed only after the 60 s generation of about 620 MB, on an untested ctypes call (`peak_mb` without `argtypes`) that a 2-csv set shows in 10 s.

Example: `python -m tests.e2e._few_dies_child warm <root> <ws>` on `tools.synth.many_large.make(<scratch>/e26s, n_csv=2)` first; then `LargeFewDiesTest` once on a quiet machine (it writes the set with `tempfile.mkdtemp(prefix="semlab-e26-")` and removes it by `addCleanup`).

Lessons: L-170, L-172

### Assert the product's state by its structured fields (spec, fix, in_use), never by its display text, and turn keys into text before searching words

A label or a message line is written for the owner and carries more than the fact a test checks. Compare an alignment in use by its spec (axis, index, reverse, offset) or by `in_use["here"]`, a refusal by `fix` (`"rows"`, and its absence by `fix == ""`), and print the text for the handoff. A test that only searches a state for words calls `as_text(obj)` first, which turns every key into text, so a tuple key another role adds does not break it.

Why: three of qa's own assertions failed while the product was right. E29 compared the in-use label "Row at y 2.95, ..." (anchored) with a candidate's "Row 7, forward, offset +2"; E30 wanted an empty Predict message, which holds the notes ("6 notes. ..."); E27/E28 searched the state with `json.dumps(default=str)`, which fails on a tuple key builder-ui's edits of semlab/ui added mid-run.

Example: `tests/e2e/test_w_by_dataset.py` builds the label from `got["spec"].iloc[0]` and asserts `st["in_use"]["here"] == best`; E30 asserts `p["fix"] == ""`; E31 asserts `(p["fix"], p["rows_button"]) == ("rows", True)`; `as_text(obj)` (module level) is what E27 and E28 search.

For page words, assert only what must never be said; a sentence of the page is replaced when another role rewrites its line (C2 asserted one, and builder-ui's new proposal line replaced it mid-run), so assert `pin.flip_decided`, `flip_words` and the flip kept. Before asserting that a name is "shown" in a place, print that place's collected words once and pick, per place, the form it draws: the parity legend folds at 1280x775, and the Registry draws a csv as "W06_LE.csv", not as its wafer label.

Lessons: L-288, L-289, L-302, L-345, L-360

### Keep a product function on a test class as a module or a staticmethod, never a bare function

A plain function assigned to `cls.<name>` in setUpClass becomes a bound method: `self.<name>(x)` passes the test as its first argument. Store the module and call through it, or wrap the function with `staticmethod`.

Why: the new `TwoLayoutsTest` erred on its first call in W6-qa-after-data; the errors were qa's own, not the product's, and cost a run of the module.

Example: `tests/e2e/test_d_layouts.py` keeps `cls.marker, cls.is_note = feats.LAYOUTS_DIFFER, staticmethod(feats.is_layout_note)`; a constant needs no wrap.

Lessons: L-276

### A window test sets its own page state and runs at the owner's scale: set it in the shared opener, ask for real pixels at import, run a new class alone and after the module

A setting a test relies on (the Place page's channel, the window size) is set in the shared opener, never inherited from a class that ran before. The e2e support asks Windows for real pixels at its own import and a layout test prints the scale it ran at. A layout check at the owner's scale (2048x1152 at 125 %) runs at that scale, not at a scaled copy of a 100 % window. Run a new class alone and again after the whole module before trusting it, and run a layout test once in the check's own process before marking it expectedFailure.

Why: G1 passed alone and failed in module order, because the big-site class E left the channel on Internal and the next csv's Internal image had no peaks. Layout lines passed in the suite and failed alone, because a Tk root made by an earlier module had left the process at 100 %. A 1280 x 775 / 1.25 window gave a status label of 361 px against the owner's 354, so two lines passed that should have failed. (These three lessons are stubs: the Why is read from their What.)

Example: `open_place` sets `sumExternal` for every Place test; `tests/e2e/_support.py` asks for real pixels when imported; run `py -3.12 -I checks\qa.py` once before a layout test is marked expectedFailure.

Lessons: L-366, L-367, L-368

### Fix a test's reader and its bounds on a seeded fixture from a measured spread: the reader's setting and lean in the docstring, a truth sign asserted on the lines drawn to have it, old bounds run first on a new wafer

Before fixing a test's reader to a bound the brief sets on a noisy fixture, measure its spread and lean at a few settings in a scratch study and write the chosen setting and its lean in the test's docstring and the hand-back. A sign or ordering the truth is said to have ("one sign per kind") is asserted on the lines drawn to have it (sides differing by 1.25x or more) plus a share on all lines, and the exceptions are counted in the hand-back. When a wafer is added to a per-wafer loop, run the old bounds on it first, and loosen a bound only with the measured value and its cause in a comment.

Why: with the sketchpad's reader (Gaussian 1.0 px) the plain strip peak missed the 3 px bound on 2 of 2398 lines (max 3.27 px). The generator's +-15 % sigmas draw a few lines nearly symmetric (3 of 1199 on LOT10_W02, |d| <= 0.14 px), so "one sign per kind" is not true of every line. A new wafer's seed missed an absolute bound by a hair (+0.21 on a nearly symmetric line; 0.50 for a neighbour over 0.5 of a median). (Stubs: the Why is read from their What.)

Example: a per-wafer test that gains LOT10_W02 runs its old bounds on that wafer first and states "3 of 1199 nearly symmetric lines, excluded from the sign assertion" in the hand-back, not a silently looser bound.

Lessons: L-372, L-373, L-375

## Before hand-back

- The handoff's table has one row per line touched: result (pass, FAIL, expected failure, no test, not shown), measured numbers, "before the fix" where a switch exists, where shown (window or package), and the role a fail goes to.
- Each fault the dispatch named is listed as caught or not caught, with the probe that showed it; every number from another role is either reproduced (setup named) or marked not reproduced.
- An error inside semlab/ is filed only after the mtimes and the committed-copy rerun are quoted; a failure on qa's own assertion (a label, a message, a bound function) is fixed in the test and named as qa's.
- `checks/qa.py` read OK; `expected failures=N` and every `SKIPPED` line are named in the report as lines not met or not shown.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `docs/spec/acceptance.md` (the lines) and `docs/spec/contracts.md` 1.6 / 1.8 / 2.3 (D-39, D-45, D-38) before changing a test's expectation.
