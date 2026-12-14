# builder-ml W2-ml: Build semlab.ml: RidgeCV validation, feature selection, image features, experiment store

Read, in this order: `docs/requirements.md`, `docs/spec/architecture.md`, `docs/spec/contracts.md`
section 2 (your whole public API), `docs/spec/data-formats.md` section 4 (the relation the fixtures
hide, which your tests should recover on frames you build yourself). The contract is exact on purpose:
`builder-ui` is writing calls to your functions right now. If a signature cannot work, keep the call
shape and write the difference under `## Requests` as `- to main: ... => done when: ...`.

## What matters most

A validation number the owner can trust. Leave-one-group-out is only honest when nothing computed from
the held-out group reaches the fit: imputation, scaling and feature selection all happen inside the
training fold (contracts 2.2, the procedure of one fold). Write the leakage test first: with the target
permuted at random, the out-of-fold R2 under `auto` selection must stay near zero or below.

LOFO here means Leave-One-Site(FoV)-Out, grouped by `SITE`; LODO by die; LOWO by wafer (decision of
the owner).

## Rules of the area

- No tkinter under `semlab/ml/` (your check fails on it). No import of `semlab.data`, `semlab.plot`,
  `semlab.runtime` or `semlab.ui`: you take DataFrames with the canonical column names of
  `architecture.md` section 1, arrays and plain lists.
- Python 3.8 and the pinned packages; run with `.venv/Scripts/python.exe`. Target machines may hold
  older sklearn: use `RidgeCV(alphas=...)`, `alpha_`, `coef_`, `intercept_`, `best_score_` and nothing
  whose name changed between releases (`store_cv_values`, `cv_values_`).
- Everything marked [process] is a module-level function with picklable arguments and results: it runs
  in a spawned worker on Windows. A test must run `run_fold_batch` through a real
  `concurrent.futures.ProcessPoolExecutor`.
- `ExperimentStore` opens the workspace database itself (WAL, one connection per thread) and creates
  only its own two tables (`architecture.md` section 3).
- Tests are `unittest` under `tests/ml/` (a package: add `__init__.py`).

## Items

1. `errors.py`, `validate.py`: `group_labels`, `prepare_xy`, `make_fold_batches`, `run_fold_batch`,
   `fit_final_model`, `combine`, `run_validation`, `predict`, the dataclasses with `to_dict` and
   `from_dict`, the metrics and the warnings.
2. `select.py`: `none`, `auto`, `forward`, with the pruning of near-duplicate features.
3. Tests: the leakage test; the batched path equals `run_validation` to `1e-9`; a fold with one test
   row; a feature that is constant in one fold; more features than rows; fewer than 2 groups raises
   `MlError`; the final model's `predict` reproduces sklearn's on the same rows.
4. `imgfeat.py`: `image_stats` (every key of the contract, finite on a flat image too), `image_vector`,
   `fit_pca`, `extract_image_features`, `assemble_image_features`, `site_feature_table`, on 8-bit and
   16-bit tiff written by the tests with Pillow.
5. `experiments.py`: `ExperimentStore` with every method of contracts 2.5, the csv artifacts, and a
   test that saves, reopens the database from a second store object, and reads the same record back.
6. `semlab/ml/__init__.py` re-exports the public names of contracts section 2.

## Done when

- `checks/builder-ml.py` passes (static scan and `tests/ml`).
- On a frame built like the fixtures' group A (TEM from two features plus noise, ten distractors, two
  of them 0.99 correlated), each of the three schemes gives an out-of-fold R2 above 0.8 and selects the
  two true features in more than 90 % of the folds; a test prints the numbers.
- Three-scheme validation of 400 rows by 30 features with `auto` selection finishes in under 20 s in
  one process; a test prints the time.
- Your playbook says how to verify the area, and your handoff lists every place where you could not
  follow the contract.
