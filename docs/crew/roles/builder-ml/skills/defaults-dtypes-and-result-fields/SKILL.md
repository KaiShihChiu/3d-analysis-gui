---
name: lessons-builder-ml-defaults-dtypes-and-result-fields
description: Use when you change a config default, add a result field the UI draws or fix a dtype hazard in input columns, and write the tests and handoff lines that prove it.
---

# defaults-dtypes-and-result-fields

A change to what callers see goes wrong at its edges: tests that rebuilt the old default break for the wrong reason, a fix lands where a scan pointed and not where the values change, and a number reaches the store but not the result the UI reads first. These rules make the proof cover the path the caller actually takes.

## Do first

- A test that rebuilds a default by hand sets it in its config (`alpha_by="rows"`, `prune=False`) with a comment why.
- A dtype hazard: run the same frame plain and categorical through the whole call and compare every field (`tests/ml/test_categorical.py`).
- A number the UI draws goes on `ValidationResult` / `FinalModel` first; a store-only value is called "stored only" in the handoff.

## Rules

### Pin a library default in every test that rebuilds it by hand

When a test compares the code against a by-hand rebuild of some default behaviour (RidgeCV's row alpha, unpruned auto), set that setting explicitly in the test's config, with a comment saying the test is about something else. Leave it unset only in the tests about the default itself.

Why: when D-30 made `alpha_by="scheme"` the default, 4 tests that rebuilt RidgeCV's row rule (test_validate leakage, test_record baselines) failed only on the default, not on what they test; D-34 repeated it with `prune`, and two contrasts that are about the held-out unit had to be switched off pruning.

Example: test_validate's leakage test and test_record's baselines use `ValidationConfig(alpha_by="rows")`; `tests/ml/test_unseen.py` `test_wafer_constant_noise_is_held_back` and the D-25 contrast in test_scale run with `SelectionConfig(prune=False)`. `ValidationConfig.from_dict({})` reads an old record as `alpha_by="rows"` with a selection of `prune=False`, so `from_dict({}) != ValidationConfig()` by design.

Lessons: L-82

### Test a dtype hazard along the whole path, the same frame plain and categorical, field by field

When a scan or a report names a dtype hazard at one call (a groupby on a categorical key), follow the column from the caller's frame to every label and number it ends in. Build the same frame plain and categorical (unused categories, float categories) and assert that the two results are equal field by field, then fix what differs, wherever it is.

Why: `observed=True` on the five groupbys the scan named (curve.py, imgfeat.py, validate.py) changed no number, as their keys were text already. The real fault was one step earlier, in `validate._label_strings`: a categorical XINDEX of floats gave die labels "L|W|0.0|-2.0" against "L|W|0|-2", so `worst_group` changed and `predict_report` said 'wafer' for training dies. 2 of 8 new tests failed on the old code.

Example: `tests/ml/test_categorical.py` `_categorical(df, site, xy_float)` makes LOTID, WAFERID, SOURCE, CAREAREA and STRUCTURE categorical with unused categories in reversed order (and XINDEX/YINDEX float categories), and `_same_result(test, a, b, what)` compares two ValidationResults to 1e-12 over LOFO/LODO/LOWO, the wafer curve, the permutation test and `predict_report`'s `where` and `seen`.

Lessons: L-120

### Put a number the UI draws on the result object and say stored only when only the store holds it

A value the UI shows belongs on the object the run returns (`ValidationResult.metrics`, `FinalModel`), tested on an unsaved result, and the store copies it from there. In a handoff, a value that only `ExperimentStore` holds is written as "stored only", never as "in the metrics".

Why: the W3-ml-registry handoff said "the store copies main_feature_rmse into the metrics"; main read it as "the result has it", and a probe of the unsaved `res.metrics` found no such key, while builder-ui's summary needs it before the result is saved. A second run was spent moving it.

Example: `metrics["main_feature_rmse"]` / `["main_feature_r2"]` are taken from the `main_feature:<name>` row of `result.baselines` in validate.py (NaN without a baseline, absent without a main feature), tested by `tests/ml/test_alpha_main.py` `MainFeatureTest.test_metrics_on_the_result`; `ExperimentStore.extras(exp_id)["worst_group"]` mirrors `ValidationResult.worst_group`.

Lessons: L-85

## Before hand-back

- Grep tests/ml for tests that rebuild the default you changed; each sets the old value explicitly or tests the new default on purpose.
- For a dtype or input-format fix, the plain-against-categorical test fails on the old code and passes on the new; say both in the handoff.
- Every field named under the handoff's `## Discovered` for builder-ui is read from an unsaved result in a test.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
