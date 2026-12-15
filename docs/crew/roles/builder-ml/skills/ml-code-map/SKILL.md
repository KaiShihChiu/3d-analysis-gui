---
name: lessons-builder-ml-ml-code-map
description: Use when you need to know which module of semlab/ml or tests/ml holds a function, a result field, a registry or formula call or a stored file, before you search for it.
---

# ml-code-map

semlab/ml has ten modules behind a public API that grew with every wave (levels, unseen wafers, registry and formula, alpha rule, pruning). This map says where things are, so a run does not search the package each time. A run that moves or adds a feature says so under `## Discovered`, and the steward brings this map up to date against the code.

## Do first

- Validation, folds, levels, alpha rule, pruning record, final model, reports: `semlab/ml/validate.py`.
- Feature selection, its scores and pruning: `semlab/ml/select.py`.
- Combination table `combos.py`; permutation test `permute.py`; wafer learning curve `curve.py`.
- Formula text and reader `formula.py`; model registry `registry.py`; stored runs `experiments.py`; image features `imgfeat.py`; `MlError` in `errors.py`.
- Test data `tests/ml/frames.py` (`group_a_frame`, `wide_frame`, `scale_frame`, `wafers_frame`); 30,000-row tests in `tests/ml/test_scale.py`.

## Rules

### Look up validation, levels, the alpha rule and the result fields in validate.py

- Fit path: `_fit_steps` (impute, scale, drop std < 1e-12, select, alpha, RidgeCV; `names=` for the prune record) is the one place folds and the final model fit; `_group_folds` orders groups by first appearance; `_run_fold`, `fit_final_model`, `predict`.
- API: `run_validation(df, features, config, target="TEM", cancel, progress, other=None)`, `make_fold_batches`, `run_fold_batch`, `combine(...)`, `die_keys(df)`, `group_labels`, `compare_levels(str_result, die_result)` -> `LevelComparison`, `predict_report(model, df, train_range, level)`; constants `SCHEMES`, `LEVELS`, `ALPHA_BY = ("scheme", "rows")`, `ALPHA_FLAT` (1e-3), `WHERE_COLUMNS`, `SEEN_VALUES = ("train", "wafer", "new", "unknown")`.
- Config: `ValidationConfig.level`, `alpha_by` (default "scheme"; `from_dict` reads an old record as "rows" and its selection as `prune=False`), `main_feature`.
- Results: `ValidationResult.level/cross/fold_features/baselines/ci/worst_group`; `metrics["rmse_fold_max"]`, `metrics["main_feature_rmse"/"main_feature_r2"]` (on the result, NaN without a baseline); `FoldResult.coef/coef_std/intercept/single_feature/single_pred/main_pred/train_mean/notes/cross_*/alpha_end/alpha_trend/k_ranked/pruned/inner_before/inner_after`; `FinalModel.level/x_min/x_max/train_wafers/train_dies/alpha_end/alpha_trend/alpha_note/k_ranked/pruned/inner_before/inner_after/prune_note`; folds columns `n_test_dies` after `n_test`, `alpha_end`/`alpha_trend` after `alpha`, `k_ranked`/`pruned`/`inner_before`/`inner_after` after `selected`; `predict_report(...)` gives `where` (a frame of `WHERE_COLUMNS`) and `seen` (row order).
- Data: `PreparedData.dies/info/selection_groups/selection_outer/keys`, `FoldBatch.selection_groups/selection_outer/cross`; `CrossLevel(level, how, metrics, predictions, warnings, spread, outside)`.
- Helpers: `_label_strings` (labels a categorical through its categories), `_selection_units` and `_alpha_units` (which units selection and alpha leave out, with fold notes), `_first_min` (`_ALPHA_TIE` 1e-10), `_ridge1`, `_ridge1_groups`, `_best_single_col`, `_alpha_edge`, `_EDGE_NOTE`, `_edge_warnings`, `_prune_fields`, `_prune_note` (says when k was scored with the ranking redone, D-36), `_unstable_warnings`, `_reference_check` (called in `combine`; `ReferenceCheck`, `REFERENCE_MIN_GROUPS` 10, on `ValidationResult.reference_check`), `_merge_notes`, `_trained_on`, `_where`, `_bootstrap_ci` (`_SST_REL_TOL` 1e-12), `_baselines`, `_constant_within_groups`, `_cross_plan`, `_cross_level`, `_batch_cross`, `_fold_features`, `_selection_table`, `_spread`; `_Fit.edge` and `_Fit.prune` carry the alpha end and the prune info out of `_fit_steps`.

Why: every fold and the final model must go through `_fit_steps`; a second fit path is how folds and final model drift apart.

Example: a new preprocessing step goes into `_fit_steps` and is then seen by both the folds and the final model; a new per-fold number becomes a `FoldResult` field and a folds column, and `FinalModel.to_dict` writes it with a default for older models.

### Look up selection, combinations, permutations and the wafer curve here

- `semlab/ml/select.py`: `METHODS = ("none", "auto", "forward", "best")`, `BEST_MAX_SUBSETS`, `BEST_DEFAULT_MAX`, `AUTO_TOLERANCE`, `PRUNE_FLOOR` (0.02), `PRUNE_MIN_UNITS` (10), `_PRUNE_REPEAT` (module switch, True: the prune pass repeats until a pass drops nothing, D-38; False gives the single pass for tests and probes); `SelectionConfig.n_features/keep/prune/prune_floor/nested_rank` (default True, D-36; a record stored before D-36 reads back False); `select_features(X, y, config, alphas, groups, notes, keep=(), info=None)` (`keep` as column indices, `info` filled with the prune record); `_select_auto` -> `_auto_nested` (nested_rank: |r| from the other units `_abs_corr_from_sums`, pools `_unit_pools` with `_x_dup`, engines from `_nested`: `_NestedGroups` (`errors`) or `_NestedRows` (`errors`, `prefix_errors`, factors `_chol_rows`), `_best_alpha`; k up the grid by `_paired_se`) -> `_prune_ranked` (fixed-order passes); with `nested_rank=False` -> `_auto_prefix` (|r| prefixes at `k_grid` sizes) -> `_prune_backward` (greedy, takes a drop callable); info keys `nested`, `k_errors`, `k_rule` and `passes` (`passes` is not carried by `_prune_fields` or model_json); `_pool`, `_first`, `_note_keep`; scores `_RowLoo` and `_GroupLoo` (each with `unit_errors`, `score_many_units`, `drop_one_units`; `_GroupLoo.mse_alphas` sums `_sse_alphas`), `_scorer`, `_KernelForward` (n <= 1500), `loo_mse_fast`, `row_mse_alphas(X, y, alphas)`, `_row_loo_many(..., units=True)`, `_forward_rows`, `_select_best`, `_chol_batched`, `_chol_solve_batched`.
- `semlab/ml/combos.py`: `CombinationConfig(sizes=(1, 2, 3), must_include=(), max_combinations=20000)`, `CombinationBatch.selection_groups/selection_outer`, `count_combinations`, `make_combination_batches`, `run_combination_batch`, `rank_combinations`, `evaluate_combinations`, `NOTE`, `_stack(grp=)`, `_group_mse` (follows the run's alpha_by), `_apart`; exact per D-21.
- `semlab/ml/permute.py`: `PermutationResult(observed_r2, null_r2, p_value, n)`, `PermutationBatch.selection_outer`, `permutation_test`, `make_permutation_batches`, `run_permutation_batch`, `observed_r2`, `permutation_result`.
- `semlab/ml/curve.py`: `wafer_curve(data, config, n_draws=20, seed=0, cancel=None, progress=None)` -> frame `k, rmse_mean, rmse_lo, rmse_hi, n, dies_mean` (attrs["draws"] holds every draw), `make_wafer_curve_batches`, `run_wafer_curve_batch`, `wafer_curve_result`, `WaferCurveBatch` (with `names`); `_draws`, `_one_draw`.

Why: a new score belongs beside `_RowLoo` / `_GroupLoo` and goes through `_scorer`, so the leak rule (the held-out unit) and the batched drop-one scoring apply to it.

Example: a "leave-one-lot-out" selection score would be a group score with lot codes passed as `groups`, not a new class.

### Look up the formula, the registry, stored experiments, image features and tests here

- `semlab/ml/formula.py`: `formula(model, style="text", digits=None, target="TEM", names=None, info=None)`, `STYLES = ("text", "excel", "python", "standardised")`, `coefficient_table`, `evaluate_formula(text, df)` (a parser, `_Tokens`; never eval); name rules `_text_name`, `_excel_name`, `_python_name`; `_notes` writes the comment lines, including `alpha_note`.
- `semlab/ml/registry.py`: `ModelRegistry` (`register`, `models`, `versions`, `get`, `final_model`, `set_stage`, `update`, `rename`, `delete`, `history`, `in_use_at`, `diff`, `formula`, `export`, `close`), `ModelVersion` (`carearea` property), `STAGES`, `EVENTS` (with `experiment_deleted`), `MODELS_COLUMNS`, `VERSIONS_COLUMNS`, `HISTORY_COLUMNS`, `on_experiment_deleted(con, exp_id)`, `_archive_in_use`, `_info`.
- `semlab/ml/experiments.py`: artifacts under `<root>/experiments/<id>/` (`fold_features.csv`, `baselines.csv`, `permutation.csv`), `<root>/imgfeat/<id>.csv`, `<root>/combinations/<id>.csv`; `ExperimentStore.list()`, `extras(exp_id)` (with `worst_group`, and `reference_check` as a dict, None before D-36; saved in model_json; `registry.py` pops it out of the model and keeps it beside), `image_feature_sets`, `image_feature_set(set_id)` (E-192; MlError when missing), `cross_predictions`, `link_pair`, `fold_features`, `baselines`, `save_permutation`, `permutation`, `save_combinations`, `combination_runs`, `load_combinations`, `delete_combinations`, `delete` (one transaction, calls `on_experiment_deleted`); `_TEXT_COLUMNS` (read back as str, `pruned` among them).
- `semlab/ml/imgfeat.py`: unsupervised image features, `site_feature_table`; channel names are free (D-15).
- tests/ml: `frames.py` (`wafers_frame(dies_per_wafer, structures, seed, wafer_effect, die_effect, n_wafer_noise, n_die_noise, lot_per_wafer)`, `wafers_features`, `scale_features`, `image_noise_frame` (dies x STR rows, true STR features and die-constant noise image columns)); `test_nested.py` (`EngineTest`, `NoiseImageColumnsTest`, `RecordTest`, `PerWaferTest`, `RepeatPassTest` with `[e25 repeat]` on `_FakeEngine` and `[e25 seeds]`, `E25_SEEDS`); `test_experiments.py` `test_image_feature_set_reader`; `test_scale.py` (`UnseenWaferScaleTest`, `SelectionRecordScaleTest`); `test_unseen.py` (`TrainedOnTest`, `WhereTest`, `PerWaferScoresTest`, `UnequalWafersTest`, `WaferCurveTest`); `test_registry.py` (`FormulaTest`, `RegistryTest`); `test_alpha_main.py` (`AlphaByTest`, `KeepTest`, `MainFeatureTest`, `AlphaEdgeTest`); `test_prune.py`; `test_categorical.py` (`_categorical`, `_same_result`); `test_levels.py`, `test_select.py`, `test_validate.py`, `test_combos.py`, `test_permute.py`, `test_record.py`, `test_fixed_k.py`, `test_experiments.py`, `test_imgfeat.py`, `test_imports.py`. qa's per_wafer table: `tests/e2e/test_e_per_wafer.py` `project().table()`.
- Facts: in the data-formats fixtures one site is one die's row of group A, so LOFO and LODO groups coincide there; the per_wafer fixture's TEM is truth.json's formula plus N(0, `NOISE` = 0.3) (`tools/synth/per_wafer.py`), so a probe redraws seeds on `project().table().df` without rebuilding the fixture; OpenBLAS here: a 41x41 solve 1.08 ms threaded against 0.01 ms with one thread.

Why: experiments and models written by older code must still load; new files, columns and fields are added beside the old ones with defaults.

Example: a new per-run table is a csv under `experiments/<id>/` with an `ExperimentStore` reader that returns an empty frame for older runs; a new `FinalModel` field reads back '' / NaN / [] from an old model_json.

## Before hand-back

- If a run moved or added a name listed here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
