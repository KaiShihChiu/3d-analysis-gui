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

## L-276 — 2026-12-16 — [crew-qa] A function stored as a class attribute in setUpClass became a bound me
- What: [crew-qa] A function stored as a class attribute in setUpClass became a bound method and the tests erred on their first call => rule: store a module (or wrap with staticmethod) when a test class keeps a product function.
- Why: a plain function assigned to `cls.<name>` in setUpClass is a descriptor, so `self.<name>(x)` passes `self` as its first argument; the new `TwoLayoutsTest` erred on its first call (Ran 4 in 12.8 s with errors, all qa's own) until the attribute was wrapped.
- How to apply: when a test class keeps a product function, store its module (`cls.feats = feats`, then `self.feats.is_layout_note(...)`) or wrap it: `cls.is_note = staticmethod(feats.is_layout_note)` as in `tests/e2e/test_d_layouts.py`; plain values (strings, numbers) need nothing.
- Rule: Keep a product function on a test class as a module or a staticmethod, never as a bare function attribute
- Source: handoff-rule of run 20261216-092359-54d6fb#f798a395c2

## L-288 — 2026-12-16 — [crew-qa] E29 failed on my own assertion: I compared the alignment in use by its
- What: [crew-qa] E29 failed on my own assertion: I compared the alignment in use by its label with a candidate's label, but a stored alignment carries its anchor ("Row at y 2.95, ..." against "Row 7, forward, offset +2") => rule: compare an alignment in use by its spec (axis, index, reverse, offset) or by `in_use["here"]`, never its label against a candidate's.
- Why: the alignment in use is labelled by its anchor ("Row at y 2.95, forward, first TEM structure at x 1.4"), a candidate by its series ("Row 7, forward, offset +2"); E29 failed on qa's own assertion in run 1 of `E_ModelTest` while the product was right.
- How to apply: in `tests/e2e/test_w_by_dataset.py` build the series label from the stored spec (`spec.axis`, `spec.index`, `spec.reverse`, `spec.offset`) or compare `st["in_use"]["here"]` with the candidate's label; never compare the in-use label text with a candidate's.
- Rule: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Source: handoff-rule of run 20261216-170055-a662f7#5f805ffaed

## L-289 — 2026-12-16 — [crew-qa] E30 failed on my own assertion: I wanted an empty Predict message, but
- What: [crew-qa] E30 failed on my own assertion: I wanted an empty Predict message, but the message line holds the notes ("6 notes. ...") => rule: assert a Predict refusal by `fix`, and its absence by `fix == ""`, not by the message text.
- Why: the Predict page's `message` holds the notes ("6 notes. ...") even when nothing is refused; E30 asserted an empty message and failed on qa's own assertion in run 1 of `E_ModelTest`.
- How to apply: read the Predict state's `fix`: a refusal is `p["fix"] == "rows"` (or the reason named), no refusal is `p["fix"] == ""`; the message text is printed for the handoff, not asserted empty.
- Rule: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Source: handoff-rule of run 20261216-170055-a662f7#fa6a0fc3e3

## L-302 — 2026-12-16 — [crew-qa] My E27/E28 searched the hook's state with json.dumps(default=str), whi
- What: [crew-qa] My E27/E28 searched the hook's state with json.dumps(default=str), which fails on a tuple key when another role's edit added one => rule: a test that only searches a state's words turns every key into text first (`as_text`).
- Why: `json.dumps(obj, default=str)` handles odd values but not tuple keys; builder-ui's edits of semlab/ui (predict.py, predict_jobs.py, model.py, model_jobs.py, 21:39-21:41) added one, E27 and E28 errored on the integrated tree and passed on a `git archive` copy of HEAD.
- How to apply: a test that only searches a hook state's words calls `as_text(obj)` (`tests/e2e/test_w_by_dataset.py`), which turns every key and value into text, then searches the text; assert structured fields directly where a field exists.
- Rule: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Source: handoff-rule of run 20261216-213833-e4fc9f#a3e723e4c0

## L-345 — 2026-12-17 — [crew-qa] My first B15 checks looked for a wafer's name in the Model result page
- What: [crew-qa] My first B15 checks looked for a wafer's name in the Model result page and in the Registry's drawn text. The parity legend folds at 1280x775, and the Registry draws a csv as "W06_LE.csv", not as its wafe [cut here: 1 of 401 characters] => rule: before asserting a name is "shown" in a place, print that place's collected words once and pick, per place, the form it draws (wafer label, csv file name or a structured field).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-070309-c32a82#75dec36a54

## L-346 — 2026-12-17 — [crew-qa] A byte-identical copy of a csv was my first Add folder case. That woul
- What: [crew-qa] A byte-identical copy of a csv was my first Add folder case. That would have left open whether a stale view came from content deduplication => rule: a csv a test adds as "new" differs in its bytes and in its identity cells from every csv already registered, unless the test is about duplicates.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-070309-c32a82#c77543c7d6

## L-347 — 2026-12-17 — [crew-qa] Clearing `app.tables` did not make the stale Features maps current, so
- What: [crew-qa] Clearing `app.tables` did not make the stale Features maps current, so my first guess at the cause (the prepared-table cache) was wrong => rule: in a request, state the steps tried and what each showed, not a guessed cause, unless a switch in the run proved it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-070309-c32a82#3d35258ea7

## L-354 — 2026-12-17 — [crew-qa] My last request said `app.tables.clear()` did not help. On the current
- What: [crew-qa] My last request said `app.tables.clear()` did not help. On the current tree, with the drop switched off, a clear followed by picking the data again shows the added csv, so my earlier observation does not reproduce => rule: a diagnosis step that goes into a request is rerun once alone, with the switch, before it is written as a fact.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080334-46ff76#c13038e024

## L-355 — 2026-12-17 — [crew-qa] `unittest.TextTestRunner(...).run(TestSuite([...]))` in a probe ran se
- What: [crew-qa] `unittest.TextTestRunner(...).run(TestSuite([...]))` in a probe ran setUpModule and tearDownModule again, which dropped the App the probe meant to use => rule: a probe that drives tests on one App calls `TestCase(name).run(result)` per test, with the module setup called once by hand.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080334-46ff76#8fb6418f77

## L-358 — 2026-12-17 — [crew-qa] In a window test, the second ROI drag after opening another csv did no
- What: [crew-qa] In a window test, the second ROI drag after opening another csv did nothing. Tk had taken the press, generated within its double-click time of the last one, as a <Double-Button-1>, which resets the view => rule: generated presses carry their own time stamps a second apart (`ev()` in test_w_place).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090139-91e9fa#d21f2f5b58

## L-360 — 2026-12-17 — [crew-qa] C2 asserted a sentence of the page words, and builder-ui's new proposa
- What: [crew-qa] C2 asserted a sentence of the page words, and builder-ui's new proposal line replaced it mid-run => rule: assert the structured field (`pin.flip_decided`, `flip_words`, the flip kept), and for page words assert only what must never be said.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090139-91e9fa#1f3b0f4daa

## L-366 — 2026-12-17 — [crew-qa] G1 passed alone and failed in module order: an earlier class (E, the b
- What: [crew-qa] G1 passed alone and failed in module order: an earlier class (E, the big site) left the Place page's channel on Internal, and the next csv's Internal image had no peaks => rule: a page setting a test relies on is set in the shared opener (`open_place` sets sumExternal), never inherited from a class that ran before; run a new class alone and after the whole module before trusting it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-103206-9cd139#171ab5310e

## L-367 — 2026-12-17 — [crew-qa] Layout lines passed in the suite and failed alone, because a Tk root m
- What: [crew-qa] Layout lines passed in the suite and failed alone, because a Tk root made by an earlier module left the process at 100 % (the application asks Windows for real pixels only when it is made firs [cut here: 2 of 402 characters] => rule: the e2e support asks for real pixels at its own import, and a layout test prints the scale it ran at; run any layout test once in the check's own process before marking it expectedFailure.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-103206-9cd139#5059a1e1cc

## L-368 — 2026-12-17 — [crew-qa] Sizing a 100 % window as 1280 x 775 / 1.25 did not give the owner's la
- What: [crew-qa] Sizing a 100 % window as 1280 x 775 / 1.25 did not give the owner's layout (status label 361 px against 354, two lines passed) => rule: a layout check at the owner's scale runs at the owner's scale, not at a scaled copy of its window.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-103206-9cd139#5cf3257d70

## L-372 — 2026-12-17 — [crew-qa] With the sketchpad's reader (Gaussian 1.0 px), the plain strip peak mi
- What: [crew-qa] With the sketchpad's reader (Gaussian 1.0 px), the plain strip peak missed the brief's 3 px bound on 2 of 2398 lines (max 3.27 px). A Gaussian of 2 px k [cut here: 85 of 485 characters] => rule: before fixing a test's reader to a bound the brief sets on a noisy fixture, measure its spread and its lean at a few settings in a scratch study, and put the chosen setting and its lean in the test's docstring and the hand-back.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-164846-6376a8#b5910e50aa

## L-373 — 2026-12-17 — [crew-qa] The brief said "one sign per kind", but the generator's +-15 % sigmas
- What: [crew-qa] The brief said "one sign per kind", but the generator's +-15 % sigmas draw a few lines nearly symmetric (3 of 1199 on LOT10_W02 against their kind's sign, |d| <= 0.14 px) => rule: a sign or ordering a fixture's truth is said to have is asserted on the lines drawn to have it (here, sides differing by 1.25x or more) plus a share on all of them, with the exceptions counted in the hand-back.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-164846-6376a8#9f135b5091

## L-375 — 2026-12-17 — [crew-qa] A test's absolute bound on a seeded fixture (all negative, a neighbour
- What: [crew-qa] A test's absolute bound on a seeded fixture (all negative, a neighbour over 0.5 of a median) failed on the new wafer's seed by a hair (+0.21 on a nearly symmetric line, 0.50) => rule: when a wafer is added to a per-wafer loop, run the old bounds on it first and loosen a bound only with the measured value and its cause in a comment.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-171906-abfe63#d596f26a67
