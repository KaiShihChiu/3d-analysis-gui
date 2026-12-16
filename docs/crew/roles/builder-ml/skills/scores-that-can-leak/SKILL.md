---
name: lessons-builder-ml-scores-that-can-leak
description: Use when you write or judge a selection score, a CV scheme, a fold split, a level or a pruning margin, where the held-out unit decides what a number means, which is every run.
---

# scores-that-can-leak

A validation number is only worth what its held-out unit is worth. Features constant within a die or a wafer, a ranking that one small group decides, a step that picks the best of many subsets by the score it then reports, a standard error carried by offsets two models share and samples too small to score all make a number look right while it measures something else, and one fixture seed hides every one of them.

## Do first

- Selection leaves out what the scheme holds out (wafers under LOWO, `_selection_units`); test it at 30,000 rows.
- A step choosing by the inner error it reports tests one change at a time in a fixed order; paired SE, none under 10 units.
- After a selection change run tests/e2e `test_e_edge` and `test_e_per_wafer`; redraw noise over 20 to 40 seeds before saying chance.

## Rules

### Score selection by leaving out the unit the outer scheme holds out and features are constant within, and test it at 30,000 rows

The selection score (and the alpha under `alpha_by="scheme"`) leaves out the same unit the outer scheme holds out: wafers under LOWO when the training rows hold 3 or more, else dies, else rows, with a fold note at each fallback. A feature constant within a unit looks predictive to any score that leaves out a smaller one, because the unit's other members vouch for it. Every new feature kind, score or scheme gets a case on the 30,000-row `scale_frame` or `wafers_frame`, where the leak shows.

Why: a leave-one-row-out score let 23 of 24 die-level noise features into every fold at 30,000 rows (LOWO R2 -1.45, 0.77 with dies held out). Under LOWO a die-out score let 6 wafer-constant noise features in (5.75 per fold, R2 -2.848); leaving wafers out gave 2.12 per fold and R2 0.604. At 400 rows the leak hid in noise.

Example: `semlab/ml/validate.py` `_selection_units` picks the units from `PreparedData.selection_groups` (die codes) and `selection_outer` (wafer codes under LOWO); `semlab/ml/select.py` `_scorer` uses `_GroupLoo` with 3 or more groups, else `_RowLoo`, and `_nested` builds `_NestedGroups` or `_NestedRows` for the nested auto; `tests/ml/test_scale.py` `UnseenWaferScaleTest` and `tests/ml/test_unseen.py` `test_wafer_constant_noise_is_held_back` hold the contrast.

Lessons: L-26, L-76

### Let a step that chooses with the inner error it reports accept or refuse one change at a time in a fixed order, never take the best of many

When the inner error both chooses and is reported (k, a prune drop), walk the candidates in a fixed order and accept or refuse each one against the current choice and a margin: k goes up the grid from the smallest and a larger k wins only by more than max(paired SE, tolerance x current); a prune pass goes from the last of the chosen top k up, `keep` excepted, and repeats until a whole pass drops nothing (D-38). Never take the argmin over many candidates or compare against the grid's minimum; a search over subsets needs a held-out check it does not report.

Why: a greedy best-of-candidates prune on the honest nested score found noise subsets that fit the held-out units by chance (seed 0, fold 23: inner MSE 0.305 -> 0.101 with 16 noise features, fold RMSE 1.59). "Smallest k within one SE of the lowest" chose k = 1 in 5 of 50 folds of test_scale's die-offset case, because the lowest was a noisy k = 20 with a wide SE.

Example: `semlab/ml/select.py` `_auto_nested` (the k rule; info `k_errors`, `k_rule`) and `_prune_ranked` (`_PRUNE_REPEAT` True, info `passes`; a feature refused against unchanged sets is not tested again). The greedy `_prune_backward` is left only on the `nested_rank=False` path of D-34. Contracts 2.3 states both rules; a change to them is the main's decision.

Lessons: L-144, L-145

### Judge a selection result by each true feature's rank, the inner error per k, a rerun without the smallest group and noise redrawn over seeds

Before reporting "auto chose N features", read where each true feature sits in the |r| ranking, the inner error at each k tried (`k_errors`) and `k_ranked` / `pruned` per fold; rerun with the smallest wafer or die left out and quote both. Before calling one fold's result chance, redraw the fixture's noise over 20 to 40 seeds and count, for the old and the new code in one process, the folds that keep a zero feature and the folds that miss a true one.

Why: on qa's per_wafer table "3 features" rested on SITE_AVG_CD ranking 3rd; without the one-die wafer LOT03-W01 it ranked 6th and auto kept 8, which led to D-34. Later the fold E25 fails (holding out LOT01-W01) was chance, EDGE_RGH_L1 lowering the inner error 2.9 to 4.4 %, but 40 redraws showed one prune pass keeping a zero feature in 53 of 200 folds against 26 before D-36; the repeated pass (D-38) gave 19 of 200.

Example: the per_wafer fixture's TEM is truth.json's formula plus N(0, 0.30) on the modelling table's values, so a probe redraws it on `per_wafer(test).table.df` (`tests/ml/test_nested.py`, the table under D-45) without rebuilding the fixture; `tests/ml/test_nested.py` `RepeatPassTest` (`[e25 seeds]`, `E25_SEEDS` = 10) keeps a short form, and `select._PRUNE_REPEAT = False` or `SelectionConfig(nested_rank=False)` gives the old code. `validate._unstable_warnings` names a final feature fewer than half the folds selected. Under 10 units a fold may still keep one zero feature by chance (contracts 2.3, "What a fold may still keep"); the fold table shows it and no rule is tuned to remove it.

Lessons: L-121, L-166

### After a selection change run the tests/e2e files that cover it and assert in tests/ml what the acceptance line asserts

A change to selection, pruning or the k rule is not done until `.venv` `python -m unittest tests.e2e.test_e_edge tests.e2e.test_e_per_wafer` has run and its result is in the handoff. When a tests/ml test stands for an acceptance line, it asserts the same statement (no fold holds a feature the truth calls zero), not a weaker one (each fold holds the true three), and names the line.

Why: after D-36 the handoff showed per_wafer fold sizes [4, 3, 3, 3, 3] without LOT03-W01 while `test_nested.PerWaferTest` asserted only that each fold held the true three; E25 (`tests/e2e/test_e_edge.py` `AutoPruneTest`) asserts no zero feature in any fold, and the red E25 reached the main.

Example: W3-ml-e25-fold ran `tests.e2e.test_e_edge` ("Ran 10 tests / FAILED (failures=1)", E25 only, expected until D-38 reworded it) and `tests.e2e.test_e_per_wafer` ("Ran 20 tests / OK") and quoted both under `## checks`.

Lessons: L-165

### Compare two models on the same held-out units by the standard error of their paired difference, from 10 units or more

A margin that decides between two feature sets scored on the same units uses the SE of the per-unit difference d_u = m_u(smaller) - m_u(lowest), weighted n_u / n, never the SE of one set's error. With fewer than 10 units no SE is read: the fixed floor alone is the margin.

Why: the unpaired SE over 8 wafers was 0.21 against an inner MSE of 0.69, carried by the wafer offsets both sets share, and pruning dropped the true GLR_BSW_L0 whose removal cost +0.10. The paired SE from 5 to 9 units still lost a true feature in 3 of 8 folds; from 10 or more, none.

Example: `semlab/ml/select.py` `_paired_se` and `_prune_ranked`: margin = max(se, `prune_floor` x lowest) with `PRUNE_FLOOR` 0.02 and `PRUNE_MIN_UNITS` 10; `validate.ReferenceCheck.se_diff_mse` is NaN under `REFERENCE_MIN_GROUPS` (10); tests in `tests/ml/test_prune.py` (`[prune weak]`, `[prune wafer offsets]`).

Lessons: L-126

### Expect near-duplicates of a true column in ranking tests; only pruned methods exclude them

The wide fixtures carry near-copies of the true columns on purpose. A plain |r| ranking and method `none` keep them; assert the true columns plus their known copies in the top k, and assert exclusion only for `auto` and `forward`.

Why: a test expected the two true columns at the top of the |r| ranking, but a 0.99 near-duplicate ranked with them; the test, not the code, was wrong.

Example: `tests/ml/frames.py` `wide_frame` (400 x 30, two sites per die) holds the copies; a ranking test asserts `true <= set(top_k + known_copies)` for `none`, and exclusion of the copies only for `auto` / `forward`.

Lessons: L-1

### Check group and die counts before anything a tiny sample makes degenerate

With one or two dies every die-level feature is constant and every fold is tiny, so later checks fire with a wrong cause. Validate counts first and say what is missing.

Why: one die at DIE level answered "every feature constant" instead of "too few groups", sending the user to their features instead of to their TEM dies.

Example: `semlab/ml/validate.py` raises the "at least 2" MlError at both levels and "needs at least 3 dies with TEM; this data has 2" for a DIE run before the feature checks; 3 to 7 dies warn "N dies: N points; this score means little."

Lessons: L-38

## Before hand-back

- The handoff states what each score holds out; a new score, scheme or feature kind has its 30,000-row case and the R2 there beside the small-frame number.
- A selection change: tests/e2e `test_e_edge` and `test_e_per_wafer` run and quoted; the true features' ranks, a rerun without the smallest group and, for a fold called chance, the seed rates old against new.
- 1, 2 and 3 dies were tried at both levels when counts matter.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
