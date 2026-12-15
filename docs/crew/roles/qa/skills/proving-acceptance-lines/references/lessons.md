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
