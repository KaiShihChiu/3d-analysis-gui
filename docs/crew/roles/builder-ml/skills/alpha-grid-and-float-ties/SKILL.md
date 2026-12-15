---
name: lessons-builder-ml-alpha-grid-and-float-ties
description: Use when you choose, compare or report a ridge alpha, or test a number computed from sums or reached by two numeric routes against a threshold, a tie or another route.
---

# alpha-grid-and-float-ties

Two exact routes to the same number differ in the last bits, a variance taken as a difference of sums is never exactly 0, and an alpha at the end of its grid looks like any other choice. Each of these has made a result say something false here: an R2 of -7e11, a model "below" itself, a grid end nobody noticed.

## Do first

- Compare floats with a relative tolerance: `_SST_REL_TOL` 1e-12 for sums, `_first_min` (1e-10) for an alpha argmin, `(1 - 1e-9)` for "not below".
- Routes that must agree share one helper (`validate._first_min`), never two argmins.
- A one-alpha RidgeCV gets a list: `RidgeCV(alphas=[a])`.
- An alpha at a grid end gets its trend (`_alpha_edge`); a wider grid "may" fit better, with the numbers that tested it.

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

## Before hand-back

- Grep the diff for `> 0`, `== 0`, `np.argmin` and `RidgeCV(alphas=(`: each new one on a float from sums or a shared choice gets a tolerance, `_first_min` or a list.
- A new alpha rule or grid is run on main's D-30 case (`tests/ml/test_scale.py` `UnseenWaferScaleTest.test_alpha_by_scheme_against_rows_30000`) and the handoff quotes its ends and trends.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
