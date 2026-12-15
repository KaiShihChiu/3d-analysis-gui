## as of
- run 20261215-082536-648b91 (written by the hook at the hand-back)
- 2026-12-15 (the hook writes the run id at hand-back)
## did
- W3-data-few-dies: parts 1 and 2 are **done**; part 3 is **done as a request** (to builder-ui, below).
- **Part 1 (measure first).** Done. The script is `measure.py` in the run's scratch folder, log `measure_before.log`.
  - Setup: 20 csv of 237,780 rows each (synth.Real grid, 2 wafers x 90 dies, 2 care areas, 4 decimals): 33.8 MB each, 676 MB in all. TEM on 4 dies of each csv (grid_row, 16 structures). Care area LE500: 2,379,600 stacked rows. `.venv`, one process at below-normal priority.
  - Today's path:

    | step | time | memory |
    |---|---|---|
    | cold `load_sem_collection` | 12.71 s | process peak 2,214 MB; frame 409 MB |
    | warm `load_sem_collection` | 1.84 s | traced peak 1,968 MB (all 20 whole members are held before the stack) |
    | `build_model_table` | 7.24 s | traced peak 2,164 MB |
    | `build_die_table` | 5.24 s (3,600 rows, 80 with TEM) | traced peak 1,542 MB |
    | whole run | | process peak 4,138 MB |

  - The per-member warm reads (`load_sem` x 20, unpickling) are only 0.40 s of the 1.84 s. The cold read (12.7 s) is the csv parse, which no filter removes.
  - Verdict: not cheap (about 14.3 s warm and 2 GB+ to use 80 dies), so I built part 2.
- **Part 2 (the filter).** Done.
  - New keyword `Workspace.load_sem_collection(..., dies=None)`. `dies` is a frame with LOTID, WAFERID, XINDEX, YINDEX; the TEM values will do.
  - It keeps each member's rows of those dies before the stack. Lot and wafer are compared as `normalize_wafer_text` spells them, after the empty lot/wafer takes the dataset name.
  - How it reads:
    - Pass 1 loads each member and keeps only its feature names, the features with a value, and its columns.
    - Pass 2 reads each member again from the warm cache, one at a time.
    - So the whole members are never held together.
  - Decided on the whole member, with the same code as today:
    - The feature list ("common"/"union", with the "left out" warnings).
    - The wafer rules of 1.8: nameless takes the dataset name; split wafers; overlap, with the same warnings.
    - The care area's features (D-31), and `sources`, `careareas`, `files`, and the members' own warnings.
  - The guard. A member is kept whole when its groups read otherwise on its kept dies:
    - D-35 membership (`_member_labels`) as a partition, with no feature lost;
    - the median rows per die and per site (kind and layout, D-31);
    - the grid (`position_grid`) cell for cell.
  - When the stack of kept rows reads otherwise, every row is read and one warning says so:
    - the groups across members (the new `features._combine_members`, now shared with `_source_buckets`, same behaviour);
    - or each member's grid 1:1 and the stack's size equal to the largest member grid.
  - A member with no die with TEM gives no row but stays in `sources`. No row on any die: WorkspaceError. `dies=None`: today's behaviour; all old tests pass unchanged.
  - **Measured after** (`measure_after.py`, log `measure_after_20.log`):

    | step | today | with `dies` |
    |---|---|---|
    | cold load | 12.71 s | 15.92 s (process peak 305 MB) |
    | warm load | 1.84 s | 5.54 s (traced peak 162 MB; frame 9.1 MB, 52,880 rows) |
    | `build_model_table` | 7.24 s | 0.15 s (48 MB) |
    | `build_die_table` | 5.24 s | 0.10 s (34 MB) |
    | warm total | about 14.3 s | about 5.8 s |
    | peak memory | about 2.2 GB | about 0.16 GB |

    - The STR table equals today's exactly (`assert_frame_equal(check_exact=True)`), and so do the DIE table's 80 rows with TEM.
    - The guard costs about 3.2 s of the warm load: `add_local_coords` + `position_grid` on each whole member. Before the grid guard, the warm load was 2.33 s.
  - **Finding (why the grid guard exists).** On per_wafer_edge (care area 500), the 4 kept dies per wafer read group A as a 156 x 20 grid instead of 32 x 20. The gap tolerances of contracts 1.3 come from the points, and the members' grids differ. 251 of 256 STR rows then differ. The guard now reads every row there (tables equal, no gain). On per_wafer_edge 1000 one member, LOT01_W03, is kept whole and the rest filtered. On per_wafer, real (project_csvs), and the 20 x 238k set, everything is filtered.
  - **The cache:** not changed; `LOADER_VERSION` stays '6'. Reading one die from the cache would save at most the 0.40 s of warm unpickling. The cost is the per-member work, so I did not build it.
  - **Alignment:** `collection_alignments` reads stored specs only, so it needs no rows. I did not narrow the search. Its grid and chance level are read from all dies' points (the per_wafer_edge finding above shows 4 dies can read another grid), and its pairs need only the dies with TEM. So narrowing could change its result. It keeps the whole load.
  - **What differs in the builders' reports** (not in their tables): the D-35 hole notes count the kept rows ("no value at 2 of 1,800 positions" instead of "5 of 30,000"); group `n_rows`; and the DIE table has rows for the TEM dies only (today it has every die, most with TEM NaN). The ML reads rows with TEM only (`validate.py`: `has_y`), so training is unchanged.
- **Part 3.** Done as a request to builder-ui, below.
  - The Model tab's `build_tables` must pass a collection loaded with `dies=` the TEM values it uses (after the unticked wafers are taken out).
  - What stays whole: the Alignment tab's load and search, `prep.groups` and the alignments, `build_predict_table`, and the image join's site and die lists (`model_jobs` lines 126 and 306 read `prep.df`). Inference goes one csv at a time, whole.
- **Public names and return shapes:** new optional keyword `dies=` on `load_sem_collection`. No return shape changed. Private `features._combine_members`. New private helpers in store.py.
- **Proposed text for contracts 1.8** (main puts it in): "`load_sem_collection(collection_id, features='common', cancel=None, progress=None, carearea=None, dies=None)`. `dies`: a frame with LOTID, WAFERID, XINDEX, YINDEX (the TEM values will do): only the rows of these dies are kept, member by member before the stack (lot and wafer compared as normalize_wafer_text spells them, after an empty lot and wafer takes the dataset name). Decided on the whole members as without `dies`: the feature list (common/union and its warnings), the wafer rules and their warnings, the care area's features, `sources`/`careareas`/`files`. A member whose location groups (D-35 membership, positions per die and per site, the position grid cell for cell) read otherwise on its kept dies is kept whole, with a warning naming it; when the stack of the kept dies would group the features or read the grid otherwise, every row is read and a warning says so. A member with no die in `dies` gives no row; no row at all is a WorkspaceError. With `dies` the STR table equals the one built on all rows, and the DIE table's rows with TEM equal its rows. Measured: 20 csv of 237,780 rows (33.8 MB), TEM on 4 dies each, care area LE500: today a cold load of 12.7 s, warm 1.84 s with a 2.0 GB traced peak, and builders 7.2 s + 5.2 s; with `dies`, cold 15.9 s, warm 5.5 s with a 162 MB peak, builders 0.15 s + 0.10 s. The alignment search keeps every row."
## checks
- `py -3.12 -I checks\builder-data.py`: "Ran 263 tests in 95.055s", "OK", "[background] 1530 window poll(s), 0 violation(s)", "OK (builder-data)", "OK cache fields unchanged (LOADER_VERSION '6')", "OK groupby scan: 13 file(s), 0 finding(s)".
- `.venv\Scripts\python.exe -B -m unittest discover -s tests/data -t .`: "Ran 263 tests in 97.392s", "OK".
- `tests/data/test_few_dies.py` under `.venv` printed:
  - per_wafer 500/1000: "10592 of 264800 rows kept" and "5792 of 144800"; STR 256 rows equal, DIE 16 of 400 equal.
  - per_wafer_edge 500: "every row read".
  - per_wafer_edge 1000: "22806 of 144800 rows kept; members kept whole: ['LOT01_W03']".
  - real: "9795 of 81625 rows kept; STR 240 rows, DIE 15 of 125 rows equal".
- Scratch logs to copy before the folder goes: `measure_before.log`, `measure_after_20.log`, `few.log`, `venv.log`, `check.log`, and the scripts `measure.py`, `measure_after.py`, `probe_edge.py`. The data folders `data20`/`ws20` (about 1.4 GB) need not be kept.
- Not run: tests/ui, tests/e2e, tests/ml (nothing there calls `dies=`; `dies=None` is unchanged).
## left
- The warm load with `dies` is 5.5 s, 3.2 s of it the grid guard. Two ways to cut it, neither built: a memo of each member's whole-member grids per (dataset, file stamp, care area, features), or the builders taking grids decided on the whole frame.
- A small collection (make_data, 16 dies a wafer, 3 kept) reads every row: its kept dies read another grid. The filter pays off with many dies per csv, as the owner has.
- Not proven: a stack whose members agree one by one but whose whole-stack grid differs from the kept stack's (members' grids offset against each other) could still slip through. The largest-member size check is the proxy. No fixture shows it.
- Open from earlier runs:
  - D-37 contract text and the qa, builder-ml and builder-ui requests (run 20261215-063243-f341f1).
  - D-35 design-vs-holes.
  - E-140 resolve_spec/place_label.
  - E-155 collection-only groups.
## Discovered
- semlab/data/store.py:
  - Helpers before `class Workspace`: `_MemberFacts`, `_filled`, `_columns`, `_xy_codes`, `_die_codes_by_wafer`, `_rows_on_dies`, `_canon`, `_median_count`, `_one_to_one`, `_groups_on_rows`, `_stack_grids_hold`.
  - `load_sem_collection(..., dies=)`: two passes, the guard after the overlap step, the stack check after the care area's features.
- semlab/data/features.py: `_combine_members` (after `_source_buckets`).
- tests/data/test_few_dies.py: `RulesTest` (wafer rules, a feature only off the TEM dies, a member without TEM that splits a group, union/common/bad input), `RealTest`, `PerWaferTest` (per_wafer, per_wafer_edge, both care areas).
## Requests
- to main: contracts 1.8 needs the `dies=` text in this handoff's `## did` ("Proposed text for contracts 1.8") => done when: contracts.md says the same
- to builder-ui: training on a large collection holds every row (2.4 M rows, about 2 GB, 12.5 s of builders at 20 csv of 30 MB) to use a few dies. In `model_jobs.build_tables`, build the STR and DIE tables from `ws.load_sem_collection(<collection>, features=<prep's>, carearea=<prep's>, dies=tem)`, using the `tem` after the unticked wafers are taken out. Keep `prep` (whole) for `resolved_alignments`, `prep.groups`, the image site/die lists (lines 126, 306), prediction and the Alignment tab. Show the loader's warnings with the run's notes => done when: a training run on the 20 x 238k set builds its tables from the `dies=` load, and its STR table equals the one from the whole load
- to qa: the owner's "a few dies of many 30 MB csv" case has no acceptance line => done when: acceptance.md holds "training on 20 csv of about 30 MB with TEM on 3-5 dies each builds its tables in under 10 s warm and under 0.5 GB, and the STR table equals the one from all rows" and an e2e test runs it
## Lessons
- The row filter passed on the 20 x 238k set and on per_wafer, but per_wafer_edge's 4 kept dies per wafer read a 156-row grid instead of 32, because the gap tolerance comes from the points given => rule: a change that hands a builder fewer rows than today is compared value for value on every fixture (per_wafer_edge included) before it counts, and any decision read from the points (groups, grid tolerances) is checked on the whole data or guarded
- The first stack check compared each member's grid size with the stack's and threw away the filter on real (LOT03 has 28 rows, the stack 30) => rule: a guard against "reads otherwise" is itself run on every fixture, and a guard that turns off the gain on a normal fixture is too strict
