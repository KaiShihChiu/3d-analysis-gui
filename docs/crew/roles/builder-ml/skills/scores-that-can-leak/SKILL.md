---
name: lessons-builder-ml-scores-that-can-leak
description: Use when you write or judge a selection score, a CV scheme, a fold split, a level or a pruning margin, where the held-out unit decides what a number means, which is every run.
---

# scores-that-can-leak

A validation number is only worth what its held-out unit is worth. Features constant within a die or a wafer, a ranking that one small group decides, a standard error carried by offsets two models share and samples too small to score all make a number look right while it measures something else, and small fixtures hide every one of them.

## Do first

- Score selection by leaving out what the scheme holds out (wafers under LOWO, `_selection_units`); test it at 30,000 rows.
- Judge a selection by each true feature's rank, the inner error per k and a rerun without the smallest group.
- Two models on the same units: paired per-unit SE, and none from fewer than 10 units.

## Rules

### Score selection by leaving out the unit the outer scheme holds out and features are constant within, and test it at 30,000 rows

The selection score (and the alpha under `alpha_by="scheme"`) leaves out the same unit the outer scheme holds out: wafers under LOWO when the training rows hold 3 or more, else dies, else rows, with a fold note at each fallback. A feature constant within a unit looks predictive to any score that leaves out a smaller one, because the unit's other members vouch for it. Every new feature kind, score or scheme gets a case on the 30,000-row `scale_frame` or `wafers_frame`, where the leak shows.

Why: a leave-one-row-out score let 23 of 24 die-level noise features into every fold at 30,000 rows (LOWO R2 -1.45, 0.77 with dies held out). Under LOWO a die-out score let 6 wafer-constant noise features in (5.75 per fold, R2 -2.848); leaving wafers out gave 2.12 per fold and R2 0.604. At 400 rows the leak hid in noise.

Example: `semlab/ml/validate.py` `_selection_units` picks the units from `PreparedData.selection_groups` (die codes) and `selection_outer` (wafer codes under LOWO); `semlab/ml/select.py` `_scorer` uses `_GroupLoo` with 3 or more groups, else `_RowLoo`; `tests/ml/test_scale.py` `UnseenWaferScaleTest` and `tests/ml/test_unseen.py` `test_wafer_constant_noise_is_held_back` hold the contrast.

Lessons: L-26, L-76

### Judge a selection by each true feature's rank, the inner error per k and a rerun without the smallest group

Before reporting "auto chose N features", read where each true feature sits in the |r| ranking, the inner error at each k tried, and `k_ranked` / `pruned` per fold; then rerun with the smallest wafer or die left out and quote both results.

Why: on qa's per_wafer table (LOWO, auto) "3 features" rested on the |r| ranking placing SITE_AVG_CD 3rd. Without the one-die wafer LOT03-W01 it ranked 6th, auto kept 8 (5 noise, EDGE_LWR_L1 -0.30), and the folds holding out small wafers kept 5 or 8. That finding led to D-34's backward pruning.

Example: `select._auto_prefix` (the ranking and the k tried), the folds columns `k_ranked`, `pruned`, `inner_before`, `inner_after`, `FinalModel.prune_note`, and `validate._unstable_warnings` ("<f> is in the final model but was selected in c of n folds"); the per_wafer table is built by `tests/e2e/test_e_per_wafer.py` `project().table()` with TMP/TEMP set to the scratch folder.

Lessons: L-121

### Compare two models on the same held-out units by the standard error of their paired difference, from 10 units or more

A margin that decides between two feature sets scored on the same units uses the SE of the per-unit difference d_u = m_u(smaller) - m_u(lowest), weighted n_u / n, never the SE of one set's error. With fewer than 10 units no SE is read: the fixed floor alone is the margin.

Why: the unpaired SE over 8 wafers was 0.21 against an inner MSE of 0.69, carried by the wafer offsets both sets share, and pruning dropped the true GLR_BSW_L0 whose removal cost +0.10. The paired SE from 5 to 9 units still lost a true feature in 3 of 8 folds; from 10 or more, none.

Example: `semlab/ml/select.py` `_prune_backward`: margin = max(se, `prune_floor` x lowest) with `PRUNE_FLOOR` 0.02 and `PRUNE_MIN_UNITS` 10; per-unit errors from `unit_errors` / `drop_one_units` on `_GroupLoo` and `_RowLoo`; tests in `tests/ml/test_prune.py` (`[prune weak]`, `[prune wafer offsets]`).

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

- The handoff states what each score holds out and why no feature is constant within a smaller unit; a new score, scheme or feature kind has its 30,000-row case and the R2 there beside the small-frame number.
- A selection result is quoted with the true features' ranks and a rerun without the smallest group.
- 1, 2 and 3 dies were tried at both levels when counts matter.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
