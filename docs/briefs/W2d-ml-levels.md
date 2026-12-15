# builder-ml W2d-ml-levels: Train at STR or DIE level, score at both, and compare the two

Your W2b-ml-scale run was integrated and passed. Accepted as built into `docs/spec/contracts.md`
section 2.3: the selection score that leaves out whole dies, `select_features(..., groups=None)`,
`selection_groups`, the warning that names die-level features, the known limit (a few die-level noise
features still pass with 50 dies), and the BLAS thread rule (the parent sets the three variables to 1
before it creates a process pool; that also holds for any test of yours that spawns one).

The owner then said (decision D-12, in your brief): there are **two levels**. Sometimes TEM is a
die-level mean; sometimes every feature is averaged per die and a die-level model is built and used to
predict other dies; a die-level model must also predict structure-level values, because the owner
wants to compare prediction when the model is trained with STR-level TEM and with DIE-level TEM.
Also (D-13): at present only **two dies have TEM**, one on each of two wafers.

Read first: `docs/requirements.md` section 4, "Two levels: STR and DIE" (the four-way table);
`docs/spec/contracts.md` section 2.2, the paragraph **Two levels** (`level` in `ValidationConfig`,
`FinalModel` and `ValidationResult`; `CrossLevel`; `other=` in `run_validation`, `make_fold_batches`
and `combine`; `die_keys`; `LevelComparison`; `compare_levels`), and section 2.5 (**Levels**:
`ExperimentRecord.level` and `cross`, the `list()` columns, `predictions_cross.csv`,
`cross_predictions`); `docs/spec/acceptance.md` E8 to E12.

The two frames come from `semlab.data` (`build_model_table`: one row per TEM structure;
`build_die_table`: one row per die, `TEM` the die's mean, `NaN` for a die without TEM). builder-data
builds them in parallel with you from the same contract, so build your own frames in
`tests/ml/frames.py`: STR rows for D dies of S structures with the columns
`LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, SITE, TEM` and the features, and the DIE frame as the
per-die mean of features and of `TEM`. Do not import `semlab.data`.

## Items

1. **`level` and `cross`.** `ValidationConfig.level`, `FinalModel.level`, `ValidationResult.level` and
   `.cross`; `other=` on the three functions; folds made of whole dies at both levels; LOFO at DIE
   level only when one die is one site. Trained STR, scored DIE is the mean of a die's out-of-fold
   STR predictions against the die's `TEM` in `other`. Trained DIE, scored STR is each fold's own
   model (imputation, scaling, selection, ridge from the training dies' DIE rows) applied to the STR
   rows of the held-out dies. The batched path through a real spawned pool equals `run_validation`
   on the cross predictions to `1e-9`. Records written before have level `STR`.
2. **`compare_levels`.** The four rows; `MlError` when the two results are not of the same scheme or
   not on the same dies with TEM; a message in words of what is lost at structure level with only die
   means ("structure-level RMSE goes from a to b").
3. **A frame with a known answer.** In `tests/ml/frames.py`: TEM has a shape along the structures that
   only structure-level features follow, and a per-die offset carried by a die-wide feature (the
   generator rule is in `docs/spec/data-formats.md`, "What the two levels need from the generator").
   Print the four cells for 24 dies of 20 structures under LODO and LOWO and assert: `str_str` above
   `die_str`; `die_die` above 0.6; `str_die` above 0.8. Then the leakage test at both levels
   (`acceptance.md` E10): permuted DIE targets keep `die_die` and `die_str` below 0.2; permuted STR
   targets keep `str_str` and `str_die` below 0.2.
4. **Small data is said, not hidden.** With 2 dies with TEM: an STR run finishes (two folds) with a
   warning that each fold trains on one die; a DIE run raises the `MlError` of the contract. With 3 to
   7 dies a DIE run finishes with the "N dies: N points" warning. With one die: the existing `MlError`.
   `how="apply"` warns when more than 5 % of the STR feature values lie outside the range of the DIE
   training rows. Test each message.
5. **Selection at DIE level.** At DIE level every feature is a die-level feature and the rows are the
   dies, so the row score is already the die score: check that `auto` and `forward` do not misfire
   (no warning about die-level features in a DIE run; it would name every feature), and that a DIE
   run on 50 dies by 40 features, three schemes, takes under 1 s. Print it.
6. **The record.** `ExperimentStore`: `level`, `cross`, the three `list()` columns,
   `predictions_cross.csv`, `cross_predictions`, `data["die_features"]`, `data["pair"]`. A database
   written by the code as it is now opens, gains the columns and keeps its rows (test with a file
   made before your change). `predict(model, df)` on a frame of the other level works and is tested
   both ways.

## Done when

- `checks/builder-ml.py` passes with the new tests, inside its 300 s limit, and the 30,000-row
  budgets of W2b still hold with `other` given (print the time with and without).
- The handoff lists every public name added or changed with its signature, gives the four cells as
  printed, and says plainly where you departed from `contracts.md` and why.
