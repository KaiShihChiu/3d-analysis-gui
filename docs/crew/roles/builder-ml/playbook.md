# crew-builder-ml playbook

Curated by the role, approved by the main. Keep it under 150 lines: only what every run needs at its start. Where a feature lives goes under the handoff's `## Discovered`, and the steward folds it into the role's feature skill.

## Area
- `semlab/ml/` and `tests/ml/`: RidgeCV under leave-one-group-out validation (LOFO = site, LODO = die,
  LOWO = wafer), feature selection, image features, the sqlite experiment record. Public API is
  `docs/spec/contracts.md` section 2, exact: builder-ui codes against it without seeing this code.

## How to verify
- `.venv/Scripts/python.exe checks/builder-ml.py` (from the repo root): static scan (Python 3.8 syntax,
  allowed imports, no tkinter) then `unittest discover -s tests/ml -t .`. Must end `OK (builder-ml)`.
- One module while working: `.venv/Scripts/python.exe -B -m unittest tests.ml.test_validate`
  (also `test_select`, `test_imgfeat`, `test_experiments`, `test_imports`).
- The tests print the numbers the brief asks for: `[leakage]` R2 per scheme (must stay < 0.2),
  `[group A]` R2 and selection frequency per scheme, `[batched]` max difference, `[timing]` seconds.
- Warnings sweep: `python -B -W default -m unittest discover -s tests/ml -t .` should print none
  (a deprecation warning means an API that older or newer releases lack).
- Scale (contracts 2.2 Scale): `tests/ml/test_scale.py` times 30,000 rows (`[scale]` lines); the
  `forward` budget test runs only with `SEMLAB_SLOW=1` (bash: `SEMLAB_SLOW=1 .venv/Scripts/python.exe
  -B -m unittest tests.ml.test_scale`). A timing on fewer rows does not count.
- Profile one fold: cProfile around `validate._run_fold` on `scale_frame(40)`, sorted by tottime.
- Two levels (contracts 2.2 Two levels): `tests/ml/test_levels.py` prints `[levels]` (the four cells),
  `[levels leakage]`, `[levels DIE]` (DIE run on 50 dies, budget 1 s); frames from
  `frames.levels_frames()` / `frames.die_frame_of()`.
- A test that spawns a pool sets OPENBLAS/OMP/MKL_NUM_THREADS=1 in os.environ first (contracts 2.3).
- Every budget is kept under half its value (D-11: other roles load the machine).
- D-14 (fixed k, per-fold record, combinations, permutation): `test_fixed_k` (`[E13]`), `test_record`
  (`[E16]`), `test_combos` (`[E15]`; 30,000-row timings only with SEMLAB_SLOW=1), `test_permute`
  (`[E17]`), `test_scale.SelectionRecordScaleTest` (`[scale k]`, `[scale record]` overhead < 5 %).
- Combination numbers must equal `run_validation` with selection none to 1e-8: `_check_rows` in
  test_combos reruns rows; keep missing values and fold-constant columns in those tests.
- The tests in the check: 344 tests in 483 s on a shared machine (2026-12-18, with another suite beside; 349 s the run before) of the 780 s limit in `checks/builder-ml.py` (`test_seconds=780`): say it when a run nears it.
  A new slow test goes behind SEMLAB_SLOW. Time the modules before hand-back.
- Every time budget goes through `tests/_timing.py` (E-132): `timed(...)` or one `quiet_baseline()`
  pair per test (each costs 1 s), `check_budget` / `tests/ml/_budgets.check_budgets` (several budgets) as
  the test's LAST statement, so a "budget not shown" skip hides no correctness assert. Never `assertLess(dt, ...)`.
- D-25 (unseen wafers): `test_unseen` (`[D-25 ...]`, `[wafer curve]`), `test_scale.UnseenWaferScaleTest`
  (`[scale D-25]`, `[scale curve]`, `[scale D-30]`); unequal wafers from `frames.wafers_frame((8, 1, 3, ...))`.
- D-26 registry and formula: `test_registry` (`[E19]`: every style through `evaluate_formula` equals
  `predict` to 1e-9, with awkward names); D-30 alpha and D-32 keep/main feature: `test_alpha_main`.
- Alpha at an end of the grid: `test_alpha_main.AlphaEdgeTest` (`[alpha end]`) and `[scale alpha end]`
  in test_scale (main's D-30 case: 5 folds lower/flat, 3 upper/falling, pinned).
- D-52/D-53 placement by profiles: `tests/ml/test_profiles.py` (about 8 s) on qa's `placed` preset, made once a
  process with `tools.synth.make_fixtures(root, preset="placed")` in a temp folder; prints `[profiles scale]`,
  `[profiles pin]`, `[profiles sites]`, `[profiles turn]`, `[profiles approximate]`, `[profiles timing]`.
- D-53 level 3 and the turn by counts: `tests/ml/test_refine.py` (about 12 s) on qa's `placed_approx` preset (E-470's
  lines a to g, 4257 whole structures); prints `[refine whole]`, `[refine wiped]`, `[refine far row]`, `[refine flip]`,
  `[refine blank]`, `[refine turn]`, `[refine best point]`, `[refine moves]`, `[refine timing]` (2048 px, budget 2 s).
- D-51 placement score: `tests/ml/test_placescore.py` (about 20 s; uses test_profiles' and test_refine's fixtures and chains);
  prints `[score truth]`, `[score wrong]`, `[map peak]`, `[map smooth]`, `[map null]`, `[map flip]`, `[score sites]`,
  `[score approx]`, `[score mean structure]`, `[score timing]`; `[score scale]` (30,000 positions) only with SEMLAB_SLOW=1.
- D-50 part C position features: `tests/ml/test_posfeat.py` (about 10 s; uses test_placescore's `areas()` and test_refine's
  chains); prints `[posfeat driver]`, `[posfeat offset]`, `[posfeat jump]`, `[posfeat approx]`, `[posfeat timing]`
  (budgets 2 s / 1 s); `[posfeat scale]` (30,000 positions) only with SEMLAB_SLOW=1.
- The pin's scale (E-521): `tests/ml/test_pinscale.py` (about 7 s) prints `[pin scale approx]`, `[pin scale disturbed]`,
  `[pin scale far row]`, `[pin scale off candidate]`, `[pin scale words]`, `[pin scale timing]`.
- D-58 image recipe: `tests/ml/test_recipe.py` (about 40 s; qa's `fsw_recipe` made once a process, seed `SEMLAB_RECIPE_SEED` default 11): the per-csv job `csvjob.apply_to_csv`, the gate (`gate.py`), the model record and the check at prediction (`recipe.py`), A/B/C (`compare.py`). `SEMLAB_SLOW=1` adds the false-skip rate over five more seeds (about 170 s). Prints `[recipe csv]`, `[recipe gate truth]`, `[recipe cases]`, `[recipe compare fsw]`, `[recipe scale]`, `[recipe false skip]`.
- Owner's scale (D-60: 2000 x 2000, 30 gaps x 76 lines, 90 sites): `tests/ml/test_owner_scale.py` (about 60 s; sites drawn in memory from qa's generator, helpers `draw`, `run_shifts`): the shift sweep (`[owner scale sweep]`, kept to 28 px in y and 45 px in x), a wrong field of view refused, and the freed images (`[owner scale freed]`, `[owner scale peak]`). A scale feature needs a test at 76 teeth, not at 20.
- An image of a site may be a function without argument (`lazyimg.image_of`): every step reads it as a local inside its loop over sites. A new step over sites calls `image_of(s.image)` in the loop and never keeps the array in a list.
- A model's record per care area may carry `pixel_mode` (builder-data's field; `recipe.PIXEL_MODE`); `validate._recipe_fields` keeps it through to_dict/from_dict; absent = unknown.
- Groups of runs (E-589): `semlab/ml/expgroups.py` (tables `experiment_group`, `experiment_group_member`, made beside the old ones on open); `ExperimentStore.save_group/groups/group/group_of/delete_group/delete_effect`, `delete` returns a `GroupEffect` (a group left with one run is dissolved); the UI's old tags "comparison <group>" and `data["pair"]` are read as legacy groups (id None). Tests `tests/ml/test_groups.py` (1 s).
- The image feature that works is a difference: the strip across a line minus a ground ROI beside it (`IMG_x_strip3_minus_dn` r 0.76 with TEM); the plain strip mean follows the file's gain and trend (r 0.40) and loses to the csv's own feature.

## Conventions
- Every fact computed from data (median, mean/std, selection, alpha) comes from the training rows of a
  fold only; the test rows are touched first at prediction. `_fit_steps` is shared by folds and the
  final model, so both paths stay identical.
- [process] functions are module-level, take and return picklable dataclasses; tests run them through
  `ProcessPoolExecutor(mp_context=multiprocessing.get_context("spawn"))`.
- Frames for tests are built in `tests/ml/frames.py` (no fixture files, no `semlab.data`). One
  exception: `test_nested.per_wafer()` builds qa's per_wafer table the product's way (D-45: default wafer
  rule, a wafer is its csv, WAFERID = the csv's name; TEM through `Workspace.tem_for`; builder-data's
  `tests.data.synth.fixture_tree` / `on_collection`). Name a wafer as the collection names it, never
  "LOT|W" from truth.json; pin `wafer_by="ids"` only in a test about the old rule, and say why.
- Pandas/numpy: long-standing APIs only (`np.asarray(s.astype("float64"))`, not
  `to_numpy(na_value=...)`); sklearn: `RidgeCV(alphas=...)`, `alpha_`, `coef_`, `intercept_`,
  `best_score_` only.

## Gotchas
- OpenBLAS threads make tiny LAPACK calls ~100x slower when the machine is busy (one 41x41 solve
  1.08 ms vs 0.01 ms single-threaded). Never call np.linalg per small matrix in a hot loop; use the
  plain-numpy batched Cholesky in `select._chol_solve_batched`.
- Features constant within a die look predictive to a leave-one-row-out score (599 rows of the same
  die vouch for them). Selection scores by leaving whole dies out (`select._GroupLoo`); keep it so.
- Other agents' test runs share the CPU: timings vary about 2x between runs; compare before/after in
  the same session.
- A near-duplicate column ranks together with its twin by |r|: tests on the ranking must expect it.
- In data-formats fixtures one site is one row of group A of one die, so LOFO and LODO give the same
  groups there; use `wide_frame` (two sites per die) to see them differ.
- sqlite connections are opened with `isolation_level=None`; writes use explicit `BEGIN IMMEDIATE` /
  `COMMIT` so the csv artifacts are written before the row commits.
- RidgeCV's exact leave-one-row-out alpha needs one pass over the rows per alpha and subset: no Gram
  trick gives it. Per subset use one small `np.linalg.eigh` batched over the stack (combos._stack);
  every alpha then reads the same projection.
- With large n (leverage < 0.01) a one-feature LOO error is a short power series in the leverage,
  computed from moments in one product (`validate._ridge1`); a dot per moment is slower (BLAS spin).
- Mean-based overhead ratios on a loaded machine move by about 1 point: measure in one process.
- Under LOWO a wafer-constant feature looks predictive to a score that leaves dies out: selection
  leaves wafers out when the training rows hold 3 or more (`validate._selection_units`).
- A variance from sums (syy - sy^2/N) is rounding noise for repeated equal values: compare against a
  relative tolerance, never 0.
- `RidgeCV(alphas=(a,))` raises in sklearn 1.x (it writes `alphas[0]`): pass a one-alpha grid as a list.
- The alpha is chosen by `alpha_by` ('scheme' default, 'rows'); two exact routes to the same errors
  (fit, combination table, one-feature baselines) agree only through `validate._first_min` (ties within
  1e-10). A by-hand RidgeCV reference in a test needs `alpha_by="rows"`; old records read back as 'rows'.
- D-34: auto prunes its top k backwards (`select._prune_backward`). The margin is one standard error of the
  PAIRED per-unit difference against the lowest set, floored at `prune_floor` (2 %), and is the floor
  alone under `PRUNE_MIN_UNITS` (10) units. An unpaired SE over few wafers with offsets threw out a true
  feature. Compare against the old behaviour with `SelectionConfig(prune=False)`; old records read back
  with prune=False. Tests: `test_prune` (`[prune weak]`, `[prune wafer offsets]`).
- Callers may pass categorical keys (semlab.data's collection frame: LOTID, WAFERID, SOURCE, CAREAREA).
  Every groupby passes `observed=True` (pandas 2.0.3 otherwise yields every category product) and key
  labels go through `validate._label_strings`, which labels a categorical by its categories' values.
  E-316: labels are made once per distinct value (`_label_codes` -> (codes, labels), `_join_codes`);
  never a str per row (int64 -> str of 119k rows held the GIL 35 ms; predict_report 164 -> 24 ms).
  `tests/ml/test_labels.py` pins them against the per-row reference.
  `tests/ml/test_categorical.py` pins it, and the groupby scan
  (`docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py`) must stay clean.
- D-36: auto ranks again without each held-out unit (`SelectionConfig.nested_rank`, default True; old
  records read back False = one ranking on all training rows). k goes up the grid stepwise (a larger k
  must lower the error by more than max(paired SE, floor)); pruning is a fixed-order pass repeated
  until a pass drops nothing (`select._PRUNE_REPEAT`; one pass left droppable noise), never a
  greedy best-of-candidates (that searched noise subsets: inner 0.305 -> 0.101, fold RMSE 1.59).
  Tests: `test_nested` (`[D-36 noise]` 20 seeds, `[D-36 real die column]`, `[D-36 per_wafer]`,
  `[e25 repeat]`, `[e25 seeds]`). E25 (tests/e2e/test_e_edge.py) is a fold-level check my check does
  not run: run tests/e2e/test_e_edge.py and test_e_per_wafer.py after any selection change.
- The nested score costs most at few rows x many features (DIE run, 50 dies x 40: auto ~1.2 s vs 0.47
  before; budget raised to 2 s): time that case as well as 30k before building a selection change.
- `ValidationResult.reference_check` flags a model not better than the main feature (or best single)
  alone; stored in model_json and read by `store.extras(id)["reference_check"]` (registry pops it).
- semlab.ml never imports semlab.data (architecture.md; test_imports). The placement arithmetic
  (`semlab.data.placement` place / Placement / site_centre) comes in as an argument (`profiles.arithmetic_of`),
  so every pixel reported is the data layer's; tests import semlab.data to pass it.
- A profile's maximum is not a structure's centre when the structure is asymmetric (qa's pads: 0.8 px off along x
  from a dot on the rim); the middle of the bump's extent at 0.15 of its height is (`profiles.EDGE_LEVEL`).
- An approximate csv (D-53, rows up to half a pitch out) cannot tell its own gaps: a spacing of 1.8 pitches is a gap
  or two rows 0.4 out. Steps are read on the image's peak lines by order with one scale for both axes
  (`profiles._fit_scale`, `_order_lines`); `CsvAxis.steps` from the csv alone is only a first reading.
- Never fit pixels on csv coordinates: the csv is the noisy side. `profiles.one_scale` fits the csv on the lines, and
  even that is 1-4 % off on 6-12 approximate rows; the owner's pixel size is taken within 3 standard errors.
- numpy's cumsum down the rows (axis 0) of a C-ordered 2048 px image takes 60 ms, along them 13: a summed-area table
  sums along, then adds row to row (`placescore._sat`).
- A search's best |r| (the offset map: 8 ways x 1089 offsets) is judged against the same search on shuffled values
  (`OffsetMap.map_chance`, about 0.45 on 96 positions), never one placement's chance (about 0.2).
- `fswlines._comb_search`: candidate offsets come in 2 px steps and one 1 px off costs teeth * (1/tau)^2 (76 teeth: 3.3), more than a comb a pair period off that lost two end teeth (2): the best `COMB_STARTS` candidates are all moved onto their lines and the best moved one wins (E-608). Qa's `_csv_site` knows only sites 1..4 (the probe at `--sites 5` or more fails there).
- Grid refine (W14, E-645): no padded image or FFT cache per site survives its step; every step over sites reads `image_of(s.image)` itself (a function image is read 1 + rounds times), FFT caches share one `_Matcher.CACHE_BYTES`. Memory test `tests/ml/test_refine_memory.py`; probe: 90 sites 2000 x 2000 = 580 MB.
- W15 free counts (`fswlines.lay_axis`, `LinesJob.leave_out_y/x`, `shift_y/x`, `LinesFit.readings/say_words/used_counts/placed_all`): more lines found than rows is no refusal; the user's say is plain numbers (leave-out = pixels from the middle of the program's own comb, shift = whole lines), the same for every site. Equal counts are pinned bit for bit by `tests/ml/golden/fsw_equal_counts.npz` (`fswsay_golden`, `[say golden]`); `tests/ml/test_fswsay.py` (about 70 s, 2 wafers for the slow cases). Kinds of line in `fswrefine` are read over every csv row (`_every_row`), so a row without a point shifts none.
- Fold notes are counted into warnings by exact text: a note carrying numbers (the alpha-end note,
  prefix `validate._EDGE_NOTE`) is skipped there and summarised per end by `_edge_warnings`.

## Rules I always follow
- rewrite handoff.md every run; claim nothing without an artifact
- a contract difference is kept call-compatible and listed under `## Requests` in the handoff
