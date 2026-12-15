---
name: lessons-builder-ml-numeric-cost-at-scale
description: Use when you write a numeric loop, pick a linear-algebra call, add a test or plan against a time budget at the owner's scale (30,000 rows, the 50-die DIE run, the 300 s check), which is every run.
---

# numeric-cost-at-scale

On this 16-thread Windows machine a small linear-algebra call costs more in setup than in work: OpenBLAS wakes its thread team for every tiny solve or dot, and LAPACK pays a fixed cost per decomposition. Exact methods can also need a pass over all rows per alpha or per candidate. Both show only at full scale, or at few rows by many features where a per-row or per-unit factor multiplies, and the builder-ml check already spends about 214 s of its 300 s limit.

## Do first

- Before building, time one 30,000-row fold and the 50-die DIE run by 40 features; after, each tests/ml module against the 300 s check.
- No solve, decomposition or dot per candidate, fold or feature in a loop: batch, rank-one update or downdate.
- Probes: BLAS threads 1 before numpy loads, a main guard, `timeout`.

## Rules

### Time one fold at 30,000 rows and the few-rows by many-features case before building, and each test module against the check limit before hand-back

Measure one fold of the exact computation on `scale_frame` (30,000 rows) in a scratch probe, multiply out to the full job, and send the gap with the options to the main before writing the feature. For a selection or scoring change time the other end too: the 50-die DIE run by 40 features of `tests/ml/test_levels.py` `DieSelectionTest` (budget 2 s for the three schemes, contracts 2.2), where per-row or per-unit factors dominate. Before handing back, time each tests/ml module the change touched and quote the check's total against its limit (`test_seconds=300` in `checks/builder-ml.py`); a new slow test goes behind SEMLAB_SLOW. A faster approximate rule is a named option, never a silent change of an exact result (D-21).

Why: the every-combination table was budgeted as if RidgeCV's alpha came from Gram statistics; 793 subsets took 209.6 s against 10 s, found only after it was built. Pruning's first version took the check past its then 240 s limit (one test_scale test 286 s). In D-36 the 30,000-row fold probe said 0.48 / 0.66 s, inside budget, while the DIE run's auto went 0.47 s -> 6.95 s in the first build, found only by `DieSelectionTest`; it ended at 1.17 s and the budget moved from 1 s to 2 s.

Example: a scratch probe runs one LODO fold of `semlab/ml/combos.py` `run_combination_batch` on `tests/ml/frames.py` `scale_frame` under `timeout 300` and quotes "793 subsets x 24 folds = N s against 10 s"; the D-36 handoff's table quotes "one LODO fold, 30k x 12 / x 40" and "DIE, 50 dies x 40, three schemes (budget 1 s): auto 0.47 / 1.17 s"; W3-ml-e25-fold quotes "193 tests in 214.0 s (limit 300)".

Lessons: L-57, L-127, L-143

### Never pay a decomposition or BLAS call per candidate, fold or feature in a loop: batch, carry updates or downdate

Stack the small problems and decompose them in one batched call, carry the inverse through forward steps with rank-one updates, score all drop-one candidates of a backward step from one inverse, or gather small reductions into one matrix product or elementwise numpy sums.

Why: DIE-level forward made 23,000 tiny eigh calls, 5.5 s for 50 dies; a one-feature ridge per fold cost 20 % of a fast 30,000-row run because each dot product woke the BLAS threads (a 41x41 solve: 1.08 ms threaded against 0.01 ms single-threaded). Pruning with a fresh solve per drop-one subset made one test 286 s; the downdate costs 0.16 s per step at k = 24.

Example: `semlab/ml/select.py` `_KernelForward` (n <= 1500) keeps (XX' + aI)^-1 per alpha with Sherman-Morrison updates (forward 5.55 s -> 0.48 s); `drop_one_units` on `_GroupLoo` and `_RowLoo` drops j as beta - Minv[:, j] beta_j / Minv[j, j], tested equal to `score_many_units` to 1e-9; `_chol_batched` / `_chol_solve_batched` solve stacks; `semlab/ml/combos.py` `_stack` runs one batched eigh per subset stack; `semlab/ml/validate.py` `_ridge1`, `_ridge1_groups` and `_best_single_col` score all single features at once.

Lessons: L-37, L-58

### Run numeric probes with BLAS threads at 1 and under timeout

A probe of many small matrices with a full OpenBLAS thread team spins on every call while other roles load the machine, and a stray probe beside the check makes the check fail its limit.

Why: a microbenchmark of batched np.linalg.solve ran for minutes and burned 2,400 CPU-seconds; in D-34 a timing probe of test_scale running beside the check pushed it past 240 s.

Example: the probe starts with `os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")` (and OMP, MKL) before `import numpy`, has a main guard, and runs as `timeout 120 .venv/Scripts/python.exe <scratch>/probe.py`; pool workers get the same from `semlab.runtime.BLAS_THREAD_VARS`. No probe runs while the check does.

Lessons: L-25

## Before hand-back

- `python -I docs/crew/roles/builder-ml/skills/numeric-cost-at-scale/scripts/loop_linalg_scan.py --repo .` prints OK (a loop that must stay carries `# linalg-ok: <reason>`); the check runs it as a step.
- The handoff quotes every budgeted time at 30,000 rows and on the 50-die DIE run next to its budget, with the probe that came first, and the check's seconds against 300 s.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/loop_linalg_scan.py`: the scan named in Before hand-back.
