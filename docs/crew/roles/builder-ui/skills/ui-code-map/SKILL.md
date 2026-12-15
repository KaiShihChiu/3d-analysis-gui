---
name: lessons-builder-ui-ui-code-map
description: Use when you need to know which module of semlab/ui, semlab/runtime or tests/ui holds a feature, or you add a tab, before you search for it.
---

# ui-code-map

builder-ui's packages hold the window, seven tabs (Registry, Features, Alignment, Model, Images, Experiments, Models), the Predict page, about twenty widgets, the job system, the Tk keeper and the background-window code, with many helpers the contract does not name. This map says where they are, so a run does not search the tree each time; every name here was checked against the code on 2026-12-15 (the last pass added the Experiments record, the Images tab, plot and interface size, and D-34 to D-37 in the window). A run that moves or adds a feature says so under `## Discovered`.

## Do first

- Window, startup, test hooks: `semlab/ui/app.py`; Tk keeper: `semlab/ui/tkthread.py`; background windows: `semlab/ui/background.py`.
- Jobs: `semlab/runtime/jobs.py`; stalls: `semlab/runtime/stall.py`; test jobs: `semlab/runtime/demo.py`.
- Tabs: `semlab/ui/tabs/` (`__init__.py` `TAB_SPECS`, `base.py` `TabBase`); job modules: `tabs/model_jobs.py`, `semlab/ui/{predict,models,experiments,images}_jobs.py`.
- Plot and interface size: `app.py` `set_plot_scale` / `set_ui_scale`; Predict page: `widgets/predict.py`; Register: `widgets/register.py`.
- Project, collections, main feature and words: `semlab/ui/project.py`; dialogs: `semlab/ui/dialogs.py`.
- Tests: `tests/ui/helpers.py`, `tests/ui/fixtures.py` `make_project`; the real walk runs on `sample_data/`.
- Adding a tab: grep tests/ui for tab counts before the check.

## Rules

### Look up the window, its startup, plot and interface size, the Tk keeper and the test hooks here

- `semlab/ui/app.py`: `App(workspace=None, test_mode=False, stall_report=False)`; `GIL_SWITCH_INTERVAL_S = 0.0005`; `tkthread.keep(root)` after `tk.Tk`; startup `_on_map` -> `_first_paint` -> `_after_first_paint` (preload, open project, warm pool, `when_ready` callbacks); `_drop_map_binding` (the root `<Map>` binding dropped after the first map); `place_window(top, size)` for every dialog; `close` in guarded steps ending `_cancel_pending_afters`, `root.destroy`, `tkthread.release`; test hooks `set_context(**fields)`, `wait_idle(timeout_s)` (jobs, undelivered events, debounce timers via `hold` / `release`), `tab(name).test_state()` / `test_action()`; in test mode `ask_directory`, `ask_files`, `confirm` return the given answer; status `set_status(details=)`, `show_notes`, `_say_collection_notes` (load notes of any csv); `work_area()`, `first_geometry`, `FIRST_SIZE_FRACTION`; `errors` (job, bus and `_report_error` errors; no `report_callback_exception` is set).
- Plot size (View menu, Ctrl+- / Ctrl+= / Ctrl+0, Ctrl+wheel; settings `plot.scale`, `plot.auto`): `PLOT_STEPS`, `next_step`, `plot_scale`, `set_plot_scale`, `step_plot_scale`, `set_plot_auto`, `set_chart_scale`, `chart_size_menu` / `_chart_menu` (right click "Plot size for this chart"), `_say_size` (status "Plots 150 %" that reverts after 2 s). Interface size (`ui.scale`): `set_ui_scale`, with `semlab/ui/theme.py` `UI_STEPS`, `ui_scale()`, `apply(root, ui=)` and `semlab/ui/widgets/virtualtable.py` `fonts_changed()`, `VirtualTable.font_changed()`, the `_measure` cache.
- `semlab/ui/tkthread.py`: `keep(root)`, `release()`, `kept_count()`; the module docstring tells the Tcl_AsyncDelete cause.
- `semlab/ui/background.py`: `requested()` (`SEMLAB_BACKGROUND`), `make_background(win, size)` (release, keep, cloak with `DWMWA_CLOAK` before the first map at `INSIDE`; `OFFSCREEN` only as the fallback), `follow(top, master, size)`, `_guard`, `is_background`, `mode_of`, `can_capture`, `frame_rect`, `widget_box`, `frame_hwnd`, `foreground_is`, `_give_back_foreground`, `capture(win, tries=4)` raising `CaptureUnavailable`.
- `semlab/ui/settings.py` (`AppSettings`, `WorkspaceSettings`, `write_text_atomic`), `semlab/ui/state.py` (`CONTEXT_FIELDS`, `EventBus`, `AppState`, `StaleTracker`), `semlab/ui/theme.py` (`PAD`, `px`, `apply`, `CARD_PAD`, `CARD_GAP`).

Why: the test hooks, the keeper and the background helpers are what every test and walk calls; writing a second version of any of them is the usual waste, and a root made around them crashes the suite (skill tests-stay-off-the-owners-desktop).

Example: a test that needs the Features tab on LOT01 calls `app.set_context(sem_dataset="LOT01_grid")`, then `app.wait_idle()`, then `app.tab("features").test_state()`.

### Look up the job system here

- `semlab/runtime/jobs.py`: the dispatcher thread `_dispatch_main` owns the pool; `_get_pool` (spawn context, BLAS variables, `initializer=_init_worker` at below-normal priority); `_feed` / `_map_item` run a map; `_pool_shutdown`; `win_kernel32()`; `BLAS_THREAD_VARS`; `submit_map(..., on_item_error=)` (posts the "item_error" event), `submit_process`; extras `cancel_key`, `active_jobs`, `pending_events`, `closed`, `JobHandle.kind/superseded/started_at/ended_at`.
- `semlab/runtime/mapcall.py` `call_each(fns, item)`: several functions per item in one process task.
- `semlab/runtime/stall.py`: `StallMonitor(schedule, interval_ms=10, cancel=None)`, `report()`, `format_report`, `timed_samples()`, `report_of(late)`; tests/ui/helpers.py `split_at_switches` splits a stall series at the tab switches.
- `semlab/runtime/demo.py`: module-level fake jobs (`thread_work`, `busy_cpu`, `map_item`, `square`, `fail_on`, `priority`).

Why: pool jobs must be module-level functions (spawn pickles them by name); the demo module is where test jobs live.

Example: a test of cancel uses `semlab.runtime.demo.busy_cpu` as a process job, not a lambda.

### Look up Registry, Features and Alignment here

- `semlab/ui/tabs/registry.py`: sources, files table, scan, `_sem_details` (roles and warnings of the loaded table, and the D-35 group notes under `holes`, at most 3 then "... and N more"), test_state `summary_text`, TEM datasets, `self.unreadable`, image pane `_image_pane` / `_image_details`, `act_image_names` (the Image names dialog), Collections card `act_group_collection` .. `act_delete_collection`; with `semlab/ui/dialogs.py` (`TemMappingDialog`, `TemEditor`) and `semlab/ui/widgets/grideditor.py` `GridEditor`.
- `semlab/ui/tabs/features.py`: TEM overlay `_aligned_spec` + `_across_job(tem=...)`; multiples `_multiples` / `_across_multi_job` / `_map_done` (keeps a map that lands while hidden in `_map_waiting`; `on_show` draws it); `_die_means`; `series_choices`; main tag `_main_and_labels_job`, `_default_show_tem`; D-35 empty cells `feature_holes(groups)`, test_state `holes` / `hole_tips` (the row reads "GLR_BSW_L0 (5 empty)").
- `semlab/ui/tabs/alignment.py`, cards in `self.cards` (status, die, feature, candidates):
  - captions `pos_caption` / `fit_caption` via `_caption`, `_positions(die, detail)`, `_bottom_line`; titles `_short` / `_chart_title` / `_fit_titles` (`TITLES_HEIGHT`);
  - status `_status_job`, `_refresh_status` (waits for no `BUSY_JOBS`), `_status_in`, `_fit_status`, `_size_status_host` (`STATUS_MAX_ROWS`), `_wrap_status_head`; wafer scores `_wafer_score` / `_wafer_chance` (chance from `semlab.data.chance_r2`), `_found_with`;
  - main feature `main_feature_of`, `_main_in`, `act_set_main_feature`, `MAIN_ASK` / `MAIN_WAIT` / `MAIN_WAIT_SHORT`; suggestions `_suggest_job`, `suggest_text`, `act_suggest`, `_suggested` / `_hide_suggestions`, `act_choose_suggestion`; options fold `_opts_shown` / `_fit_opts` (`OPTS_OPEN_HEIGHT`);
  - charts under the status card on a short tab: `_status_over_charts`, `_fit_charts_under_status`, `over_note`; the In use line "R2 pooled over N dies" from `in_use["n_dies"]`;
  - `act_align_all`, `act_use_pooled`, `act_assign_tem_wafer`; anchors `resolve_here`, `is_old_spec`, `_wrap_in_use`, `best_note`; own best `_own_best`, `_own_best_job`, `_use_own_job`, `_undo_own_job`, `act_use_own_best`, `act_undo_own_best`, `_own_next`, `_fit_own_btn`.

Why: the three data tabs share the project layer and the widgets; a status, caption or fold already exists in one of them more often than not.

Example: the Own best column cut to "Row 7, f..." at 1280 is `alignment.py`'s status table (`_fit_status`, `fit_columns`), not a new widget.

### Look up Model, Experiments, Predict and Models here, with D-34 and D-36 in the window

- `semlab/ui/tabs/model.py`: layout `_build_setup` (scrollable `setup_canvas`, `_fit_setup`), `_build_results`, `_build_charts`; a run `act_run` -> `_tables_built` -> `_next_step` -> `_step_prepared` -> `_try_finish` -> `_step_saved` -> `_compared` / `_run_done`; `_draw_page` keyed by `_drawn`, `on_show`; pool "Enters as" `_enters`, `act_align_feature`, `act_set_keep_main`, `act_set_alpha_by`; notes `_notes_shown` / `_fill_notes` / `act_show_notes` (`NOTES_OPEN_HEIGHT`, `RESULT_BODY_MIN`); short-tab lines `_set_line` / `_fit_line` / `_line_tip`; Result switch `RESULT_TWO_MIN`, `_fit_result`, `act_set_result_chart`, `result_switch` (test key `result_charts`); parity legend fold `_parity_legend_folds`, `_parity_resized` (test_state parity "title" / "px"); training `_fill_train` / `_fit_train` / `act_set_wafer_use`; wafer curve `act_run_wafer_curve` .. `_draw_curve`; `act_register_model`.
  - Load settings: `act_load_settings`, `_finish_load` (ticks the pool once prep and facts are in; `load_missing`, `load_text`; `run_alone` for D-36's "alone" rerun).
  - D-34: `act_set_prune`, `_place_prune`, `prune_label` / `_fit_prune_note`; the run config sends `"prune"`.
  - D-36: `setup["nested_rank"]` (sent as `nested_rank` with every run), `ref_row` and `act_use_reference` (the red "does not beat the main feature" line and its action).
  - Image sets: `act_set_image_set`, `_reload_image_sets`, `_img_wanted` in Load settings.
- `semlab/ui/tabs/model_jobs.py`: readiness, scheme_plan, build_tables (`image_set=`, `pool=`), prepare_run, finish_run, view_of (views "prune_note", "reference"), compare, combinations, permutation, export_fold_csv, `SCHEME_QUESTION`, `prepare_wafer_curve` / `finish_wafer_curve`, `group_label`, `ALPHA_BY`; folds `FOLD_TITLES`, `fit_fold_columns`, `fold_table_last_selected`; D-36 `reference_words(rc)`; image sets `image_set_job`, `image_readiness` (`MAX_MISSING`), `join_image_set`, `image_record`.
- `semlab/ui/tabs/experiments.py`: `_list_job` / `act_reload` (through `when_ready`), `act_select`, `act_predict`, `_model_in`, `_open_alignment`, list fold `_fit_list` / `act_show_runs` (`LIST_FOLD_HEIGHT`), `act_register_model`, `_registered`; detail pages drawn on show (`_draw`, `draws`); notes saved by debounce "save", `_flush_notes`; compare mode; D-36 `act_use_reference`, `_settings_in(s, alone=)`; its Model column comes from `models_jobs.experiment_models`.
- `semlab/ui/experiments_jobs.py`: `list_job`, `search_text` / `matches`, `order_runs`, `detail_job` (summary, parity, selection, folds, settings, data; the Settings page's lines from `_settings_lines`, among them "Pruning after auto (D-34)" and "Ranking for auto (D-36)"), `compare_job` (`Differs` cells), `update_job`, `parse_tags`, `finite_json`, `export_job`, `delete_job`, `settings_job` (what Load settings reads), `_reference`.
- `semlab/ui/coefwords.py` (`coef_tip_lines`, `coef_bars_tip`: "Coefficient per 1 SD" words); `semlab/ui/widgets/onerender.py` `OneRender(chart)` (title, labels and data in one render; it writes Chart's private `_title_text`, `_xlabel`, `_ylabel`).
- `semlab/ui/widgets/predict.py` `PredictPage` (`set_model`, `act_set_target`, `act_predict`, `act_select_wafer`, `act_set_page`, `act_set_filters`, `act_sort_output`, `act_save_output`, `act_cancel_save`, `act_open_folder`, `act_open_alignment`, `act_show_notes`, `page_state`, `output_frame`) and `FrameRows`; jobs in `semlab/ui/predict_jobs.py` (`model_info`, `predict_job`, `save_output_job`, `score_parts` / `score_line`, `summary_text`, `frame_columns`, `Refused`).
- `semlab/ui/tabs/models.py` (list card `list_table`, `act_select`, `_list_clicked`, `act_set_per_line`, `act_set_names`, `act_set_version_note`, pages Formula / Coefficients / Versions / History / Predict; test_state and actions in its docstring) with `semlab/ui/models_jobs.py` (`registry_of`, `list_models`, `read_model`, `formula_job(per_line, names)`, `layout_formula`, `_split_terms`, `csv_names` / `csv_names_job`, `check_job`, `diff_job`, `history_job`, `register_job`, `stage_job`, `rename_job`, `delete_job`, `note_job`, `export_job`, `coefficients_csv_job`, `version_model_info`); `semlab/ui/widgets/register.py` (`RegisterDialog`, `open_register(app, exp_id, exp_name, on_done, answer)`) publishes the bus event "models".

Why: Predict is one page used by two tabs, and each tab keeps its job functions in a module of their own; a change made in a tab when it belongs in the page or the jobs module is made twice.

Example: a new filter of the prediction output goes into `PredictPage.act_set_filters` and reaches Experiments and Models at once; a new line of the Experiments Settings page goes into `experiments_jobs.settings_job`, not the tab.

### Look up the Images tab and image sets here

- `semlab/ui/tabs/images.py` `Tab`: Folders and Extract on the left, pages Images and Feature sets on the right; its docstring lists every test_state key and test_action name. `PHOTO_RECENT` (160), `THUMBS_EVERY_MS` (the scroll throttle, `_range_changed`); a stored channel is folded with `semlab.data.fold_channel` (D-37).
- `semlab/ui/images_jobs.py`: channel words `channel_label` / `channel_labels` / `channel_tip` / `channel_order`, `folder_label`; `overview_job`, `sites_job`, `set_wafer_job`, `site_channels_job`; viewer `view_load_job`, `stretch` / `stretch_job`, `contrast_words`, `site_info_job`; Extract `extract_items`, `assemble_job`, `save_set_job`, `unique_name` / `next_set_name`; sets `set_info` (through `ExperimentStore.image_feature_set`), `settings_words`, `sets_job`, `users_of_set` / `users_job`, `delete_set_job`, `pc_job`, `site_table_of_set`.
- Widgets: `semlab/ui/widgets/thumbgrid.py` `ThumbGrid` (virtualised; `_release_row` blanks a hidden slot's image), `rangeslider.py` `RangeSlider` (two-ended contrast), `imagenames.py` `ImageNamesDialog` / `open_image_names(app, answer)` (also opened from the Registry).
- Image sets in a run: model_jobs.py (above); `semlab/ui/predict_jobs.py` `_join_images` and the refusals of rows without images.

Why: the Images tab spans a tab, a jobs module, three widgets, the Model tab and Predict; a change to how a set joins a run touches model_jobs.py and predict_jobs.py, not images.py.

Example: the readiness line "Image set bse-sample: 24 of 24 training dies have images" is `model_jobs.image_readiness`; the refusal "No site of LOT02_grid has images of the set bse-01" comes from `predict_jobs._join_images`.

### Look up the project layer and the shared widgets here

- `semlab/ui/project.py`: `open_project`, `context_choices`, `prepare_table` (collections load with `features="union"`), `Prepared`, `TableCache`, `TemCache`; collections `pair_alignments`, `resolved_alignments`, `member_ids`, `collection_key` / `ALL_SEM_KEY` / `is_collection`; words `carearea_text` / `carearea_name`, `group_words` / `group_tip`, `group_labels`, `ENTERS_WORDS`, `enters_of`; main feature `main_feature_of`, `main_read_job`; die form `xy_label` (D-23).
- `semlab/ui/widgets/`: `card.py` (`Card`, `body`, `head`, `actions`, `paint`, `grid_card`), `virtualtable.py` (`compute_view`, `ColumnSource`, `Column(tint=, color=)`, `TINT_BG`, `rows_as_tsv`, `_to_clipboard`, `_rebuild_items`, `fit_columns`, `select`), `jobs.py` (`show_details`, `to_clipboard`), `searchlist.py` (`check_visible`, `check_range`, `extra2_title` / `on_extra2`), `contextbar.py` (`_wrap_empty`), `statusbar.py` (`set_message(details=, title=)`, `open_details`), `toast.py` (`MAX_LIVE`), `segmented.py` (`Segmented`, `reflow(width)`), `splitter.py`, `tooltip.py` (`ellipsize_middle`, `Tooltip`).

Why: every tab reads the project through these functions and draws with these widgets; a fix in a widget reaches every tab.

Example: an amber cell in a table is `Column(color=...)` in `virtualtable.py`, as the Predict output's Outside column does.

### Look up test helpers and fixtures here

- `tests/ui/helpers.py`: `pump`, `background_root(size)`, `background_subprocess_kwargs(env)`, `idle_lateness(root, seconds)` (with `cpu_pct`), `check_budget`, `CPU_LOADED_PCT`, `TempHome` (`SEMLAB_HOME`).
- `tests/ui/fixtures.py` `make_project(folder, line=True)`; `tests/ui/test_tabs.py` (`ProjectApp`, `RegistryTest`, `FeaturesTest`, `AlignmentTest`, `MainFeatureTest`, `NoTemInThisCsvTest`, `StallWithRealJobsTest`, `CloseEarlyTest`); `tests/ui/test_background.py` (`CloakedRootTest`, `FallbackTest`, `FirstWindowForegroundTest`); `tests/ui/test_tkthread.py` with the child `_tk_cycle_child.py`; `tests/ui/test_model.py` (`ModelApp`, `SetupTest`); `tests/ui/test_predict.py` (`PredictApp`, `PredictTest`, `LargeOutputScrollTest`); `tests/ui/test_models.py`; `tests/ui/test_app.py` `FirstSizeTest`; `tests/ui/test_card.py`; `tests/ui/test_model.py` `LatencyTest` (the stall during a model run); `tests/ui/test_experiments.py` `ExperimentsTest` (test 7 reopens the App with 2,000 runs); `tests/ui/test_images.py` (`ImagesApp`, `ImagesTabTest`, `LargeGridTest` on 20,000 names, `ThumbGridCentredTest`, `CoefWordsTest`); `tests/ui/test_tabs_e.py` (`TabsETest`, one App for D-35, D-36, plot / interface size and the three-jobs stall test, about 27 s).
- `tools/bench/app_driver.py` (qa's) starts `python -m semlab` with a Tk hook; start it with `background_subprocess_kwargs()`.

Why: a fixture built for the test misses what `sample_data/` holds (a collection of csv, awkward files, 11 TEM csv); use the fixture for unit tests and the real data for the walk.

Example: a tab test subclasses `ProjectApp`; a Predict test subclasses `PredictApp`.

### When you add a tab, grep tests/ui for tab counts before running the check

A tab is one `TabSpec` in `semlab/ui/tabs/__init__.py` `TAB_SPECS` and a module with a class `Tab(TabBase)`. Tests count tabs in places: grep `tests/ui` for the count before the first check, and derive it from `len(TAB_SPECS)` where you touch it.

Why: Models became the seventh tab in W3-ui-models and the first check run failed in tests/ui/test_app.py, which hard-coded six (`[True] + [False] * 5`).

Example: `grep -rn "\* 5\|n_tabs\|six" tests/ui`; test_app.py now reads `[True] + [False] * 6` ("seven tabs since W3-ui-models").

Lessons: L-124

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: the full lesson of the last rule (L-124); the map itself cites no lesson (D-62).
