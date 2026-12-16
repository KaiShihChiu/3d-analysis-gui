---
name: lessons-qa-qa-code-map
description: Use when you need to know which module of tools/synth, tools/bench or tests/e2e holds a fixture, a scenario or a helper, before you search for it.
---

# qa-code-map

qa's tools generate the fixtures every role tests on, check them independently, drive the acceptance suite and run the bench. This map says where things are, checked against the code on 2026-12-16 (after W6-qa-sample and the regenerated `sample_data`), so a run does not search the tree each time. A run that moves or adds a feature says so under `## Discovered`.

## Do first

- Fixtures `tools/synth/` (`real`: one csv per wafer; per_wafer, by_dataset, many_large); bench `tools/bench/scenarios.py`.
- Lines `tests/e2e/test_<a-f>_*.py`, window walks `test_w_*.py`, all on `_support.py`; look a name up below first.
- A name you moved or added goes under the handoff's `## Discovered`.

## Rules

### Look up the fixture generator and its checks here

- `tools/synth/generate.py`: `PRESETS` (small, medium, real, large, per_wafer, per_wafer_edge, by_dataset); geometries `small_geometry`, `grid_geometry`, `line_geometry`; `central_dies`, `tem_die_indices`; `_wafer`, `_tem_rows`, `_write_sem`; profiles `grid_profile` (best of `PROFILE_DRAWS = 24`), `line_profile`, `noiseless_worst`, `_grid_windows`, `small_profile_check`; `_small_like`, `_real`, `_large`, `_images`, `_multi_site`; `make_fixtures(out, preset="small", seed=7)` sends `per_wafer` presets to `per_wafer.make` and `by_dataset` to `by_dataset.make`, and for the others writes `sem/`, `tem/`, `images/`, `awkward/` (and `line/` for `real`), checks every TEM file with verify.py and calls `renamed.write_renamed` and `write_renamed_images`.
- The `real` preset (what `sample_data` is, D-45's shape): `REAL_CSV` rows (folder, stem, lot, wafer, geometry, former csv) give `sem/LOT01_W01`, `LOT01_W02`, `LOT02_W01`, `LOT02_W02` (30 x 20 grid), `LOT03_W01` (fewer rows) and `line/LOT04_W01`, `LOT04_W02` (the 1 x 600 line, its own folder); `BY_CSV` and `DATASET_COLUMN = "Dataset"` for `tem/grid_row_by_csv.csv` (`_write_dataset_tem`) and `tem/per_csv/<csv>_tem.csv`; `sem_rels(sem, all_rels)`, `_join_sems`; `TWO_WAFERS` / `_two_wafers` write `awkward/two_wafers.csv` and `two_wafers_tem.csv` (the shape of before: one csv, two wafers, LOT08) in every preset. truth.json keys `one_wafer_per_csv`, `csv` (per csv: path, lot, wafer, geometry, n_rows, `former_csv`, TEM dies), `former` (LOT01_grid, LOT01_line, LOT02_grid, LOT03_fewer_rows -> their `files` and inheritance numbers), `collection`, `awkward.two_wafers`; a TEM entry's `sem` is a list when it spans several csv, with `matched_dies_by_csv`.
- CLI: `python -m tools.synth.make_fixtures --out DIR --preset real`; the generator removes no file, so delete `sem/*.csv` and `tem/` of an older sample first.
- `tools/synth/per_wafer.py` (D-25): `make(out, seed=7, variant=None)` (`variant="edge"` is `per_wafer_edge`), `profiles(seed)`, `_wafer`, `_true_tem`, `spec`, `tem_cells`; constants `WAFERS`, `TEM_DIES`, `SHIFTED`, `FEATURE_SHIFT`, `CAREAREAS = ("500", "1000")`, `SPELLINGS`, `META`, `COEF`; the edge variant `_edge`, `_edge_rows`, `EDGE_COLUMNS`, `ERR_WAFER`, `ERR_FEATURE`, `EXTRA_ROWS_WAFER`, `MISSING_ROW_WAFER`, `TEM_ROW = 7`; truth keys `wafers`, `model`, `checks`, `edge`.
- `tools/synth/by_dataset.py` (D13, D14, E27, E28): `make(out, seed=7)`, `relation(name)`, `_model_check(pairs)`; constants `NAMES` (W01_LE .. W06_LE, all LOT01/W01), `TEM_DIES`, `DIFFERENT_CSV`, `UNKNOWN_CSV`, `SPELLING`, `DUP` (`dup/a/SAME.csv`, `dup/b/SAME.csv`); RECIPE and TOOL metadata; TEM three ways (`tem/with_dataset.csv`, `tem/per_csv/<csv>_tem.csv`, `tem/lot_wafer.csv`); truth keys `csv_names`, `tem_files`, `checks`, `model_check`, `shared_sites`, `tem_sites`, `lofo`, `collection` (`dataset`, `ids`), `n_rows_by_recipe_carearea`, `n_tem_values_by_recipe`.
- `tools/synth/renamed.py`: `write_renamed(out, wafer_df, features, record)` and `write_renamed_images(out, image_truth, record)` (`renamed_image_name`, `IMAGE_PATTERN`, `IMAGE_EXAMPLE`); truth key `renamed` (B9, B10) with `renamed.images` (`folder`, `standard_folder`, `files[*]` channel / builtin_channel / site_text / channel_text, `patterns`, `example`, `refused_template`).
- `tools/synth/many_large.py` (E26 large case, not a preset): `make(out, n_csv=20, n_dies=90, seed=7)`, `die_list(n)`, `n_tem_dies(i)`, CLI `python -m tools.synth.many_large --out DIR`; truth keys `tem.dies`, `tem.n_dies`, `rows_per_die_carearea` (661 in LE500), `n_rows_tem_dies_carearea`.
- `tools/synth/verify.py`: the independent numpy alignment check: `read_sem`, `group_a_cells`, `read_tem(path, info, default_lot="", default_wafer="")` (a Dataset column through the entry's `dataset_column` and `dataset_of`), `candidates(cells, tem, min_pairs=3, only=None, with_dies=False)`, `check_tem`, `spec_r2`, `true_pairs`.
- `tools/synth/levels.py`: `tables`, `four_cells` (the independent STR/DIE check); `tools/synth/images.py` (`image_name`, `write_site_images`); `tools/synth/awkward.py` (`write_awkward`).

Why: builders and qa both read truth.json; a fixture changed without its check in verify.py or levels.py breaks the independence the acceptance tests rely on.

Example: a new TEM case is written in `_real` with its expected spec in truth.json and checked by `check_tem` before any e2e line uses it.

### Look up the bench here

- `tools/bench/scenarios.py`: `SCENARIOS` G1 startup, G2 stall during work, G3 tab switching, G4 drawing, G5 alignment per real TEM file, G6 supersede, G7 `g7_scale`; `idle_baseline`, `judge`, `within`, `stub`, `need`; `_tk(size="800x600")` (background root), `_resize` (size only), `background_kwargs`, `CREATE_NO_WINDOW`, `_timed_draw(root, make, fill, n=3)`, `_drawn`.
- G2 and G3 in one `App(test_mode=True)`: `g2_stall_during_work(ctx)` (the G3 lines kept in `ctx.g3`) and `g3_tab_switching(ctx)`; a LOFO + LODO + LOWO Compare run on the collection LOT01 (`LOT01_W01` + `LOT01_W02`, made by the Registry's `group_collection`), the scan of `_scan_folder(out, n=5000)`, the load of BIG_237780.csv (`many_large.make(n_csv=1)`'s LOT01 renamed) and thumbnails, with 30 switches; `_outside(timed, windows, after_s=0.03)`, `_jobs_of(app)`; G4's VirtualTable `_g4_table()`; G5 times the 11 TEM files of before.
- `tools/bench/__main__.py`: CLI (`--preset real` by default, `--only G5,G7`, `--png-dir`).
- `tools/bench/app_driver.py`: starts `python -m semlab` with a Tk hook; prints `E2E_MAPPED`, `E2E_AT x,y` (information only) and `E2E_BACKGROUND <mapped|closing> <mode> <0|1>` from `_background_state(root, when)`; closes through WM_DELETE_WINDOW (A3, G1).

Why: every bench root and child must go through `_tk` and `background_kwargs`; a new scenario that builds its own root shows a window.

Example: a G8 scenario takes `root = _tk("900x640")`, draws through `_timed_draw`, and reports with `within(...)`.

### Look up the acceptance suite and its helpers here

- `tests/e2e/_support.py`: line-buffered stdout; `STRICT` (SEMLAB_E2E_STRICT); `tmpdir(prefix="semlab-e2e-")`, `fixture(preset="small", seed=7)`, `need(module, *names)`, `need_call(owner, name, *params)` (skips only while the call or a parameter is missing), `tk_root(size="900x640")` (callback errors collected), `background_kwargs(env)`; timing `quiet_baseline`, `timed`, `check_budget`, `is_loaded`, `CPU_LOADED_PCT`, `SLEEP_LATE_LOADED_MS` (from `tests._timing`, kept here as names); contract calls `sem_files_of(truth, tem_name)` (a list), `former_files(truth, name)` (the csv of a former file), `sem_frame(..., files=)`, `tem_values`, `spec_of`, `same_spec`, `search`, `group_a`, `group_alignments`, `model_table(..., files=)`.
- Areas: `test_a_limits.py` (A1 `test_A1_py38_and_allowed_imports_only`: the static import scan; A3), `test_b_registry.py` (`RegistryTest` B1-B8, `RenamedTest` B9-B10), `test_c_features.py` (`FeaturesTest`; `LINE_ONE_WAFER`, C2's expected failure for builder-data), `test_d_alignment.py` (`AlignmentTest` D1-D5, `ProjectReuseTest` D6-D10, D13), `test_e_model.py` (`ModelTest` E1-E7, `LevelTest` E8-E12), `test_f_images.py`, `test_f_image_names.py` (`ImageNamesTest` B11a, B11, F4/D-37; `scanned(data, root, name, patterns)`, `renamed_images(truth)`), `test_bench.py` (`BenchTest`; `g2_g3()`, one bench run per process; `test_G2_G3_run_in_the_application_and_no_switch_cancels_a_job`, the expected failure `test_G2_G3_budgets_with_three_jobs_and_30_switches`, `test_stub_line_says_not_measured`, `test_g5_g7_on_real`), `test_fixtures.py` (`GeneratorTest`, `IdentifiabilityTest`, `PerWaferFixtureTest`, `PerWaferEdgeFixtureTest`, `ByDatasetFixtureTest`, `CommandLineTest`), `test_zz_background.py` (A4, runs last).
- `tests/e2e/test_e_per_wafer.py` (E18-E21): `PerWafer(data, preset="per_wafer")` (the shared workspace: scan, TEM appended; `stored` = `tem_values`, `tem` = `tem_for` on ALL_SEM, `unmatched`, `wafer_of_source` {csv: (lot, wafer)}, `n_wafers_by_source`, `ckey(key)` / `cwafer(key)` turn truth's `LOT01|W03` into the collection's `LOT01|LOT01_W03`), `project()`, `config`, `ols`, `excel_value`; `test_E18_budgets_collection_and_training_table`.
- `tests/e2e/test_e_edge.py` (E22-E25): `edge()`, `fsw_group`, `specs(p, df, spec=None)` (specs keyed by each frame's own structure group), `member(p, name)` (a csv alone through `load_sem_dataset`), `tem_of(p, name)` (the csv's TEM rows and its truth key), `edge_model()`, `predicted()`; `FeatureOrColumnTest.collection_output` (one csv at a time through `collection_plan` / `load_sem_member`, D-39), `AnchorTest`, `OutputRowColTest`; `AutoPruneTest.faults(t, case, df, res)` returns (faults, report lines), constants `SIX`, `WITHOUT`.
- `tests/e2e/test_e_by_dataset.py` (D14, E27, E28): `Project(data, preset="by_dataset")` (one workspace, `sem/` registered, a collection made with no choice touched; `frame(ca, cid)`, `values(rel, default_dataset=None, no_lot_wafer=False)`, `tem(name, frames, structures)`, `struct_group`), `project()`, `per_wafer_project()`, `coverage_by_csv(cov)`; `TemNamesItsCsvTest`, `CsvIsAWaferTest`, `SampleShapeTest` (E27 on `real`: default and `wafer_by="ids"` collections), `RowsByMetadataTest`.
- `tests/e2e/test_e_few_dies.py` (E26): `FewDiesTest.same(...)` (the equalities for one care area), `FewDiesTest.real(data)` (the collection of the 5 grid csv, TEM through `tem_for`), `per_wafer_tem_dies(truth)`, `die_set(df)`; `LargeFewDiesTest` (only with `SEMLAB_SLOW=1`; `tempfile.mkdtemp(prefix="semlab-e26-")`, `addCleanup`), `.child(mode, root, wsdir)`; `BUDGET_S = 10.0`, `PEAK_MB = 500.0`.
- `tests/e2e/_few_dies_child.py`: `python -m tests.e2e._few_dies_child warm|measure ROOT WS`; `peak_mb()` (PeakWorkingSetSize via psapi with `argtypes` set; NaN off Windows).
- Window walks (one App per module or class, cloaked; `SEMLAB_E2E_CAPTURES=<folder>` saves each step's pixels): `test_w_app_flow.py` (`PerWaferWindowTest`, the per_wafer flow; `recompute(root, truth, saved)` scores saved `_pred.csv` by the generator's formula, `rmse_r(a, b)`); `test_w_by_dataset.py` (B13, B14, D13, D14, E27, E28, D15 on by_dataset: module App in `_APP`, `wait(timeout, what)`, `shot`, `say`, `wafer_name`, `ensure_tem`, `align_context`, `charts_shown(widget)`, `inside_faults(c, kinds)`, `chart_name`; `_Base.tem_dialog(file_name, dataset_name, csv=None, add_to=None)` sets the Csv line to `<csv>.csv`, `status_by_csv()`; `E_ModelTest.model(schemes, tem="tem_ds")`, `run_model`, `details(exp_id)`); `test_w_sample.py` (E27's walk of `real`: `A_CollectionTest`, `B_TemTest`, `C_AlignModelTest`; `shots(name)` saves 1280x775 and 2048x1152 by size only).
- Check: `checks/qa.py` (static scan, `unittest discover -v` under the watcher with `test_seconds=660`, `SKIPPED` lines from `checks/_common.py` `skipped_tests`, then builder-ui's `desktop_scan.py` over every .py of tests/e2e and tools/bench); the crew wrapper gives the check 800 s; watcher `checks/_watch.py` (`Watcher`, `background_env`).

Why: the e2e lines check the contract through these helpers; a new line written without them drifts from the others.

Example: a new D-line builds its frame with `sem_frame(data, root, truth, files=S.former_files(truth, "LOT01_grid"))` and its search with `search(...)`; a test of a csv of two wafers uses `awkward/two_wafers.csv`.

### Look up the product facts the tests rely on here

- The App test hook (contracts.md section 4): `App(workspace, test_mode=True)` backgrounds its own root; `select_tab`, `set_context`, `wait_idle`, `tab(name).test_state()` / `test_action()`, `close`; `App.errors` collects Tk callback errors.
- `semlab.ui.background`: `make_background` (cloaked at `+0+0` inside the screen; outside it only when cloaking fails), `is_background`, `mode_of`, `CLOAKED`, `OFF_SCREEN`, `capture` (real pixels of a cloaked window, Canvas included; `CaptureUnavailable` in the off-screen fallback), `widget_box`.
- One csv is one wafer by default (D-45): a collection's WAFERID is the csv name (`LOT01_W01`), the file's own cell stays in `WAFERID_CSV`; a csv of several wafers gives `name:id` wafers (`two_wafers:W01`). A test that means the old shape pins `wafer_by="ids"`. A raw TEM frame (LOT01/W01) does not meet a collection frame under the default: take TEM through `ws.tem_for(tid, collection_id=...)`, whose `attrs["unmatched"]` holds one (dataset, lot, wafer, x, y, why) per die; `tem_coverage` rows of a matched csv have `SOURCE` = the csv.
- Under `wafer_by="ids"` a wafer in two csv with dies in common keeps the first csv's rows; the warning says "... set the collection's wafers to one per csv if these are different wafers".
- `Workspace.project_alignments(carearea)` returns key -> (spec, features); `build_predict_table(positions="series")` gives the TEM row's cells per die (`"all"` every cell); `Workspace.images()` has empty LOTID/WAFERID until the SEM datasets are summarised and the folder is scanned again (as B8 does).
- `semlab/data/features.py` `location_groups` (D-35): a feature filled on at least `GROUP_SHARE = 0.9` of a group's rows stays in the group; its empty cells are missing values.
- `semlab/ml/select.py` `_PRUNE_REPEAT` (module flag, True) switches D-38's repeat off; `result.folds` columns `selected`, `pruned`, `k_ranked` are ";"-joined strings.
- Prediction on a collection goes one csv at a time (D-39, contracts 1.6): in the App `semlab/ui/members.py` `plan_collection` / `member_table` and `semlab/ui/predict_jobs.py` `predict_job`, `_member`.
- Window facts (W5-qa-d45): the TEM dialog's Csv line takes the file name (`W01_LE.csv`; "W01_LE" leaves it empty and the TEM matches nothing); the Alignment tab's `test_state()` status rows carry `wafer` as a (lot, wafer) tuple; the Experiments pages are lowercase (`summary`, `parity`, ...); the Model tab's `act_rows_apply` clears the results (D11).
- Seen 2026-12-16 on `real` (W6-qa-sample), each with a request open: a collection of the grid csv and the line csv reads one 31 x 2 grid and the search returns Column 0 with no warning (builder-data, W6-data-sample at work); `line/LOT04_W02.csv` alone reads group A as 1 x 1 (C2's expected failure); the TEM dialog counts a Dataset file's dies by lot and wafer ("768 values, 12 dies" for 48; builder-ui). Read the code again before asserting any of them.

Why: an acceptance test asserts these product behaviours; a test that remembers an older one (the off-screen position, a 50-row role guess, a stacked prediction, one wafer per lot and wafer id) fails the product for a decision it follows.

Example: A4 asserts `bg.is_background(tk)` and crops `bg.capture(tk)` by `bg.widget_box(tk, chart)`; E18 pairs truth with frames through `PerWafer.ckey`.

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
