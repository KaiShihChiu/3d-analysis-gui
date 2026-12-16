---
name: lessons-builder-ml-alpha-grid-and-float-ties
description: Use when you choose or report a ridge alpha, test a number from sums against a threshold or tie, or compare two routes to one number or one table, which is every run.
---

# alpha-grid-and-float-ties

Two exact routes to the same number differ in the last bits, a variance taken as a difference of sums is never exactly 0, an alpha at the end of its grid looks like any other choice, and two routes to one table that differ in a second, unnoticed step make a model number look like a rule difference. Each of these has made a result say something false here: an R2 of -7e11, a model "below" itself, a grid end nobody noticed, an R2 of -0.16 that was only a sort order.

## Do first

- Floats against a relative tolerance: `_SST_REL_TOL` for sums, `_first_min` for a shared alpha argmin, `(1 - 1e-9)` for "not below".
- One-alpha RidgeCV gets a list; a grid-end alpha gets its trend and a "may".
- Two routes to one table: same helpers but the step under test, max |difference| = 0 before any R2.

## Rules

### Compare floating results with a relative tolerance, never exactly

Test a quantity computed as a difference of sums against a tolerance relative to the raw sum it came from, and give NaN (with a warning that counts the cases) below it. When two routes must pick the same alpha, both call one argmin helper that takes the first value within a tie tolerance of the lowest; when one model reached by two routes is compared with itself, the comparison has a relative margin.

Why: in the bootstrap CI a resample that drew a one-die wafer 3 times at DIE level had sst = 1.6e-16 of syy, `sst > 0` let it through and r2_lo became -7.08e11. The batched group-out fit and the one-feature bincount ridge picked different alphas where the error curve was flat at the grid end, so a model equal to its baseline showed as "below" it.

Example: `semlab/ml/validate.py` `_bootstrap_ci` sets R2 to NaN where sst < `_SST_REL_TOL` (1e-12) x syy (r2_lo -1.216, 4 % of resamples left out and named in a warning); `_first_min` takes the first alpha within `_ALPHA_TIE` = 1e-10 of the lowest error for `_fit_steps`, `_ridge1_groups` and the combination table; `_baselines` warns only when not `rmse < base * (1 - 1e-9)`.

Lessons: L-77, L-83

### Give a one-alpha RidgeCV its grid as a list

When an alpha has been chosen elsewhere (the group-out error under `alpha_by="scheme"`) and RidgeCV only fits it, pass the grid as a one-element list, not a tuple.

Why: sklearn's RidgeCV writes into its alphas grid, and `RidgeCV(alphas=(a,))` raised inside sklearn the first time D-30 fitted the group-out alpha alone.

Example: `semlab/ml/validate.py` `_fit_steps`: `alphas = [alphas[_first_min(mse)]]  # a list: sklearn writes into a one-alpha grid`, then `RidgeCV(alphas=alphas).fit(Xs, y)`.

Lessons: L-84

### Report an alpha at a grid end with its inner-error trend, and say may about a wider grid with the numbers that tested it

When the chosen alpha is the lowest or highest value of a grid of 3 or more, say so per fold and for the final model, with the inner error's trend toward that end ("flat": alpha does not matter there; "falling": the search stopped while the error still fell). A warning that a wider grid could help says "may", and a handoff that tried one quotes its numbers.

Why: in main's D-30 case (30,000 rows, LOWO, selection none) the alpha sat at the top of the grid in 3 of 8 folds and read as an ordinary choice. The Wide grid (1e-5..1e5) resolved those folds but validated worse: R2 0.5616 -> 0.5325, per-wafer mean RMSE 1.158 -> 1.227. "Try Wide" would have been wrong advice.

Example: `semlab/ml/validate.py` `_alpha_edge` ("flat" within `ALPHA_FLAT` = 1e-3 relative MSE of the next value inwards), the folds columns `alpha_end` / `alpha_trend`, `_edge_warnings`, and `FinalModel.alpha_note`, which `formula()` writes under the alpha line. Under `alpha_by="rows"` the end errors come from `select.row_mse_alphas`, only when the alpha is at an end.

Lessons: L-86

### Build two routes to one table with the same helpers but the step under test, and check max |difference| = 0 before any model number

A probe that compares two routes (the old wafer rule against D-45, a before tree against an after tree) builds both tables through the same helpers for every step except the one under test. Before it reads R2, RMSE or a selection, it asserts the same rows, columns and row order, the same NaN pattern, and max |difference| = 0 over the target and every feature; a non-zero difference is a second change to find, not a result.

Why: in W5-ml-tests the first probe stored the TEM with `sorted()` structure names (T1, T10, T2 ...), which misaligned ORD, and the old-rule table gave R2 -0.16 against 0.994, which read as a difference of the wafer rules. Built through the same helper in ORD order, both tables had 336 rows, max |difference| 0.0 and R2 0.9942.

Example: the W5-ml-tests probe built the per_wafer table the old way (`synth.by_ids`, `tem_values`) and the D-45 way (`tests.data.synth.on_collection`, then `Workspace.tem_for`), both in one process; the E-316 change compared `_label_strings`, `group_labels`, `predict_report` and `prepare_xy` on a before and an after copy of semlab with only validate.py differing, 65,355,986 values, 0 different, and a planted difference found.

Lessons: L-254

## Before hand-back

- Grep the diff for `> 0`, `== 0`, `np.argmin` and `RidgeCV(alphas=(`: each new one on a float from sums or a shared choice gets a tolerance, `_first_min` or a list.
- A new alpha rule or grid is run on main's D-30 case (`tests/ml/test_scale.py` `UnseenWaferScaleTest.test_alpha_by_scheme_against_rows_30000`) and the handoff quotes its ends and trends.
- A comparison of two routes quotes its max |difference| and row count before any model number.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
