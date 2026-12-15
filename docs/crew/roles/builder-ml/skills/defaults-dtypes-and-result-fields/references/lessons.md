# Lessons behind lessons-builder-ml-defaults-dtypes-and-result-fields

## L-82 — 2026-12-15 — [crew-builder-ml] The by-hand alpha of a test (RidgeCV's row rule) silently stop
- What: [crew-builder-ml] The by-hand alpha of a test (RidgeCV's row rule) silently stopped matching when the default alpha rule changed, and 4 tests failed only on that => rule: a test that rebuilds a library default by hand pins that setting in its config (`alpha_by="rows"`), so a change of default fails only the tests about the default.
- Why: when D-30 made `alpha_by="scheme"` the default, 4 tests that rebuilt RidgeCV's row rule by hand (test_validate leakage, test_record baselines) failed only on the changed default, not on what they test (run 20261215-001948-e6d384); D-34 repeated it with `prune`, and test_unseen and test_scale contrasts now set `prune=False`
- How to apply: a test that compares against a by-hand rebuild of a library default sets that setting in its config (`ValidationConfig(alpha_by="rows")`, `SelectionConfig(prune=False)`), with a comment saying why; only the tests about the default leave it unset
- Rule: A test that rebuilds a library default by hand pins that setting in its config, so a change of default fails only the tests about the default
- Source: handoff-rule of run 20261215-001948-e6d384#f2079603a9

## L-85 — 2026-12-15 — [crew-builder-ml] My handoff said "the store copies main_feature_rmse into the m
- What: [crew-builder-ml] My handoff said "the store copies main_feature_rmse into the metrics", and main read it as "the result has it". A probe of the unsaved result found no such key => rule: a number the UI draws is put on the result object first; a store copy is said as "stored only" when it is only there.
- Why: the handoff of W3-ml-registry said "the store copies main_feature_rmse into the metrics"; main read it as "the result has it", and a probe of the unsaved `res.metrics` found no such key, while builder-ui's summary needs it before the result is saved (run 20261215-004942-42034f)
- How to apply: put a number the UI draws on `ValidationResult` (`metrics["main_feature_rmse"]` from the `main_feature:<name>` baselines row, NaN without a baseline) and test it on an unsaved result (`tests/ml/test_alpha_main.py` `MainFeatureTest.test_metrics_on_the_result`); in a handoff write "stored only" for a value only `ExperimentStore` holds
- Rule: A number the UI draws is put on the result object first; a value only the store holds is reported as stored only
- Source: handoff-rule of run 20261215-004942-42034f#e6fa9903b0

## L-120 — 2026-12-15 — [crew-builder-ml] The scan's five groupbys were all on keys already turned into
- What: [crew-builder-ml] The scan's five groupbys were all on keys already turned into text, so they changed nothing. The real difference was one step earlier: a categoric [cut here: 118 of 518 characters] => rule: when a dtype hazard is reported at a groupby, test the whole path from the caller's column to the label, with the same frame both plain and categorical (unused categories, float categories), and compare results field by field.
- Why: `observed=True` on the five groupbys the scan named (curve.py, imgfeat.py, validate.py) changed no number, as their keys were text already; the fault sat in `validate._label_strings`, where a categorical XINDEX of floats gave die labels "L|W|0.0|-2.0" against "L|W|0|-2", so `worst_group` changed and `predict_report` said 'wafer' for training dies (2 of 8 new tests failed on the old code; run 20261215-031055-cfd71d)
- How to apply: build the same frame plain and categorical (tests/ml/test_categorical.py `_categorical(df, site, xy_float)`: unused categories in reversed order, float XINDEX/YINDEX) and compare the results with `_same_result` field by field to 1e-12, over every scheme, the wafer curve, the permutation test and `predict_report`
- Rule: When a dtype hazard is reported at a groupby, test the whole path from the caller column to the label with the same frame plain and categorical, and compare results field by field
- Source: handoff-rule of run 20261215-031055-cfd71d#b91f584c93
