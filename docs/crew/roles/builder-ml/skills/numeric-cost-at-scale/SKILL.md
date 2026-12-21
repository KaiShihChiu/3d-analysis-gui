---
name: lessons-builder-ml-numeric-cost-at-scale
description: Use when you write a numeric or per-row loop, pick a linear-algebra call, add a timed test or plan against a time budget at the owner's scale (30,000 rows, the 50-die DIE run, the 420 s check), which is every run.
---

# numeric-cost-at-scale

On this 16-thread Windows machine a small linear-algebra call costs more in setup than in work: OpenBLAS wakes its thread team for every tiny solve or dot, LAPACK pays a fixed cost per decomposition, and numpy's per-row str casts hold the GIL for the whole column. All of it shows only at full scale (30,000 rows, a 119,000-row csv) or at few rows by many features. Timings lie the other way too: the builder-ml check took 255 s on a quiet machine and over 300 s under load in the same run, so a time read without its load says nothing about the change. The check's limit is `test_seconds=420` (`checks/builder-ml.py`).

## Do first

- Before building, time a 30,000-row fold and the 50-die DIE run by 40 features; after, each module against the 420 s check, CPU baseline beside each total.
- No solve, dot or str cast per candidate, fold, feature or row in a loop: batch, update, downdate, label per distinct value.
- Probes: BLAS threads 1, main guard, `timeout`; a test's budgets go last through `check_budgets`.

## Rules

### Time one fold at 30,000 rows and the few-rows by many-features case before building, and each test module against the check limit before hand-back

Measure one fold of the exact computation on `scale_frame` (30,000 rows) in a scratch probe, multiply out to the full job, and send the gap with the options to the main before writing the feature. For a selection or scoring change time the other end too: the 50-die DIE run by 40 features of `tests/ml/test_levels.py` `DieSelectionTest` (budgets auto 2 s, forward 1 s for the three schemes, contracts 2.2), where per-row or per-unit factors dominate. Before handing back, time each tests/ml module the change touched and quote the check's total against its limit (`test_seconds=420` in `checks/builder-ml.py`); a new slow test goes behind SEMLAB_SLOW. A faster approximate rule is a named option, never a silent change of an exact result (D-21).

Why: the every-combination table was budgeted as if RidgeCV's alpha came from Gram statistics; 793 subsets took 209.6 s against 10 s, found only after it was built. Pruning's first version took the check past its then 240 s limit (one test_scale test 286 s). In D-36 the 30,000-row fold probe said 0.48 / 0.66 s, inside budget, while the DIE run's auto went 0.47 s -> 6.95 s in the first build, found only by `DieSelectionTest`; it ended at 1.17 s and the budget moved from 1 s to 2 s.

Example: a scratch probe runs one LODO fold of `semlab/ml/combos.py` `run_combination_batch` on `tests/ml/frames.py` `scale_frame` under `timeout 300` and quotes "793 subsets x 24 folds = N s against 10 s"; the D-36 handoff's table quotes "DIE, 50 dies x 40, three schemes: auto 0.47 / 1.17 s"; W5-ml-tests quotes "Ran 196 tests in 254.708s" with its CPU baseline 24/19 %.

Lessons: L-57, L-127, L-143

### Never pay a decomposition or BLAS call per candidate, fold or feature in a loop: batch, carry updates or downdate

Stack the small problems and decompose them in one batched call, carry the inverse through forward steps with rank-one updates, score all drop-one candidates of a backward step from one inverse, or gather small reductions into one matrix product or elementwise numpy sums.

Why: DIE-level forward made 23,000 tiny eigh calls, 5.5 s for 50 dies; a one-feature ridge per fold cost 20 % of a fast 30,000-row run because each dot product woke the BLAS threads (a 41x41 solve: 1.08 ms threaded against 0.01 ms single-threaded). Pruning with a fresh solve per drop-one subset made one test 286 s; the downdate costs 0.16 s per step at k = 24.

Example: `semlab/ml/select.py` `_KernelForward` (n <= 1500) keeps (XX' + aI)^-1 per alpha with Sherman-Morrison updates (forward 5.55 s -> 0.48 s); `drop_one_units` on `_GroupLoo` and `_RowLoo` drops j as beta - Minv[:, j] beta_j / Minv[j, j], tested equal to `score_many_units` to 1e-9; `_chol_batched` / `_chol_solve_batched` solve stacks; `semlab/ml/combos.py` `_stack` runs one batched eigh per subset stack; `semlab/ml/validate.py` `_ridge1`, `_ridge1_groups` and `_best_single_col` score all single features at once.

Lessons: L-37, L-58

### Run numeric probes with BLAS threads at 1 and under timeout

A probe of many small matrices with a full OpenBLAS thread team spins on every call while other roles load the machine, and a stray probe beside the check makes the check fail its limit.

Why: a microbenchmark of batched np.linalg.solve ran for minutes and burned 2,400 CPU-seconds; in D-34 a timing probe of test_scale running beside the check pushed it past its then 240 s limit.

Example: the probe starts with `os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")` (and OMP, MKL) before `import numpy`, has a main guard, and runs as `timeout 120 .venv/Scripts/python.exe <scratch>/probe.py`; pool workers get the same from `semlab.runtime.BLAS_THREAD_VARS`. No probe runs while the check does.

Lessons: L-25

### Check a test's budgets together and last, and read every timing with its CPU baseline and load

Take one `quiet_baseline()` pair around all the timed calls of a test and check every budget with `tests/ml/_budgets.py` `check_budgets(self, [(seconds, budget, what), ...], baselines)` as the test's last statement, after every correctness assert: a "budget not shown" skip then hides neither an assert nor another budget's line. Quote every total with its CPU baseline. In a run beside another suite, run both and quote both results. When the check times out, time the changed tests' share in one process, the old build against the new, before cutting anything, and bring a SEMLAB_SLOW move or a new limit to main with those numbers.

Why: in W4-budgets-data-ml 4 tests checked a budget before their correctness asserts and 3 checked several budgets in a loop, so one skip hid the rest. A plot budget failed "on a quiet machine" (0.22 s against 0.20 s) at baseline CPU 22/25 % while the ml suite ran beside it, because one single-thread suite is about 6 % of 16 CPUs; `tests/_timing.py` now calls a machine loaded above `CPU_LOADED_PCT` = min(30, 8 + 200 / CPUs), 20.5 % here, or at a sleep lateness p95 over `SLEEP_LATE_LOADED_MS` (32 ms). In W5-ml-tests the check timed out at 300 s with every test passing (318.8 s at CPU 20 to 54 %), the rerun passed in 254.7 s, and the changed build timed in one process was 12.2 s against 11.8 s: load, not the change.

Example: `tests/ml/test_levels.py` `DieSelectionTest` takes `baselines = [quiet_baseline()]` before both timed loops, appends a second after, and ends on `check_budgets(self, [...auto 2.0, forward 1.0...], baselines)`; `tests/ml/test_labels.py` `PredictReportScaleTest` does the same for its 0.05 s `predict_report` budgets. The ml check's limit moved to `test_seconds=420` with the comment "255 s quiet, 319 s under load".

Lessons: L-221, L-222, L-255

### Make key labels once per distinct value and prove a GIL claim with a 1 ms sleeper thread

A per-row path (labels, joins, the `seen` column) works on integer codes: find the distinct values first, turn each into a string once, and join columns as code pairs with one string per distinct pair. A claim that a call no longer blocks the window is measured with a thread that sleeps 1 ms in a loop beside the call: quote its largest lateness before and after against the 15 ms Windows tick, beside the wall times.

Why: E-316's 164 ms `predict_report` on a 119,000-row csv was `_label_strings` casting WAFERID, XINDEX and YINDEX to str per row (31.8, 34.4, 35.4 ms, each one C call holding the GIL) and `_join` concatenating object arrays per row (9.0, 20.5 ms). With codes it took 24 ms (29 ms with long names), 65,355,986 compared values equal. Wall time did not show the GIL: the sleeper's largest lateness, 39.6 ms before and 14.9 ms after, did.

Example: `semlab/ml/validate.py` `_label_codes(s) -> (codes, labels)` (distinct values via `pd.factorize`, first-row order by `_first_order`), `_label_strings` as `labels[codes]`, `_join_codes` for the wafer and die keys, `group_labels` and `_where` on codes; `_join` stays only for `semlab/ml/curve.py`. `tests/ml/test_labels.py` compares 11 awkward columns with the per-row `_reference_labels` and times `one_csv_frame()` (119,000 rows) against 50 ms.

Lessons: L-237, L-238

### Hunt memory growth with the traced current per stage and the stack at the peak, group by bincount, and give a cache one budget for a loop over sites

Record the traced current memory at each stage and the stack at the traced maximum (a polling thread), at two sizes, before and after each fix: the first fix often moves the peak to another stage. Sum by group with `np.bincount(weights=...)` per column, never a one-hot matrix product, when positions and groups both grow with the sites. A cache cap in a loop over sites is one budget for the whole call; probe at 1, 30 and 90 sites.

Why: freeing the strips left the traced peak at 327 MB because the peak was in `jump_table`'s one-hot matrix, quadratic in the sites, and the per-stage "held now" number hid it (L-444); a one-hot product `onehot.T @ v` is positions x groups of floats and its sums are not bit-reproducible (L-445); a per-site cache capped at 400 MB per site grew without bound over 90 sites (L-463; all from their Whats).

Example: a probe that prints the traced current after each stage of a call at 30 and 90 sites, with the stack of the maximum, under `timeout`.

Lessons: L-444, L-445, L-463

### Before accepting a slower rebuild of an array op, try the same sums in cache-sized blocks

Split the op into blocks of a few positions (4 here) and compare the result with `np.array_equal` to the unblocked one.

Why: blocks of 4 positions made the search-region build 30 % faster with the same bits (L-464, from its What).

Example: the search-region build of `semlab/ml/refine.py`: time blocked against unblocked and assert equal arrays.

Lessons: L-464

## Before hand-back

- `python -I docs/crew/roles/builder-ml/skills/numeric-cost-at-scale/scripts/loop_linalg_scan.py --repo .` prints OK (a loop that must stay carries `# linalg-ok: <reason>`); the check runs it as a step.
- The handoff quotes every budgeted time at 30,000 rows and on the 50-die DIE run next to its budget, with the probe that came first, and the check's seconds against 420 s, each with its CPU baseline.
- Every new budget in tests/ml goes through `check_budgets` (or `check_budget`) after the test's correctness asserts.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/loop_linalg_scan.py`: the scan named in Before hand-back.
