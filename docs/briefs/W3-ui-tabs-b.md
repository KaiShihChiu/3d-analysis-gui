# W3-ui-tabs-b, -c, -d: the Model, Experiments and Images tabs, the names dialogs and the sizes

Role: builder-ui. Three runs, in this order, each one plan item. The plan item W3-ui-tabs-b lists ten
parts; this brief says which run does which. A run that finishes its own parts stops there and hands
back: the next run starts from a compaction summary, not from a full context.

| run | plan item | parts of W3-ui-tabs-b | what |
|---|---|---|---|
| 1 | W3-ui-tabs-b | 1, 6, 7 (Model half), 8 | the Model tab, whole |
| 2 | W3-ui-tabs-c | 3, 7 (Experiments half), 2 | Experiments with Predict and Combinations; Images |
| 3 | W3-ui-tabs-d | 9, 10, 4, 5 | names dialogs, plot and interface size, stall test, the walk |

## What every run holds to

- **The owner's first requirement is latency.** Every fit, validation, combination table, permutation
  test, prediction, image read and extraction is a job (process pool for numpy work over a second,
  threads for I/O); the Tk thread only draws. Switching tabs while any of them runs stays under the
  stall budget of ui.md section 9, and a tab left while its job runs shows the finished result when
  the user comes back.
- **Look at it.** After the tab works through the test hook, walk it in the real application on
  `sample_data/` at 1280x775 and 2048x1100 with cloaked windows (`semlab.ui.background`), read every
  screenshot, keep them. Main found a crash and stale panes in W3-ui-tabs-a that 58 passing tests did
  not show, because nobody had looked at the application on that data.
- **A pane never shows numbers of another context** (acceptance D11): when the dataset, care area,
  TEM dataset or level changes, what the pane showed is cleared or marked stale before anything else.
- **No window is shown** (D-18). `checks/_watch.py` judges it.
- The test hook: every tab documents its `test_state` keys and actions in its module docstring; qa
  writes the acceptance tests of sections E and F against them in W4.

## Run 1: the Model tab (ui.md section 6; contracts 1.6, 2.2, 2.3, 2.5)

What exists in `semlab.ml` and `semlab.data` now (all integrated, signatures in contracts.md and the
"Accepted as built" blocks of 2.2 and 2.3):

- Tables: `build_model_table` (STR), `build_die_table` (DIE), `build_predict_table`; alignments
  through `resolve_alignments` (project default, csv and wafer overrides).
- Runs: `ValidationConfig` with `level`, `SelectionConfig(method = none | auto | forward | best,
  n_features = k)`, the batch functions for the pool, `ValidationResult` with `fold_features`,
  `baselines`, `ci`, `selection` (rank_mean, coef_mean, coef_sd, sign_agreement); `CrossLevel` and
  `compare_levels` for the four-way table.
- `evaluate_combinations` through `make_combination_batches`, `run_combination_batch`,
  `rank_combinations`; `count_combinations` before any work. **It is exact and slow on a large table
  (decision D-21):** about 2 s for 793 subsets on 480 rows, minutes on 30,000. The page says the
  count first, adds "on N rows this takes minutes" above 5,000 rows, shows the time left from the
  first batch on, and Cancel keeps nothing.
- `permutation_test` through `make_permutation_batches`, `run_permutation_batch`, `observed_r2`,
  `permutation_result`.
- `ExperimentStore`: a run's folder with `folds.csv`, `fold_features.csv`, `baselines.csv`,
  `predictions.csv`, `predictions_cross.csv`; `save_combinations`, `save_permutation`.
- Charts: `HeatMap` (folds down, features across) for Stability, `Histogram` for the permutation
  test, the parity chart, bars for coefficients and selection frequency.

The parts:

1. Readiness list (what is missing and where to fix it), the feature **pool** as a checklist with
   location groups, **number of features** k, method None | Auto | Forward | Best subset, schemes
   LOFO | LODO | LOWO, alphas. Schemes with identical groups (one site per die: LOFO = LODO) are
   detected, fitted once and saved as one experiment that says so (acceptance E2b).
2. Level **STR | DIE | Compare**: the four-way table of ui.md section 6 (trained on STR or DIE,
   scored on STR or DIE), the too-little-TEM messages with their minimum sizes, `CrossLevel.spread`
   and `outside` as plain numbers (a note, not a warning).
3. Results: parity with the stats box, R2 and RMSE with the bootstrap interval, the baselines line
   (mean only, best single feature) and the warning when the model does not beat the best single
   feature; selected features with frequency, rank, coefficient mean and sd, sign agreement; residuals;
   folds.
4. **Stability** page: the heat map of `fold_features` (a fold that did not select a feature is
   white), **Export fold csv**.
5. **Combinations** page: sizes, always include, count, run, sortable table, RMSE against k with the
   best of each size marked, the note that the best of many is optimistic, **Save csv**, **Use this
   combination**.
6. **Permutation test**: the histogram with the observed R2 and p; cancel.
7. Every run is saved through the store as it finishes; the Experiments tab (run 2) reads them.

## Run 2: Experiments and Images (ui.md sections 8 and 7; contracts 2.4, 2.5, 1.7)

- Experiments: the table with the Level column, detail of one run (the same result panes as Model,
  read from the folder), compare several, notes, load settings back into Model, export, delete;
  Combinations runs listed; the **Predict** page (`build_predict_table`, `predict_report`: its range
  note only at the model's own level and above 5 % outside).
- Images: folders with their lot and wafer, the thumbnail grid by site and channel (channels are the
  project's: BSE / SE N from `Workspace.images()` `detector` and `channel`; nothing names a channel
  in code, D-15), the viewer, extraction of statistics, texture and PCA features as a job, the
  `IMG_<channel>_<feature>` columns offered to the Model pool.

## Run 3: names, sizes, stall, walk (ui.md sections 2, 3, 7, 9; decisions D-15, D-16, D-17)

- Project > Names: key column aliases, feature rules and exact aliases with `preview_names`;
  Registry "Treat as SEM csv" (`set_file_kind`); Image names with patterns, "Add from an example"
  (`suggest_image_pattern`, `check_image_pattern`, `preview_image_patterns` with the project's
  patterns plus `DEFAULT_IMAGE_PATTERNS`), unmatched images listed; saving re-reads names without
  walking folders.
- View > Plot size and Interface size: Ctrl+=, Ctrl+-, Ctrl+0, Ctrl+wheel call
  `semlab.plot.set_plot_scale` (steps `SCALE_STEPS`; a chart's own wheel zoom ignores Ctrl+wheel),
  auto on or off, per-chart override in the chart menu, both remembered per application.
- The stall test with a validation, a scan and thumbnails running at once.
- The walk of all six tabs on `sample_data/` (acceptance D12), both sizes.
