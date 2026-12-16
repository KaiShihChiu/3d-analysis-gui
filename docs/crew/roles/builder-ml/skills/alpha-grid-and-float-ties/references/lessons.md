# Lessons behind lessons-builder-ml-alpha-grid-and-float-ties

## L-77 — 2026-12-15 — [crew-builder-ml] The bootstrap tested `sst > 0` on syy - sy^2/N, and a one-die
- What: [crew-builder-ml] The bootstrap tested `sst > 0` on syy - sy^2/N, and a one-die wafer drawn 3 times gave sst = 1.6e-16 of syy and r2_lo = -7e11 => rule: a variance computed from sums is compared against a relative tolerance (1e-12 of the raw sum of squares), never against 0.
- Why: in the bootstrap CI a resample that drew a one-die wafer 3 times at DIE level had sst = 1.6e-16 of syy; `sst > 0` let it through and r2_lo became -7.08e11; with the relative test r2_lo is -1.216 and the 4 % of resamples left out are named in a warning (run 20261215-000042-0d16b9)
- How to apply: compare a variance computed from sums against `_SST_REL_TOL` (1e-12) times the raw sum of squares, as `semlab/ml/validate.py` `_bootstrap_ci` does; give NaN below it and warn with the share left out; never test a difference of sums with `> 0` or `== 0`
- Rule: Compare floating results with a tolerance, never exactly: a variance from sums against 1e-12 of the raw sum of squares, an argmin shared by two routes as the first within 1e-10 of the lowest, an is-not-below of one model by two routes with a relative margin
- Source: handoff-rule of run 20261215-000042-0d16b9#0caaf0d023

## L-83 — 2026-12-15 — [crew-builder-ml] The group-out alpha from two exact routes (the batched fit and
- What: [crew-builder-ml] The group-out alpha from two exact routes (the batched fit and the one-feature bincount ridge) picked different alphas where the error curve was flat at the grid's end, and a model equal t [cut here: 35 of 435 characters] => rule: an argmin shared by two numeric routes uses a tie tolerance (first within 1e-10 of the lowest), and an "is not below" comparison of the same model by two routes uses a relative margin.
- Why: the batched group-out fit and the one-feature bincount ridge (`_ridge1_groups`) picked different alphas where the error curve was flat at the grid's end, and a model equal to its baseline showed as "below" it (run 20261215-001948-e6d384)
- How to apply: routes that must agree share one argmin helper, `semlab/ml/validate.py` `_first_min` (the first alpha within `_ALPHA_TIE` = 1e-10 of the lowest error); an "is not below" warning tests `rmse < base * (1 - 1e-9)` (validate.py `_baselines`)
- Rule: Compare floating results with a tolerance, never exactly: a variance from sums against 1e-12 of the raw sum of squares, an argmin shared by two routes as the first within 1e-10 of the lowest, an is-not-below of one model by two routes with a relative margin
- Source: handoff-rule of run 20261215-001948-e6d384#623ba7b00e

## L-84 — 2026-12-15 — [crew-builder-ml] `RidgeCV(alphas=(a,))` raised inside sklearn because it writes
- What: [crew-builder-ml] `RidgeCV(alphas=(a,))` raised inside sklearn because it writes into a one-alpha grid => rule: a one-alpha RidgeCV gets its grid as a list.
- Why: sklearn's RidgeCV writes into its alphas grid, so `RidgeCV(alphas=(a,))` with a one-element tuple raised inside sklearn when D-30 fitted the group-out alpha alone (run 20261215-001948-e6d384)
- How to apply: pass a one-alpha grid as a list, as `semlab/ml/validate.py` `_fit_steps` does: `alphas = [alphas[_first_min(mse)]]  # a list: sklearn writes into a one-alpha grid`
- Rule: A one-alpha RidgeCV gets its grid as a list, because sklearn writes into the grid
- Source: handoff-rule of run 20261215-001948-e6d384#c7875a6060

## L-86 — 2026-12-15 — [crew-builder-ml] An end of the alpha grid read as an ordinary choice. A wider g
- What: [crew-builder-ml] An end of the alpha grid read as an ordinary choice. A wider grid resolved the 3 upper-end folds but validated worse (R2 0.562 -> 0.533) => rule: a grid end gets a note with the inner error's trend there; a warning about a wider grid says "may", and the numbers that tested it are quoted.
- Why: in main's D-30 case (30,000 rows, LOWO, selection none) the chosen alpha sat at the top of the grid in 3 of 8 folds and read as an ordinary choice; the Wide grid (1e-5..1e5) resolved those folds but validated worse, R2 0.5616 -> 0.5325, per-wafer mean RMSE 1.158 -> 1.227 (run 20261215-004942-42034f)
- How to apply: `semlab/ml/validate.py` `_alpha_edge` marks an end of a grid of 3 or more values and its trend ("flat" within `ALPHA_FLAT` = 1e-3 relative MSE of the next value inwards, else "falling"); the fold note, `_edge_warnings` and `FinalModel.alpha_note` say a wider grid "may fit better", and the handoff quotes the numbers of the wider grid that was tried
- Rule: An alpha at an end of its grid gets a note with the inner error trend there; a warning about a wider grid says may and quotes the numbers that tested it
- Source: handoff-rule of run 20261215-004942-42034f#36118b8947

## L-254 — 2026-12-15 — [crew-builder-ml] My first probe stored the TEM with `sorted()` structure names,
- What: [crew-builder-ml] My first probe stored the TEM with `sorted()` structure names and the old-rule table gave R2 -0.16 against 0.994, which looked like a rule difference; the cause was ORD order => rule: when comparing two routes to one table, build both with the same helper for every step except the one under test, and check max |difference| = 0 before reading any model number.
- Why: in W5-ml-tests the probe built the per_wafer table under the old wafer rule and under D-45; with `sorted()` structure names (T1, T10, T2 ...) ORD was misaligned and the old table gave R2 -0.16 against 0.994. Built through the same helper (`synth.on_collection`, ORD order) both tables had 336 rows, max |difference| 0.0, the same NaN pattern and R2 0.9942.
- How to apply: in a probe that compares two routes to one table (old rule against new, before tree against after), build both with the same helpers except the step under test, and assert the same rows, columns, row order and NaN pattern and max |difference| = 0 over the target and every feature before reading R2, RMSE or a selection.
- Rule: When comparing two routes to one table, build both with the same helper for every step except the one under test, and check max |difference| = 0 before reading any model number
- Source: handoff-rule of run 20261215-194449-cc8c80#c350621d75
