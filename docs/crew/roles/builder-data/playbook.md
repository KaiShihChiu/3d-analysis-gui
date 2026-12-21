# crew-builder-data playbook
Curated by the role, approved by the main. Keep it under 150 lines: only what every run needs at its start. Where a feature lives goes under the handoff's `## Discovered`, and the steward folds it into the role's feature skill.

## Area
- `semlab/data/` (loaders, positions, alignment search, modelling table, images, table cache, sqlite
  Workspace) and its tests `tests/data/`. Public API = `docs/spec/contracts.md` section 1, exact:
  builder-ui codes against it blind. No tkinter, no import of semlab.ml/plot/runtime/ui.

## How to verify
- Whole area: `.venv/Scripts/python.exe checks/builder-data.py` (static scan for Python 3.8 and
  allowed imports, then `unittest discover -s tests/data -t .`). Must end `OK (builder-data)`.
- One module while working: `.venv/Scripts/python.exe -B -m unittest tests.data.test_align` (also test_semcsv,
  test_features, test_tem, test_dataset, test_images, test_cache, test_store, test_pipeline, test_scale, test_project,
  test_levels, test_names, test_wafer_by `[wafer_by ...]`, test_meta_filter `[where]`, test_scope_rows `[scope ...]`,
  test_image_link `[W8 site]`, test_placement `[W8 ...]` (`placed`), test_refined / test_proof / test_pos_features `[W8 ...]` (`placed_approx`)).
- Names (D-15, D-16): test_names `[names]` (5,000 files, 1 s); `synth.renamed_sem` / `renamed_name_map()`: `renamed/`.
- Project alignment and chance level (D-9, D-10): `tests/data/test_project.py` prints `[W2c only=]`
  (full vs one-row search) and `[W2c reuse]` (LOT03 own best vs inherited row 7); `synth.project_csvs()`
  gives LOT01_grid, LOT02_grid (same row profile, own noise) and LOT03_fewer_rows (rows 2..29).
- Anchors (E-140): `tests/data/test_anchor.py` prints `[anchor a..d]` (a collection and members of other
  extents, a member lacking the row, qa's per_wafer preset via `tools.synth`, sample_data all/LOT01/LOT02).
  `tests/data/test_output_rowcol.py` (E-155) prints `[rowcol a]` / `[rowcol d]`: member output files vs alone.
- Groups with holes (D-35): `tests/data/test_group_missing.py` prints `[D-35 one]` / `[D-35 stored]`. Any change
  to `location_groups`: run the scratch-style comparison of old vs new groups on every fixture (synth frames,
  project_csvs, sample_data, tools.synth small/medium/real/per_wafer/per_wafer_edge, one csv and All).
- Levels (D-12): test_levels `[levels]` (predict positions='all', 3 s); model rows == predict series rows with TEM.
- Scale (D-8: 600 x 50 dies): test_scale `[scale] ...` (search per TEM case, frame steps, table, no-relation R2);
  budgets search 0.5 s, 600 vs 600 2 s, table 3 s. Quote those lines in the handoff.
- Speed: the check prints `[speed] ...` (`SEMLAB_ASSERT_SPEED=1` asserts). Warnings: `python -B -W always -m unittest discover -s tests/data -t .`, grep "Warning": keep zero.
- Alignment truth: `tests/data/synth.py` builds frames after data-formats.md section 4 (pitch 10 x 12, groups A 2x6 /
  B column of 4 / C one point, a shaped TEM profile); `tem_variant(tem, kind)` gives the forward / reversed / short
  (+1) / long (-1) cases; `make_data(sites="die"|"multi"|"group")`. `synth.Real("grid"|"line", relation=, jitter=)`
  is the `real` preset (66,050 rows, numpy, < 0.1 s); grid 30 x 20 (D-13); `Real.case(name)` gives the TEM cases of
  data-formats "The real preset" (grid_row +2, grid_col +3, grid_long -2, ..., line_*) with their expected spec.

## Conventions
- Canonical column names come from `semlab/data/schema.py`; never spell new ones.
- Long functions take `cancel`, `progress` callables; use `errors.check_cancel` and
  `errors.ProgressThrottle` (<= 20 calls/s, last call forced).
- Vectorise over rows (numpy bincount / pandas groupby / merge); Python loops only over dies,
  candidates, features, files or TEM rows.
- Empty input returns the documented type with its columns (helpers `_empty_*` per module).
- Workspace: one sqlite connection per thread (`threading.local`), `isolation_level=None`, every write
  in `with self._write() as con:` (BEGIN IMMEDIATE ... COMMIT); sqlite errors become WorkspaceError.
- Files written for other readers go through a temp file + `os.replace` (cache pickles, thumbnails).

## Gotchas
- Grid tolerance is the gap rule of contracts 1.3 (`features.gap_tolerance`), plus a cap: a split may
  not give more clusters than one (die, care area) has points; else near-equal jitter values win the
  largest-ratio test. Ratio threshold 4, or 2 when the gap medians differ 16x (the pooled 600-line has
  ratio 2.6), or any ratio, medians 16x, clusters = positions (`GAP_RULE` 2, in the facts names: one line wafer
  in one care area). Unresolvable: one die, both care areas, 0.015 line with jitter 0.005 (1 x 1200); csv of two
  layouts stacked (31 x 2): group note `LAYOUTS_DIFFER`, the facts' points refuse the search (W6).
- With two pairs per die the centred correlation is always +-1: overlaps under max(min_pairs, 3)
  positions are not candidates.
- On ONE die the best wrong candidate reaches R2 1.0 at 3-4 pairs and ~0.7 at 12 (test_scale prints
  it); pooled over 24 dies it stays under 0.15. by_die and die= searches are weak at small k.
- The search sums come from `_score_offsets`: strided window views (as_strided, no copy) and batched
  matmul; fancy-index gathers were 3x slower (1.95 s vs 0.57 s for 600 vs 600, every offset).
- A raw pooled slope cannot tell forward from reversed when dies differ; Candidate.slope is the
  within-die slope and slope_sign filters on it.
- Chance level (`align.chance_r2`): one die with 6 pairs over 1900 candidates needs R2 > 0.99, so a
  shuffled die scoring 0.95-0.99 is correctly undetermined; a D10 test must pick a seed and assert both
  `best.r2 > 0.9` and `< r2_chance`. Adding by_die columns breaks test_align's exact column list.
- A new table: add `CREATE TABLE IF NOT EXISTS` to SCHEMA; reopening an older workspace creates it.
  A changed CHECK or column of an existing table needs `Workspace._migrate` (the sqlite table rebuild
  with foreign_keys OFF, ids kept) and a test that rebuilds the old table and reopens.
- A SEM csv whose key headers are not named yet sniffs as TEM by its DIE_X/DIE_Y pair; `sniff_csv`
  calls a wide table whose dies repeat in the preview `other_csv` (W2f).
- Pickled SemTables: a new SemTable field needs `LOADER_VERSION` bumped, else old pickles lack it.
- `executescript` commits first: run the schema outside `_write()`.
- Die column guess (contracts 1.4, W2d): `_all_die_labels` refuses a numeric column and any column
  with one value reading as a plain number; `parse_die_label("2.5")` is (2, 5) since W2d (only a
  named or mapped die column reaches it).
- by_die `determined` is a per-die level over candidates, not over dies: on shuffled TEM about 5 % of
  dies pass by luck; never assert none.
- Two csv of one name are datasets `X` and `X (2)` (walk order). Timings vary 2-3x while others run: 2x margins.
- Care areas (D-27, D-29): every alignment method and tem_coverage take `carearea=None` (the only one,
  else DataError); the builders and the search refuse a frame with two care areas or `@` names. Group
  keys are the same on every care area, so the care area must be in each stored key. Spell care areas,
  lots and wafers through `schema.normalize_carearea` / `normalize_wafer_text`; sort with `sort_careareas`.
- Collections (D-25): `load_sem_collection` stacks members (SOURCE, SOURCEID); `location_groups` on a
  frame with SOURCEID compares masks member by member, so a member lacking a feature keeps the group key.
  Its SOURCE, LOTID, WAFERID, CAREAREA are categorical: every groupby and pivot_table in semlab/data
  passes `observed=True` (all 32 since W3-data-observed); `tests/data/test_observed.py` compares each
  aggregating function on categorical vs text keys and must be run under `.venv` to mean anything.
- Two pandas: `py -3.12` has pandas 3 (copy-on-write: `to_numpy()` can be read-only; categorical groupby observed by
  default); `.venv` (3.8) pandas 2.0.3 adds unobserved categorical combinations as size-0 groups: run both.
- Refined points (D-53, `refined.py`) and position features (D-50 C, `posfeat.py`, schema 13): IMG_DX/IMG_DY and every
  `schema.is_position_feature` name are riders BY NAME (a csv's own such column too); key `<key>.img<sig>` (`_image_state`);
  joined in `_load_sem_keyed` only when the care area's proof holds (D-51, `placement_accepted`; else a warning).
- Feature or column of the file (D-33): `load_sem_csv(roles=None)` proposes from 500 rows and decides over
  the whole file: feature when numbers >= text among filled cells (`schema.text_cells`; -999, blank, NA
  words are not filled; booleans are text); a feature's text cells are NaN with one "Feature X: n cells
  hold text (data row N: ...)" warning. Roles given are kept as they are. `sem_dataset.roles_source`
  ('scan'/'user', schema 5) tells `Workspace.load_sem` whether to pass the stored roles (user) or None
  (scan; stored roles then follow the load). No filled cell: a feature, written back by the inference
  output (which leaves out only features with a value in the rows written). Never call the rule the owner's.
- ROW/COL are ordinals inside one frame's extent (E-140): never store or compare them across frames. A
  series spec carries `SeriesAnchor` (die-relative line/start/step/tolerances, from `PositionGrid.origin_x/y`,
  which `position_grid` reads back only when the points carry WAFERXREL/WAFERYREL); every use on a grid goes
  through `resolve_spec` (builders: `dataset._on_grid`). Anchors are outside equality: group specs by
  `to_json()`, never as dict keys. XLOCAL/YLOCAL are min-shifted per frame: compare row_coords(), not centres.
  Which numbers where (E-155): build_predict_table's ROW/COL are the frame's (the UI draws them, inference
  joins on them); the inference output's are each member csv's own grid (`inference._own_cells`, per member
  add_local_coords + position_grid per aligned group, +1.2 s at 20 csv), as in that csv's output alone.
- Group membership (D-35, `features.GROUP_SHARE` 0.9): per csv, exact buckets largest first; a bucket joins a
  group it covers >= 90 % (<= 10 % outside, every member still >= 90 % of the union) unless the rows it lacks
  or adds are filled by a bucket measured apart (a code column on every row). Then member by member (D-25).
  Holes are said in `LocationGroup.notes`; the builders copy them into report["warnings"].
- Member facts (W3-data-member-facts): every collection load reads a member summary, and a `dies=` load reads
  each member's whole groups and grid, from `tables/facts/` (keyed by the table key plus care area, features,
  wafer-rule drops, GROUP_SHARE and the gap constants). A change to `_MemberFacts`/`_WholeFacts` or their
  meaning bumps `store.FACTS_VERSION` (not LOADER_VERSION); prove it with tests/data/test_few_dies.py and an
  old-vs-new comparison of the loads on every fixture (a scratch copy of the old semlab).
- Keys files (W3-data-status-time): `facts/<table key>.keys.pkl` (`_MemberKeys`, own `KEYS_VERSION`) = a member's first row per
  (die, care area), KEY_COLUMNS + SRCROW; tem_coverage reads only these. Other loads write a missing one; tem_coverage rebuilds a bad one.
  So are `.meta.pkl` (`_MemberMeta`, META_VERSION; meta_values) and `.dies.pkl` (`_MemberDies`, DIES_VERSION; tem_coverage(where=)).
- Rows condition (D-48): `where=` applied before anything is computed, after the wafer rules; `collection_facts(where=)` are the kept
  rows' facts (own file, `facts.where`); frames carry it in `attrs[rows.WHERE_ATTR]`. Facts, plan, rows or points of another condition
  (every row's included, the old D-44 path) raise `ConditionError` (DataError + ValueError; W6-data-where-tidy). `inference_output(where=)` writes the kept rows only.
- Collection facts (W3-data-align-facts, `collfacts.py`, `Workspace.collection_facts`): the stack's pitch, shift,
  groups and every grid with its clusters' lower bounds; `facts/collection.<hash>.pkl`, own
  `COLLECTION_FACTS_VERSION`. The `dies=` guard checks the kept stack against them exactly, anchors included
  (`_anchors_resolve_alike`): kept dies on one die row cannot measure the pitch, so anchored specs miss there.
  Test fixtures with anchored specs (`aligns_for` anchors them); an unanchored spec hides that class.
- Carried local frame (W3-data-collection-plan, E-260): a few-row `dies=` frame carries the facts' pitch and shift in
  `df.attrs[features.LOCAL_FRAME]`; add_local_coords and die_origin (the grid's origin) read it, so one die row
  resolves anchors. pandas drops attrs on `merge`: never merge a frame before its grid; `inference._own_cells` pops it.
- Builders with facts (W3-data-facts-grid): `build_model_table/die/predict(..., facts=)` take XLOCAL/YLOCAL, groups
  (`groups_for`, copies) and automatic grids from CollectionFacts, nothing from attrs; `load_sem_collection(dies=, facts=)`
  then keeps the dies' rows only (no guard). The facts build's group grids come from `_location_groups(grids=)`.
- Plan (D-39): `Workspace.collection_plan` = CollectionPlan over CollectionFacts (v2: union, roles, files, n_dropped,
  drop_wafers); `load_sem_member` = one member as the stack holds it. members.py's private names stay until builder-ui switches.
- Predict path (W3-data-predict-time): `build_predict_table` leaves `table._placed` (not a field) for its own frame;
  `inference_output(predict_table=)` reads it only for that frame object. Joins there go on die numbers (`inference._die_ids`).
- Wafers (D-41, D-45, W5): a collection is `wafer_by` 'dataset' (default; WAFERID = csv name, `name:id` for a csv of
  several, WAFERID_CSV kept) or 'ids' (today's rules). TEM reaches a collection only through `Workspace.tem_for`; tests
  of the ids rules pin `synth.by_ids(ws)`, others pass raw TEM through `synth.on_collection(ws, tem)`. The data suite
  runs near the check's limit (346 s at W14-data-suite-time): qa presets come from `synth.fixture_tree(preset)` (one tree a process);
  a module that reads trees says `load_tests = synth.prefetching("preset", ...)` (child processes write them at once; the
  loader calls it for a module loaded by name or discovery only); a per-wafer test copies the scanned workspace with
  `synth.workspace_copy(preset, dest)`; per-test times: a timing runner in scratch (`unittest` result class), never by guess.
  One csv alone (W5-data-single-csv) is the collection id `-dataset_id` (`one_csv_collection`, ALL_SEM's rule):
  `load_sem_dataset`, `tem_for/tem_coverage(dataset_id=)` and `alignments()` spell wafers so; `load_sem` keeps cells.
- Units (W11-data-mixed-units, E-594): a collection compares positions in one unit. `Workspace._unit_factors` gives
  {dataset id: factor} (1000 for mm among um): the units kept with every member's placement, else each csv's die pitch (keys
  file; a ratio within 0.25 of a power of 1000 in log10); a member with no measurable pitch is read as written and the words
  say so. Applied where a member joins the stack (`_scale_positions`: WAFERXREL/YREL/RADIUS, IMG_DX/DY; not in keys reads), in
  `collection_die_rows` and `load_sem_member` (from `facts.unit_scale` / `plan.unit_scale`); the member's own table, its
  facts and caches stay in its unit. In the facts name only when a factor is not 1. Test: tests/data/test_mixed_units.py.
- Site rows (W15-data-grid-rows): `site_positions(group=None)` is every row of the site, a site-average point included (its own
  one-point group, ROW 0 / COL 0 of that grid: it joins row 0 / column 0 of the structure's labels). `group=STRUCTURE_GROUP` (or a key; never name it STRUCTURE: schema's TEM column constant) is
  one structure group's rows (most points); the same `group=` on placed_site, propose_scales, refined_points / site / lines_site.
  Stored refined points are keyed by SRCROW, so a set reads over either row set. Test: tests/data/test_site_group.py.
- D-31: every feature of the care area enters the tables (`report["enters"]`: structure, site,
  site_mean); the STR builders raise DataError without an aligned group. Model rows ==
  predict rows with TEM is held for the site joins too (test_enters).

## Rules I always follow
- rewrite handoff.md every run; claim nothing without an artifact; run checks/builder-data.py once before hand-back and quote its last lines
- a contract difference goes under `## Requests` as `- to main: ... => done when: contracts.md says the same`
