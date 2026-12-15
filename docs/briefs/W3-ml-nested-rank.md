# W3-ml-nested-rank (builder-ml): the inner error of auto selection must be honest (decision D-36)

## What was seen

builder-ui's walk of the Images tab, on `sample_data` (SEM `LOT01_grid`, care area LE500, TEM
`grid_row`: 24 dies on 2 wafers, 384 STR rows), with an image feature set of 31 columns extracted from
the 50 BSE images (synthetic images: noise against TEM; one value per site, so 24 distinct rows of
values), STR level, LODO, selection auto, prune on:

- final model: GLR_FSW_L0, GLR_BSW_L0 and **five image features** (`IMG_internal_fft_b5` in 83 % of
  folds, `p05` 79 %, `fft_b7` 75 %, `fft_b3` 62 %, `grad_mean` 58 %);
- prune note: "Auto chose the top 12 by correlation, then dropped 5 ... (inner RMSE 0.4798 -> 0.487)";
- validated: R2 0.80, **RMSE 0.819**; main feature alone **0.742**. The run's notes say it ("The
  model's RMSE is not below that of the main feature alone"), which is right and is not enough: the
  program chose a worse model than the one feature the user named.

The inner RMSE (0.48) is far below the validated one (0.82). The reason is in `select._select_auto`:
`ranked = _pool(X, y, ...)` ranks by correlation on **all** training rows, and `_auto_prefix` then
scores prefixes of that one ranking by leaving units out. The units that score a prefix helped choose
it. With 3 candidates that costs nothing; with 31 candidates that have 24 distinct values each it picks
whatever noise lines up with the die means, and the inner error says it helps. D-34's pruning reads the
same inner error, so it cannot see it either. Your own rule R-80 / L-76 ("the selection score leaves
out the unit the outer scheme holds out") is this, one level down.

Image features joined to a few TEM dies is the owner's second goal, so this is the normal case, not a
corner.

## Wanted

1. **Reproduce it below the window first**, as a test in `tests/ml` that fails today: a table shaped
   like the walk's (2 true STR features, 24 groups of 16 rows, 31 columns of noise constant within a
   group, LODO-like groups) and, separately, the real thing from `sample_data` if you can build it
   without the UI (`extract_image_features`, `site_feature_table`, `join_site_features`). Say the
   numbers: features kept, inner error, validated RMSE, main feature alone.
2. **Make the inner error honest (D-36).** The ranking is redone inside each inner fold: the units held
   out to score a size k never took part in choosing which k features those are. The same for what
   pruning reads. How is yours to design and measure; what I need said in the handoff:
   - what is ranked where (per inner fold; what the final model's ranking is, on all training rows as
     now, and why that is right once k is chosen honestly);
   - what D-34's pruning now compares (it compared feature sets; with a ranking per fold, "drop
     feature j" has to mean something in every fold: say what);
   - the cost: your budgets of ui.md section 9 (30,000 rows by 12 features under 30 s, by 40 features
     under 90 s, LODO and LOWO, auto) with the numbers before and after, taken one fold first (R-43);
   - if a cheaper honest score does the same (you know the batched machinery), propose it with its
     evidence instead; an inner error that is merely "less biased" is not the aim.
3. **Results that must hold after it**, each as a test:
   - the noise case of 1: no noise column in the final model, or at most what chance allows at a stated
     rate over seeds (say the rate; 20 seeds at least), and the validated RMSE not above the main
     feature alone by more than one standard error of the paired difference;
   - `per_wafer` (qa's E25): the true three, with and without LOT03-W01, as now;
   - a case where die-level columns are real (your `SITE_AVG_CD`-like feature): still found;
   - the existing suites of `tests/ml` unchanged in what they assert, unless an assertion pinned the
     biased number: name each such change.
4. **A guard for what selection cannot fix.** When the validated error of the selected model is still
   not below the main feature alone (or the best single feature), the result object says so as a field
   the UI can act on (not only a sentence in `warnings`): a flag and the two numbers. builder-ui will
   put a "Use the main feature alone" action on it later; you only provide the field and say its name.
5. **Small, same run**: builder-ui's request: a public reader on `ExperimentStore` for one image
   feature set's settings and info (id, name, created_at, n_images, n_columns, config), so the Images
   tab stops reading the private `_row`. Say its name.

## Evidence

- The tests above, and the before/after table in the handoff: case, features kept, inner error,
  validated RMSE, main feature alone, time.
- Proposed sentences for contracts 2.3 (main puts them in).
- `py -3.12 -I checks\builder-ml.py` ends OK. Your check ran about 180 s of its 240 s: time each new
  test module (R-89); if the honest score needs more than the limit allows, say the number you need
  and why rather than thinning a test.

## Limits

- Python 3.8, numpy, pandas, scipy, scikit-learn only; results from `.venv` (pandas 2.0.3).
- No window; tests in the background.
- Only `semlab/ml` and `tests/ml`. A need in another package is a Request with its done-when.
- Record compatibility: a stored run made before this run still opens; a config field you add has a
  default that reads an old record as what it was (say which), and builder-ui must send it explicitly
  (its lesson from D-34: the UI's runs went out with `prune` off for that reason). Name the field in
  Requests to builder-ui.
