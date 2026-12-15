---
name: lessons-builder-data-data-code-map
description: Use when you need to know which module of semlab/data or tests/data holds a feature, before you search for it.
---

# data-code-map

semlab/data has thirteen modules and many private helpers that the contract does not name. Searching for them each run costs context; this map says where they are (names checked against the code on 2026-12-15: LOADER_VERSION "6", SCHEMA_VERSION "5"). Keep it current: a run that moves a feature says so under `## Discovered`.

## Do first

- Reading text: `schema.py` (`to_float`, `text_cells`, spellings), `_csvio.py` (encoding, delimiter, head), `semcsv.py` (SEM load, roles decision), `tem.py` (TEM, die labels).
- Positions and groups: `features.py` (grids, anchors' origin, `location_groups`, `die_aggregate`).
- Alignment: `align.py` (search, `AlignmentSpec` + `SeriesAnchor`, `resolve_spec`, `suggest_main_feature`).
- Tables: `dataset.py` (builders, `report["enters"]`, `_on_grid`); output: `inference.py`.
- Workspace: `store.py` (schema 5, collections, care areas, roles flag, main feature); cache: `cache.py`.
- Fixtures: `tests/data/synth.py`; one test file per feature (list below).

## Rules

### Look up text reading, loaders and the cache here

- `semlab/data/schema.py`: `to_float` (the one text-to-number reader; normalises only failed non-ASCII cells), `normalize_number_text`, `MINUS_DASHES`, `NA_TEXTS`, `text_cells` (above `_is_numeric_column`; booleans are text), `SOURCE`, `SOURCEID`, `SRCROW`, `normalize_carearea`, `normalize_wafer_text`, `map_text`, `carearea_sort_key`, `sort_careareas`, `NameMap`, `ROLES`, `match_roles`, `_norm_key`, `N_TEM`.
- `semlab/data/_csvio.py`: `read_head(path, n_rows)` (columns, delimiter, encoding, preview) shared by semcsv, tem and inference.
- `semlab/data/semcsv.py`: `RESERVED`, `sniff_csv`, `_dies_repeat` (the TEM-vs-SEM guard), `detect_roles`, `load_sem_csv` (the D-33 decision block after the read loop: `counts`, `moved`, `fixed_meta`), `_convert_chunk` (returns keys + fixed meta + SRCROW, n_drop, {column: `_ColumnPart`}), `_read_column` (per-chunk counts, factorize path), `_usable_roles`, `SemTable` (`sources`, `files`), `LOADER_VERSION`.
- `semlab/data/tem.py`: `load_tem_csv`, `sniff_tem_csv`, `guess_tem_mapping` (wraps `_guess_tem_mapping`), `_all_die_labels`, `_numeric_share`, `parse_die_label`, `format_die_label` ("(3, -1)"), `_dash_note` / `_DASH_BETWEEN` (the sniff reason note), `tem_grid_to_long`.
- `semlab/data/cache.py`: `load_sem_cached`, `table_cache_key`, `clear_table_cache`.

Why: the sniffer, the roles decision, the name map and the cache key interact (roles go into the cache key); knowing the files saves a search of the package.

Example: whether a column with late text is a feature is decided in `semcsv.load_sem_csv` after the read loop, with `schema.text_cells`; `sniff_csv` only proposes.

### Look up positions, grids and alignment here

- `semlab/data/features.py`: `gap_tolerance`, `add_local_coords`, `PositionGrid` (`origin_x`, `origin_y`, `has_origin`, `row_coords()`, `col_coords()`), `position_grid`, `die_origin` / `_axis_origin` (after `position_grid`), `LocationGroup` (`kind`, `layout`, `label`), `GROUP_LAYOUTS`, `LABEL_*`, `location_groups` (layout per (die, site)), `_source_buckets` (member-by-member masks), `features_in_carearea`, `label_groups`, `check_one_carearea`, `die_codes`, `die_aggregate`, `series_table`.
- `semlab/data/align.py`: `SeriesAnchor`, `ANCHOR_SHARE`, `AlignmentSpec` (`anchor` with `compare=False`, `anchored`, `label()`, `place_label()`, `to_json` / `from_json`), `_coord_text`, `_series_coords`, `_coords_from_cells`, `_anchored`, `_anchor_at`, `anchor_spec`, `resolve_spec` (after the dataclasses); `search_alignment` (`spec_at`, per-series `coords_of`), `_score_offsets`, `MIN_OVERLAP`, `TIE`, `CHANCE_ALPHA`, `chance_r2`, `BY_DIE_COLUMNS`, `alignment_pairs` (resolves first), `suggest_main_feature`, `SUGGEST_COLUMNS`, `ONE_CELL`, `resolve_alignments` (file end).

Why: the ranking breaks R2 ties within `TIE`, and anchors are outside equality, so a test comparing specs or ranks needs to know both.

Example: placing a stored spec on another frame is `align.resolve_spec(spec, grid)`; the user-facing text is `spec.place_label()`, the grid's own numbers `spec.label()`.

### Look up model tables, the inference output and the workspace here

- `semlab/data/dataset.py`: `LEVELS`, `ENTERS`, `_is_structure`, `_enters_report`, `_site_join`, `_site_words`, `_need_anchor`, `_before_anchors`, `_unplaced`, `_on_grid` (resolve + cells + warnings), `_sem_points`, `_by_spec` (list of (spec, wafers) by `to_json()`), `_norm` (keys to text), `_GroupData`, `_die_sites`, `join_site_features`, `build_model_table`, `build_die_table`, `build_predict_table`.
- `semlab/data/inference.py`: `inference_output`, `write_inference_csv`, `APPENDED`, `_read_text`, `_check_stamp`, `_own_cells` (each member's own ROW/COL; before `_row_predictions`), `_row_predictions` (pairs rows, keeps `owner`, resolves specs), `with_values`, `_has_number`, `other_feats`.
- `semlab/data/store.py`: `SCHEMA_VERSION` "5", `SCHEMA`, `FILE_TABLE`, `IMAGE_TABLE`, `ALIGNMENT_TABLE`, `PROJECT_ALIGNMENT_TABLE`, `MAIN_FEATURE_TABLE`, `UNKNOWN_CAREAREA`, `ALL_SEM`, `USER_KINDS`, helpers `_same_number`, `_wafer_text`, `_dies_text`; in `Workspace`: `_migrate`, `_migrate_careareas`, `_migrate_feature_column` (also adds `roles_source`), `load_sem` (passes 'user' roles, stores 'scan' decisions), `_roles_hand_set`, `set_sem_roles`, `set_file_kind`, `_upsert_file`, `summarise_sem`, `_prepare_values`, care-area helpers `_dataset_careareas`, `_pick_carearea`, `_sem_carearea`, `_project_carearea`; alignments `save_alignment`, `alignment_rows`, `save_project_alignment`, `project_alignment_rows`; main feature `set_main_feature`, `main_feature`, `main_features`; collections `_members`, `sem_collections`, `create_sem_collection`, `set_sem_collection`, `delete_sem_collection`, `load_sem_collection` (`not_feat`), `collection_careareas`, `collection_alignments`, `tem_coverage`, `append_tem_values`, `guess_tem_wafer`, `wafers`.
- `semlab/data/images.py`: image name patterns (`parse_image_name`, `suggest_image_pattern`, `DEFAULT_IMAGE_PATTERNS`).

Why: the workspace methods outnumber the contract's list; a method that already exists is easy to write twice.

Example: a default care area for the project is `store._project_carearea` (union over all non-missing SEM csv, summarising what is missing).

### Look up fixtures and tests here

- `tests/data/synth.py`: `GRID_ROWS, GRID_COLS = 30, 20`; `Real` (`case("grid_row" | "grid_row_reversed" | "grid_col" | "grid_long" | "grid_row_2dies" | "grid_row_full" | "per_die")`), `project_csvs()`, `RENAMED_KEYS`, `renamed_sem`, `renamed_name_map`.
- `test_tem.py`: `DIE_FORMS` (61 die-label forms), `_fullwidth`, `_uminus`, `TemCsvTest.STYLES` / `_style_csv`.
- `test_collections.py`: `_Base.csv(...)` (one wafer per csv), `_two_areas`, `CareAreaTest`, `GuessTemWaferTest`, `test_collection_alignments_feed_the_builders`.
- `test_observed.py`: `plain`, `text_keys`, `die_set`, `TwoLotCollectionTest`, `SameWaferTwiceTest` (run under `.venv`).
- `test_text_columns.py`: `kinds_frame`, `predict_output`, `FEATURE_KINDS`, `META_KINDS`, `LATE`, `KindsTest`, `OwnerScaleTest`, `HandSetTest`, `StoredRolesTest`, `CollectionTest`.
- `test_anchor.py`: `_drop_a`, `_stack`, `_Extents`, `ExtentsTest`, `MissingRowTest`, `StoredBeforeAnchorsTest`, `PerWaferTest`, `SampleDataTest`.
- `test_output_rowcol.py`: `_alignments`, `_search`, `_prediction` (frame-independent), `_output`, `_files`, `TwoExtentsTest`, `SampleDataTest`.
- `test_inference.py` (`fake_prediction` from ROW/COL, `file_text`), `test_enters.py` (`write_csv(path, coincide)`, the site-average shape), `test_main_feature.py`; older: test_semcsv, test_features, test_align, test_dataset, test_images, test_cache, test_store, test_pipeline, test_scale, test_project, test_levels, test_names.

Why: a new case built from these helpers matches the rest of the suite's geometry; a fresh writer drifts from it.

Example: a two-extent case for anything stored by position is `test_anchor._Extents` (big rows 0..29, small rows 2..29).

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
