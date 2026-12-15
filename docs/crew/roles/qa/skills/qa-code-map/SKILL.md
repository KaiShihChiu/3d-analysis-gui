---
name: lessons-qa-qa-code-map
description: Use when you need to know which module of tools/synth, tools/bench or tests/e2e holds a fixture, a scenario or a helper, before you search for it.
---

# qa-code-map

qa's tools generate the fixtures every role tests on, check them independently, drive the acceptance suite and run the bench. This map says where things are, checked against the code on 2026-12-15, so a run does not search the tree each time. A run that moves or adds a feature says so under `## Discovered`.

## Do first

- Fixtures `tools/synth/` (generate, per_wafer, many_large); bench `tools/bench/scenarios.py`; lines `tests/e2e/test_<a-f>_*.py` on `_support.py`.
- Look a name up in the Rules below before searching; product facts the tests rely on are at the end.
- A name you moved or added goes under the handoff's `## Discovered`.

## Rules

### Look up the fixture generator and its checks here

- `tools/synth/generate.py`: `PRESETS` (small, medium, real, large, per_wafer, per_wafer_edge); geometries `small_geometry`, `grid_geometry`, `line_geometry`; `central_dies`, `tem_die_indices`; `_wafer`, `_tem_rows`, `_write_sem`; profiles `grid_profile` (best of `PROFILE_DRAWS = 24`), `line_profile`, `noiseless_worst`, `_grid_windows`, `small_profile_check`; `_small_like`, `_real`, `_large`, `_images`, `_multi_site`; `make_fixtures(out, preset, seed)` sends `kind == "per_wafer"` presets to `per_wafer.make` first and calls `renamed.write_renamed` for the others.
- CLI: `python -m tools.synth.make_fixtures --out DIR --preset real` (presets as above).
- `tools/synth/per_wafer.py` (D-25): `make(out, seed=7, variant=None)` (`variant="edge"` is `per_wafer_edge`), `profiles(seed)`, `_wafer`, `_true_tem`, `spec`, `tem_cells`; constants `WAFERS`, `TEM_DIES`, `SHIFTED`, `FEATURE_SHIFT`, `CAREAREAS = ("500", "1000")`, `SPELLINGS`, `META`, `COEF`; the edge variant `_edge`, `_edge_rows`, `EDGE_COLUMNS`, `ERR_WAFER`, `ERR_FEATURE`, `EXTRA_ROWS_WAFER`, `MISSING_ROW_WAFER`, `TEM_ROW = 7`; truth keys `wafers`, `model`, `checks`, `edge`.
- `tools/synth/renamed.py`: `write_renamed(out, wafer_df, features, record)`; truth key `renamed` (B9, B10).
- `tools/synth/many_large.py` (E26 large case, not a preset): `make(out, n_csv=20, n_dies=90, seed=7)`, `die_list(n)`, `n_tem_dies(i)`, CLI `python -m tools.synth.many_large --out DIR`; truth keys `tem.dies`, `tem.n_dies`, `rows_per_die_carearea` (661 in LE500), `n_rows_tem_dies_carearea`.
- `tools/synth/verify.py`: the independent numpy alignment check: `group_a_cells`, `read_tem`, `candidates(cells, tem, min_pairs=3, only=None, with_dies=False)`, `check_tem`, `spec_r2`, `true_pairs`.
- `tools/synth/levels.py`: `tables`, `four_cells` (the independent STR/DIE check); `tools/synth/images.py` (`image_name`, `write_site_images`); `tools/synth/awkward.py` (`write_awkward`).

Why: builders and qa both read truth.json; a fixture changed without its check in verify.py or levels.py breaks the independence the acceptance tests rely on.

Example: a new TEM case is written in `_real` with its expected spec in truth.json and checked by `check_tem` before any e2e line uses it.

### Look up the bench here

- `tools/bench/scenarios.py`: `SCENARIOS` G1 startup, G2 stall during work, G3 tab switching, G4 drawing, G5 alignment per real TEM file, G6 supersede, G7 `g7_scale`; `idle_baseline`, `judge`, `within`, `stub`, `need`; `_tk(size="800x600")` (background root), `_resize` (size only), `background_kwargs`, `CREATE_NO_WINDOW`, `_timed_draw(root, make, fill, n=3)`, `_drawn`.
- `tools/bench/__main__.py`: CLI (`--preset real` by default, `--only G5,G7`, `--png-dir`).
- `tools/bench/app_driver.py`: starts `python -m semlab` with a Tk hook; prints `E2E_MAPPED`, `E2E_AT x,y` (information only) and `E2E_BACKGROUND <mapped|closing> <mode> <0|1>` from `_background_state(root, when)`; closes through WM_DELETE_WINDOW (A3, G1).

Why: every bench root and child must go through `_tk` and `background_kwargs`; a new scenario that builds its own root shows a window.

Example: a G8 scenario takes `root = _tk("900x640")`, draws through `_timed_draw`, and reports with `within(...)`.

### Look up the acceptance suite and its helpers here

- `tests/e2e/_support.py`: line-buffered stdout; `STRICT` (SEMLAB_E2E_STRICT); `tmpdir(prefix="semlab-e2e-")`, `fixture(preset, seed)`, `need(module, *names)`, `tk_root(size="900x640")` (callback errors collected), `background_kwargs(env)`; timing `quiet_baseline`, `timed`, `check_budget`, `CPU_LOADED_PCT`, `SLEEP_LATE_LOADED_MS`; contract calls `sem_files_of`, `sem_frame(..., files=)`, `tem_values`, `spec_of`, `same_spec`, `search`, `group_a`, `group_alignments`, `model_table(..., files=)`.
- Areas: `test_a_limits.py` (A1 `test_A1_py38_and_allowed_imports_only`: the static import scan; A3), `test_b_registry.py` (`RegistryTest` B1-B8, `RenamedTest` B9-B10), `test_c_features.py`, `test_d_alignment.py` (`AlignmentTest` D1-D5, `ProjectReuseTest` D6-D10), `test_e_model.py` (`ModelTest` E1-E7, `LevelTest` E8-E12), `test_f_images.py`, `test_bench.py`, `test_fixtures.py` (`PerWaferFixtureTest`, `PerWaferEdgeFixtureTest`, `CommandLineTest`), `test_zz_background.py` (A4, runs last).
- `tests/e2e/test_e_per_wafer.py` (E18-E21): `PerWafer(data, preset="per_wafer")` (the shared workspace: scan, TEM appended, frames of both care areas), `project()`, `config`, `ols`, `excel_value`; `test_E18_budgets_collection_and_training_table`.
- `tests/e2e/test_e_edge.py` (E22-E25): `edge()`, `fsw_group`, `specs(p, df, spec=None)` (specs keyed by each frame's own structure group), `member()`, `edge_model()`, `predicted()`; `FeatureOrColumnTest.collection_output` (predicts on the stacked frame, see D-39), `AnchorTest`, `OutputRowColTest`; `AutoPruneTest.faults(t, case, df, res)` returns (faults, report lines), constants `SIX`, `WITHOUT`.
- `tests/e2e/test_e_few_dies.py` (E26): `FewDiesTest.same(...)` (the equalities for one care area), `FewDiesTest.real(data)`, `per_wafer_tem_dies(truth)`, `die_set(df)`; `LargeFewDiesTest` (only with `SEMLAB_SLOW=1`; `tempfile.mkdtemp(prefix="semlab-e26-")`, `addCleanup`), `.child(mode, root, wsdir)`; `BUDGET_S = 10.0`, `PEAK_MB = 500.0`.
- `tests/e2e/_few_dies_child.py`: `python -m tests.e2e._few_dies_child warm|measure ROOT WS`; `peak_mb()` (PeakWorkingSetSize via psapi with `argtypes` set; NaN off Windows).
- Check: `checks/qa.py` (static scan, `unittest discover -v` under the watcher with `test_seconds=540`, `SKIPPED` lines from `checks/_common.py` `skipped_tests`, then builder-ui's `desktop_scan.py` over every .py of tests/e2e and tools/bench); watcher `checks/_watch.py` (`Watcher`, `background_env`).

Why: the e2e lines check the contract through these helpers; a new line written without them drifts from the others.

Example: a new D-line builds its frame with `sem_frame(data, root, truth, files=sem_files_of(truth, "grid_row"))` and its search with `search(...)`.

### Look up the product facts the tests rely on here

- The App test hook (contracts.md section 4): `App(workspace, test_mode=True)` backgrounds its own root; `select_tab`, `set_context`, `wait_idle`, `tab(name).test_state()` / `test_action()`, `close`; `App.errors` collects Tk callback errors.
- `semlab.ui.background`: `make_background`, `is_background`, `mode_of`, `CLOAKED`, `OFF_SCREEN`, `capture` (real pixels of a cloaked window, Canvas included; `CaptureUnavailable` in the off-screen fallback), `widget_box`.
- `Workspace.project_alignments(carearea)` returns key -> (spec, features); `build_predict_table(positions="series")` gives the TEM row's cells per die (`"all"` every cell).
- `semlab/data/features.py` `location_groups` (D-35): a feature filled on at least `GROUP_SHARE = 0.9` of a group's rows stays in the group; its empty cells are missing values.
- `semlab/ml/select.py` `_PRUNE_REPEAT` (module flag, True) switches D-38's repeat off; `result.folds` columns `selected`, `pruned`, `k_ranked` are ";"-joined strings.
- Prediction on a collection goes one csv at a time (D-39, contracts 1.6): `semlab/ui/predict_jobs.py` `predict_job`, `_member`.
- Seen 2026-12-15: on `real`, "All SEM csv" leaves LOT01_line's rows of LOT01 out by the wafer-overlap rule (25 dies in common).

Why: an acceptance test asserts these product behaviours; a test that remembers an older one (the -32000 position, a 50-row role guess, a stacked prediction) fails the product for a decision it follows.

Example: A4 asserts `bg.is_background(tk)` and crops `bg.capture(tk)` by `bg.widget_box(tk, chart)`.

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
