# Lessons behind lessons-builder-ml-numeric-cost-at-scale

## L-25 — 2026-12-14 — [crew-builder-ml] A microbenchmark of batched np.linalg.solve ran for minutes an
- What: [crew-builder-ml] A microbenchmark of batched np.linalg.solve ran for minutes and burned 2,400 CPU-seconds because OpenBLAS threads spin on tiny matrices while other agents load the CPU => rule: no np.linalg call per small matrix in a hot loop; batch the work in plain numpy and run probes under `timeout`.
- Why: on this 16-thread Windows box a 41x41 np.linalg.solve takes 1.08 ms threaded vs 0.01 ms with OPENBLAS_NUM_THREADS=1, and 49 batched 72.8 ms vs 0.30 ms (E-32); OpenBLAS threads spin and fight the other roles' processes, so a probe with no timeout runs for minutes
- How to apply: probes and tests that do many small solves set OPENBLAS_NUM_THREADS=1 (and OMP_NUM_THREADS, MKL_NUM_THREADS) before numpy is imported, use batched plain-numpy code (`semlab/ml/select.py` `_chol_solve_batched`), and run as `timeout <s> python ...`; pool workers need the same (E-34)
- Rule: Every probe or test that can start a process pool or heavy BLAS work has a main guard, sets OPENBLAS_NUM_THREADS=1 (and OMP/MKL) for small-matrix work and runs under `timeout`; no np.linalg call per small matrix in a hot loop
- Source: handoff-rule of run 20261214-210459-fb4d81#d53dc1509d

## L-37 — 2026-12-14 — [crew-builder-ml] DIE-level forward made 23,000 tiny eigh calls (5.5 s for 50 di
- What: [crew-builder-ml] DIE-level forward made 23,000 tiny eigh calls (5.5 s for 50 dies) because each candidate set got its own decomposition => rule: for few rows, carry the inverse kernel through the forward steps (rank-one updates), never a decomposition per candidate.
- Why: at DIE level there are only 50 rows, so each LAPACK call is tiny and its fixed cost dominates; one eigh per candidate set gave 23,000 calls and 5.5 s against a 1 s budget
- How to apply: for n <= 1500 rows `semlab/ml/select.py` `_KernelForward` keeps (XX' + aI)^-1 per alpha and updates it by Sherman-Morrison as features enter (no LAPACK), tested equal to the row score and RidgeCV; forward went 5.55 s -> 0.48 s, auto 0.86 s -> 0.34 s
- Rule: Never pay a decomposition or a BLAS call per candidate, fold or feature in a loop: carry rank-one updates or gather the small pieces into one batched matrix product
- Source: handoff-rule of run 20261214-213321-77949a#ad4bcbc899

## L-57 — 2026-12-14 — [crew-builder-ml] The exact RidgeCV alpha per subset was budgeted as if it came
- What: [crew-builder-ml] The exact RidgeCV alpha per subset was budgeted as if it came from Gram statistics; measured, it needs a row pass per alpha (4 s per fold for 793 subsets at 29,400 rows) => rule: before building against a budget, time one fold of the exact computation at full scale and report the gap first.
- Why: RidgeCV picks alpha by its exact leave-one-row-out error, which needs a pass over the 29,400 training rows per alpha, subset and fold; 793 subsets took 209.6 s (100.4 s over 8 workers) against a 10 s budget, found only after the whole feature was built (D-21 then gave the budget up and kept exactness)
- How to apply: before writing a feature with a contract budget, run one fold of the exact computation on the 30,000-row `scale_frame` in a scratch probe under `timeout`, multiply out to the full job, and send the gap to the main with the options before building; a faster but different rule (GCV, leave-die-out alpha) is a named option, never a silent change
- Rule: Before building against a budget, time one fold of the exact computation at full scale and report the gap before writing the rest
- Source: handoff-rule of run 20261214-215515-e40331#122dead154

## L-58 — 2026-12-14 — [crew-builder-ml] A one-feature ridge per fold cost 20 % of a fast 30,000-row ru
- What: [crew-builder-ml] A one-feature ridge per fold cost 20 % of a fast 30,000-row run because each of its dot products paid the BLAS thread wake-up => rule: gather small reductions into one matrix product (or plain numpy), never a loop of BLAS dots, in per-fold extras.
- Why: each small `np.dot` wakes the OpenBLAS thread team (about 1 ms on this 16-thread machine, E-32), so a loop of one-feature ridges per fold cost 20 % of a fast 30,000-row run for a side table
- How to apply: compute per-fold extras (best single feature, baselines) for all columns at once as one matrix product or with elementwise numpy sums (`semlab/ml/validate.py` `_ridge1`, `_best_single_col`); keep BLAS threads at 1 in pool workers (`BLAS_THREAD_VARS`)
- Rule: Never pay a decomposition or a BLAS call per candidate, fold or feature in a loop: carry rank-one updates or gather the small pieces into one batched matrix product
- Source: handoff-rule of run 20261214-215515-e40331#8cf2be5d71

## L-127 — 2026-12-15 — [crew-builder-ml] Pruning scored the k subsets per step with a fresh solve each,
- What: [crew-builder-ml] Pruning scored the k subsets per step with a fresh solve each, and the scale suite went from 160 s to past the 240 s limit (one test 286 s) => rule: a backward step scores all drop-one candidates from one inverse (downdate), and before handing back I time each test module of the suite against the check's limit.
- Why: pruning first scored the k drop-one subsets of each step with a fresh solve each; the builder-ml check went from 160 s past its 240 s limit, one test_scale test 286 s; with one inverse and one matmul `_RowLoo.drop_one_units` costs 0.16 s per step at k=24 (first version 0.69 s), and the check is at 179 s of 240 s (run 20261215-032233-ba2680)
- How to apply: score all drop-one candidates from one inverse, dropping j as beta - Minv[:, j] beta_j / Minv[j, j] (`drop_one_units` on both scorers, tested equal to `score_many_units` to 1e-9); before hand-back time each tests/ml module and quote the check's total against 240 s; a new slow test goes behind SEMLAB_SLOW
- Rule: A backward step scores all drop-one candidates from one inverse (downdate), and each test module of the suite is timed against the check limit before hand-back
- Source: handoff-rule of run 20261215-032233-ba2680#9a00f98ca2

## L-143 — 2026-12-15 — [crew-builder-ml] I timed one 30k fold before building but found the DIE-level c
- What: [crew-builder-ml] I timed one 30k fold before building but found the DIE-level cost (50 dies x 40: 0.47 s -> 6.95 s at first) only through the test => rule: time the few-rows x many-features case as well as 30k before building a selection change.
- Why: in W3-ml-nested-rank (D-36) the one-fold probe at 30,000 rows x 12 / x 40 said 0.48 / 0.66 s, well inside budget, but the nested ranking pays per-unit factors, and on the DIE run of 50 dies x 40 features (49 training rows, 13 alphas, a factor per row) auto went from 0.47 s to 6.95 s in the first build; only `test_levels.DieSelectionTest` showed it. After `_chol_rows` and the prefix factor it was 1.17 s, still over the 1 s budget, and contracts 2.2 moved to 2 s.
- How to apply: before building a selection or scoring change, time in a scratch probe (BLAS threads 1, `timeout`) both one 30,000-row fold of `scale_frame` and the few-rows x many-features case, the 50-die DIE run by 40 features of `test_levels.DieSelectionTest` (budget 2 s for the three schemes, contracts 2.2); quote both against their budgets in the handoff before writing the rest.
- Rule: Before building a selection change, time the few-rows x many-features case (the 50-die DIE run by 40 features) as well as one 30,000-row fold
- Source: handoff-rule of run 20261215-054924-6ae27a#ac42fb4bdd
