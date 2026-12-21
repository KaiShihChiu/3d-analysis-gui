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

## L-221 — 2026-12-15 — [crew-builder-ml] Moving the ml budgets meant reordering 4 tests, whose budget a
- What: [crew-builder-ml] Moving the ml budgets meant reordering 4 tests, whose budget assert stood before their correctness asserts, and 3 tests checked several budgets in a loop => rule: a test with several budgets takes one baseline pair around all of them and checks them together, last (`check_budgets`), so one skip neither hides a correctness assert nor the other budgets' lines.
- Why: in W4-budgets-data-ml 4 tests of tests/ml checked a budget before their correctness asserts, so a "budget not shown" skip on a loaded machine would have hidden them, and 3 tests checked several budgets in a loop, so the first skip hid the other budgets' lines; a baseline pair per call had made builder-plot's timing tests 8x slower. One pair per test cost the suite about 8 s (222.8 -> 225.5..230.5 s).
- How to apply: in tests/ml take one `quiet_baseline()` pair around all timed calls of a test and call `tests/ml/_budgets.py` `check_budgets(self, [(seconds, budget, what), ...], baselines)` as its last statement, after every correctness assert, as `test_levels.DieSelectionTest` and `test_labels.PredictReportScaleTest` do.
- Rule: A test with several budgets takes one baseline pair around all of them and checks them together, last (`check_budgets`), so one skip neither hides a correctness assert nor the other budgets' lines
- Source: handoff-rule of run 20261215-145022-851e12#664fbe7858

## L-222 — 2026-12-15 — [crew-builder-ml] A plot budget failed "on a quiet machine" while my suite ran b
- What: [crew-builder-ml] A plot budget failed "on a quiet machine" while my suite ran beside it at 22-25 % machine CPU on 16 threads => rule: a paired-load run reports the other suite's result too, and a machine-wide CPU threshold is not evidence of quiet on a many-core machine.
- Why: while the ml suite ran beside it, tests/plot `TimingLargeFactorTest.test_oval_path_margin` failed "on a quiet machine" at 0.22 s against 0.20 s with baseline CPU 22/25 %: one single-thread suite is about 6 % of 16 logical CPUs, under the fixed 30 % threshold of the time. tests/_timing.py now sets `CPU_LOADED_PCT` = min(30, 8 + 200 / CPUs), 20.5 % on this machine.
- How to apply: in a run beside another suite, run both and quote both results with their CPU baselines; do not take a machine CPU share under `CPU_LOADED_PCT` as quiet without the sleep lateness (`SLEEP_LATE_LOADED_MS`); a threshold that misreads load goes to main as a request with the failing line.
- Rule: Read a timing with its load: quote the CPU baseline beside each total and the other suite's result in a paired run, and on a check timeout time the changed tests' share in one process, old build against new, before cutting anything
- Source: handoff-rule of run 20261215-145022-851e12#df1ad23df2

## L-237 — 2026-12-15 — [crew-builder-ml] E-316's 90 ms was a numpy int-to-str cast of every row (35 ms
- What: [crew-builder-ml] E-316's 90 ms was a numpy int-to-str cast of every row (35 ms per column, one C call holding the GIL), repeated over 4 key columns and then joined per row => rule: key labels are made once per distinct value (codes + distinct labels) and joined as code pairs, never a str per row.
- Why: E-316: `predict_report` took 164 ms on a 119,000-row csv; `_label_strings` cast WAFERID, XINDEX and YINDEX to str per row (31.8, 34.4, 35.4 ms, each one C call holding the GIL) and `_join` concatenated object arrays per row (9.0 and 20.5 ms). With codes and distinct labels it took 24 ms (29 ms with long names), 65,355,986 compared values equal.
- How to apply: make key labels with `semlab/ml/validate.py` `_label_codes` (codes + distinct labels in first-row order, `_first_order`) and join columns with `_join_codes` (one string per distinct code pair); work on codes, not strings, in a per-row path such as `_where`; `tests/ml/test_labels.py` compares with the per-row `_reference_labels` and holds a 50 ms budget at 119k rows.
- Rule: Make key labels once per distinct value (codes + distinct labels) and join them as code pairs, never a str per row
- Source: handoff-rule of run 20261215-172818-716054#e23d3e1da1

## L-238 — 2026-12-15 — [crew-builder-ml] Freeing the GIL showed only in a sleeper thread's lateness (39
- What: [crew-builder-ml] Freeing the GIL showed only in a sleeper thread's lateness (39.6 -> 14.9 ms, the 15 ms tick), not in wall time alone => rule: a GIL claim is measured with a 1 ms sleeper thread beside the call, against the timer tick.
- Why: the wall time of `predict_report` (164 -> 24 ms) did not show whether the window's thread could run beside it; a thread sleeping 1 ms in a loop during 7 calls was at most 39.6 ms late before and 14.9 ms after, under the 15 ms Windows tick, which is what showed no call held the GIL past a tick.
- How to apply: to claim a call no longer holds the GIL, run a 1 ms sleeper thread beside it, record its largest (and p95) lateness before and after the change and compare it with the 15 ms tick; quote both beside the wall times.
- Rule: Measure a GIL claim with a 1 ms sleeper thread beside the call, against the 15 ms timer tick, not by wall time alone
- Source: handoff-rule of run 20261215-172818-716054#5c9d89687b

## L-255 — 2026-12-15 — [crew-builder-ml] The first check run timed out at 300 s with all tests passing
- What: [crew-builder-ml] The first check run timed out at 300 s with all tests passing (318.8 s under 20 to 54 % CPU load). The rerun passed at 255 s => rule: when the check times out, time the changed tests' share in one process (old against new build) before cutting anything, and quote the CPU baseline beside each total.
- Why: the first check of W5-ml-tests failed "did not finish in 300 s" with every test passing (a discover run 318.8 s at CPU baselines 20 to 54 %); the rerun passed in 254.7 s at 24/19 %. Timed in one process, the changed build was 12.2 s against 11.8 s for the old, so load made the spread, not the change. The limit is now `test_seconds=420` (checks/builder-ml.py).
- How to apply: when the check times out, time the changed tests' share in one process, the old build against the new, and quote every total with its CPU baseline; bring a SEMLAB_SLOW move or a new limit to main with those numbers instead of cutting tests first.
- Rule: Read a timing with its load: quote the CPU baseline beside each total and the other suite's result in a paired run, and on a check timeout time the changed tests' share in one process, old build against new, before cutting anything
- Source: handoff-rule of run 20261215-194449-cc8c80#63f219d108

## L-444 — 2026-12-19 — [crew-builder-ml] The first fix (strips freed) left the traced peak at 327 MB be
- What: [crew-builder-ml] The first fix (strips freed) left the traced peak at 327 MB because the peak was in another stage (`jump_table`'s one-hot matrix, quadratic in the sites), and the per-stage "held now" number [cut here: 15 of 415 characters] => rule: for a growth hunt, record the traced current at each stage and the stack at the traced maximum (polling thread), and look at the peak's place at both sizes before and after each fix.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-011212-7fae18#446de863ea

## L-445 — 2026-12-19 — [crew-builder-ml] A one-hot matrix times a value matrix (`onehot.T @ v`) is posi
- What: [crew-builder-ml] A one-hot matrix times a value matrix (`onehot.T @ v`) is positions x groups of floats: it grows with the square of the sites and its sums are not bit-reproducible => rule: group sums by `np.bincount(weights=...)` per column, never a one-hot product, when positions and groups both grow with the sites.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-011212-7fae18#25a24a5841

## L-463 — 2026-12-21 — [crew-builder-ml] A per-site cache that was fine for one site (a 400 MB cap per
- What: [crew-builder-ml] A per-site cache that was fine for one site (a 400 MB cap per site) grew without bound over 90 sites => rule: a cache cap in a loop over sites is one budget for the whole call, and a probe at 1, 30 and 90 sites shows a peak that grows.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-005639-093b6d#fa9806f5fc

## L-464 — 2026-12-21 — [crew-builder-ml] Splitting an array op into blocks of 4 positions (cache-sized)
- What: [crew-builder-ml] Splitting an array op into blocks of 4 positions (cache-sized) made the search-region build 30 % faster with the same bits => rule: before accepting a slower rebuild, try the same sums in cache-sized blocks and compare np.array_equal.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-005639-093b6d#6a225ad593
