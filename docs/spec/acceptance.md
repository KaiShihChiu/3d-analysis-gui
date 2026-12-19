# Version 1 acceptance

Each line is something qa proves with a test under `tests/e2e/` or a measurement under `tools/bench/`,
on Python 3.8 from `.venv`, against the synthetic fixtures of `data-formats.md` section 4 (their
`truth.json` holds the expected values). A line passes with an artifact: the test's name and result, or
the bench's printed numbers. "The application" in a test means an `App` built in the test process and
driven through its widgets and its `after` loop, with no real mouse.

## A. Limits

- A1. Every `.py` under `semlab/`, `tests/` and `tools/` parses as Python 3.8 and imports nothing but the
  standard library, numpy, pandas, scipy, sklearn and PIL (`checks/_scan.py` over the three folders).
- A2. `semlab.data`, `semlab.ml` and `semlab.runtime` import in a process where `tkinter` is blocked
  (a test puts `None` in `sys.modules["tkinter"]` first).
- A3. `python -m semlab --workspace <tmp>` starts, shows its window, and exits cleanly when closed, with
  no traceback on stderr. (Under test it is started with `SEMLAB_BACKGROUND=1`: the window is mapped
  off the screen and cannot activate.)
- A4. **Tests run in the background.** The whole test suite of every role and the acceptance run
  itself finish with `[background] ... 0 violation(s)` from `checks/_watch.py`: no test window was
  visible on the screen and none took the foreground. The watcher itself is proved by a 3 by 3 pixel
  window in a screen corner (reported) and a window far off the screen (not reported).

## B. Registry

- B1. Adding the fixture root finds every SEM csv, TEM csv and image, including the one under
  `awkward/nested/a/b/c/`, and classifies each as `truth.json` says.
- B2. Adding a second, different root keeps both; adding the same root twice gives one source.
- B3. The awkward files do not stop a scan: `not_sem.csv`, `empty.csv`, `broken.tiff` and the image with
  an unparsable name are listed or skipped as the spec says, and the scan ends without an error job.
- B4. `mixed_case.csv` loads with the right roles; `no_optional.csv` loads with one wafer `("", "")`.
- B5. `-999` is read as missing: for every feature of the `small` fixture the count of valid values
  equals the count in `truth.json`.
- B6. Each TEM file of the fixtures imports through its guessed mapping without a correction, and gives
  the value, die and structure counts of `truth.json`.
- B7. A TEM dataset typed by hand (a grid of 3 dies by 4 structures set through the editor's model)
  round-trips through the database unchanged.
- B8. An image folder under `images/<LOT>/<WAFER>/` is attached to that lot and wafer by the guess.
- B9. **Key columns with other headers.** `renamed/sem_other_names.csv` is listed as "other csv" by a
  project with no names set. "Treat as SEM csv" with the roles of `truth.json` registers it; with
  "Remember these names" a second copy of the file in another folder is then recognised by the scan
  alone.
- B10. **Features with other names.** With the name map of `truth.json` saved, the renamed csv loads
  with exactly the feature names of the standard csv; its location groups have the same keys; the
  project's alignment stored from the standard csv resolves for it with origin `project`; a model
  trained on the standard csv predicts it and the predictions equal those on the standard file to
  `1e-9`. Without the map the prediction is refused, naming the missing features and offering the
  closest names. Two columns that end on one name block Save with both named.
- B11a. **Image names, the built-in rules.** With no pattern added, each of these is read with the
  right detector, channel and site: `Internal_Site_12_.tiff`, `LOT01_W03_Internal_Site_012_x2.tif`,
  `site-12 internal.tiff` (BSE, site 12); `Topography3_Site_12.tiff`,
  `W03-Site12-Topography3-001.tif`, `topography7_site_5.tif` (SE, channel `topo3`, `topo3`, `topo7`).
  `Site_12.tiff` and `Internal_12.tiff` match nothing and are listed as unmatched.
- B11. **Image names.** The files of `renamed/images/` are listed as unmatched (with their count)
  under the built-in patterns; "Add from an example" on `S012_TOPO2.tif` with site `012` and channel
  `TOPO2` proposes a template that matches every `S<n>_TOPO<k>` file; with the patterns of
  `truth.json` every file is matched to the site and channel of the truth, no folder is walked again,
  and `images_by_folder` takes lot and wafer from its folders. A template without `{site}` is refused
  with the reason.
- B13. **Where a file is (the owner, 2026-12-15; decision D-44).** Two csv of the same name in two
  folders are two lines of the Files table that differ in the Path column, and in the Group dialog;
  the path is whole in the tooltip. Sorting and filtering by the path work.
- B14. **Roles picked in place (D-44).** In the details of a SEM csv the role of a line is changed
  in its own drop-down, three lines at once take Metadata, the lines are marked until Apply roles,
  and Revert brings the stored roles back. On a collection one pick makes a column Metadata in
  every member that has it; the Features and Model tabs then do not list it. Until the four
  required roles are set, Apply is disabled and names the missing ones.
- B15. **A csv added to a collection is seen everywhere (the owner, 2026-12-16: "can csv be added
  to a collection, and do the other tabs then show the newest?").** With a collection of some
  csv open in the top bar, Edit members adds one more csv: without a restart, the top bar's Wafer
  list, the Features wafer maps, the Alignment status table and the Model tab's readiness count
  the added csv, and removing it again brings every tab back. A csv added by Add folder is in
  "All SEM csv" the same way. Window: `tests/e2e/test_w_csv_label.py` `B_MembersTest`: a csv
  added by Edit members (B15_1) or by Add folder (B15_2 Registry, top bar and Alignment; B15_3
  Features maps and Training dies) is shown in every tab without a restart; the Predict page in
  Experiments (B15_4) and in Models (B15_5) names the collection as it is now, says when a held
  result is of the members of before, and predicts again only when Predict is pressed. The
  Images tab is not walked: the fixture of this test holds no images.
- B16. **A csv has a display name (the owner, 2026-12-16: "can a csv take an extra name that is
  shown when plotting?"; decision D-49).** A name typed for a csv in the Registry is what every
  legend, wafer list, status table and hover shows for that csv, in every tab, without a
  restart; clearing it brings the file's own name back. It is display only: nothing is matched,
  filtered, aligned or stored in a model by it, and two csv may not take the same name.
  Package level: `tests/data/test_csv_label.py` (`set_sem_label`, `csv_labels`; W7-data-csv-label).
  Window: `tests/e2e/test_w_csv_label.py` `A_DisplayNameTest` (B16_1 every place that names the
  csv, B16_2 a name another csv has is refused, B16_3 a long name is cut with the whole in a tip
  and no size moved at 1280x775 and 2048x1152, B16_4 cleared).

## C. Features

- C1. The location groups of the `small` SEM csv are the three of the fixture, with the right features.
- C2. The position grid of group A is 2 rows by 6 columns and of group B 4 rows by 1 column, in every
  preset and in `die_relative.csv`.
- C3. Each of the four views of the Features tab draws for a group A feature without an error, for one
  die, one wafer and all wafers.

## D. Alignment

- D1. For each TEM file of the fixtures, `small` and `real`, the pooled search on `GLR_FSW_L0` returns
  as best the `AlignmentSpec` of `truth.json`: forward, reversed, an offset when TEM is shorter, a
  negative offset when TEM is longer, a column instead of a row, one value per die. On `real` that
  means finding 24 structures among 600 positions (20 rows, 30 columns, two directions, every offset).
- D2. The best candidate's R2 is above 0.8 and the best candidate on row 1 or on any column is below
  0.5.
- D3. The search on a single die returns the same best for at least 10 of the 12 dies of a wafer, and
  the dies that differ are listed as disagreeing.
- D4. With `slope_sign=-1` on `tem_forward.csv` the true alignment is not listed.
- D5. The Alignment tab shows the position diagram with the aligned points labelled `T1..T6`, the
  candidates table with the best selected, and "R2 =" in the fit annotation; "Use this alignment"
  stores it and it is still stored after the workspace is reopened.
- D6. **The project's alignment is the default.** After the alignment of `tem/grid_row.csv` on
  `sem/LOT01_grid.csv` is stored for the project, `sem/LOT02_grid.csv` with `tem/grid_row_lot02.csv`
  resolves to the same `AlignmentSpec` with origin `project`, with no stored row of its own, and its
  modelling table has the expected number of rows. The tab shows "(project)" and the R2 the inherited
  alignment scores on LOT02 (above 0.8).
- D7. **Aligning a csv again is a choice and stays local.** Storing another candidate for "This csv
  and TEM dataset only" on LOT02 changes LOT02's resolved alignment (origin `pair`) and leaves
  LOT01's and the project's untouched; "Back to the project's alignment" restores origin `project`.
  Both survive reopening the workspace.
- D8. **Reuse is checked, not assumed.** `sem/LOT03_fewer_rows.csv` inherits row 7; the tab says that
  a search on this csv prefers row 5, with both R2 values, and changes nothing until the user picks.
  A csv whose grid lacks the inherited series gets the red message; its modelling table keeps the TEM
  rows with that group's features empty and one warning naming the group, the series and the series
  the grid has (accepted as built: no TEM row is ever dropped by the table).
- D9. `only=("row", 7)` on `grid_row_reversed.csv` returns row 7, reversed, offset +2, and
  `n_candidates` counts only that row's candidates; a series that does not exist raises
  `AlignmentError`.
- D10. **Chance level.** On TEM values with no relation to SEM (a seeded shuffle over dies and
  structures of `grid_row.csv`), the pooled best is under its `r2_chance` and the message says so; on
  one die with 6 pairs the best R2 is above 0.9 and still under its `r2_chance`, and that die is
  `determined = False`. On the true `grid_row.csv` the pooled best is above its `r2_chance`.
- D11. **A pane never shows another csv's numbers.** On `sample_data`, with a TEM dataset made from
  `tem/grid_row.csv` (dies of LOT01 only) and Row 7 stored for the project: after the context moves to
  `LOT02_grid`, the die box, the candidates table and the fit hold no value of LOT01 and say that no
  die of this csv has TEM in the dataset; the bottom line shows the inherited alignment without an
  "R2 here". No job fails on the way (`app.errors` is empty).
- D12. **The walk is looked at.** The acceptance run walks Registry, Features, Alignment, Model,
  Images and Experiments on `sample_data` with the windows in the background, saves a screenshot of
  real pixels of every step at 1280 by 775 and at 2048 by 1100, and main reads every one: no text cut
  while space is free, no control clipped by the window, no chart text in a fallback font.
- D15. **Nothing lies over a plot (the owner, 2026-12-15; decision D-47).** On every chart of every
  tab, at 1280 by 775 and at 2048 by 1152 at 125 %, with the data of `sample_data` and of
  `by_dataset`: no legend, statistics text, label, colour bar, note or message of the window lies
  inside the plot area; only the data, the grid, the axes, result lines and the selection do.
  The hover tip is the one thing that appears there, at the pointer, and goes with it.
- D13. **Rows only, columns only (the owner, 2026-12-15; decision D-43).** With `tem/grid_row.csv`
  and Series = Rows only the best candidate is the row found by Auto with the same score; with
  Columns only no row is among the candidates. The choice is stored with the TEM dataset and the
  care area, is still there after a restart, and the suggestion of a main feature and the check per
  wafer list no series of the other axis.
- D14. **TEM names its csv (decision D-42).** On the `by_dataset` set (csv files that all say the
  same lot and wafer), a TEM file with a Dataset column is matched csv by csv: `tem_coverage`
  shows every die matched under its csv, and a name that no csv has is said in the note and is
  matched to nothing. **Or assigned (decision D-46):** a TEM file of the same set that holds only
  the die and the T columns, read with one csv picked in the dialog, is matched to that csv and
  to no other; a second file appended with another csv makes one dataset matched to both; Assign
  to csv... moves the first file's rows to a third csv and the coverage follows. The alignment
  after it is the flow of D1 to D12: the automatic search over the assigned csv together finds the
  planted row, direction and offset, the project's alignment is inherited by each csv, and the
  check per wafer lists each csv with its own R2.

## E. Model and experiments

- E1. With group A aligned on `tem_forward.csv`, the modelling table has one row per TEM value that
  has a SEM partner, and `truth.json`'s row count.
- E2. On `real` with `tem/line_full.csv` (30,000 modelling rows, the owner's scale), LOFO, LODO and
  LOWO each run to the end, each with an out-of-fold R2 above 0.8, and `GLR_FSW_L0` and `GLR_BSW_L0` are
  selected in more than 90 % of the folds under Auto. The same holds on `tem/grid_row.csv` (384 rows:
  24 dies of 16 structures).
  The run times are printed and hold the budgets of `ui.md` section 9.
- E2b. On the standard fixtures (one site per die) the Model tab reports that LOFO and LODO coincide and
  saves one experiment for the two; on `awkward/multi_site.csv` they differ (twice as many LOFO folds
  as LODO folds) and are saved as two.
- E3. No leakage: with the target values permuted at random over all rows (fixed seed), the
  out-of-fold R2 under Auto selection stays below 0.2 for each scheme. A selection step that saw the
  held-out group would score well above that on 12 candidate features.
- E4. `run_validation` and the batched path (`make_fold_batches`, `run_fold_batch`, `combine`) give the
  same predictions to within `1e-9`.
- E5. Each run appears in the Experiments tab with its metrics; after the application is closed and
  reopened it is still there, its parity plot draws from the stored predictions, and its notes and tags
  edited before closing are kept.
- E6. "Load settings into Model" restores the scheme, the selection method and the feature choice.
- E7. Cancelling a run in flight leaves no experiment record and no job running.
- E8. **DIE level.** On `real` with `tem/grid_row_full.csv`, `build_die_table` gives one row per die
  (50), 24 of them with `TEM` and `N_TEM = 20`; a DIE-level LODO run finishes with 24 folds and its
  R2 lies in `truth.json`'s `levels.die_die` range. With `tem/per_die.csv` (one value per die) the DIE
  run works on all 50 dies with no alignment stored, and the STR and Compare choices are refused with
  the reason.
- E9. **The four-way comparison.** A Compare run on `tem/grid_row_full.csv` under LODO gives the four
  cells in their `truth.json` ranges, with `str_str` above `die_str` (structures are predicted better
  by a model trained on structures) and `die_die` above 0.6. The two experiments are saved, name each
  other, and the Experiments tab opens the four-way table from either. The batched path and
  `run_validation` agree on the cross-level predictions to `1e-9`.
- E10. **No leakage across levels.** With the DIE targets permuted over dies (fixed seed), `die_die`
  and `die_str` are both below 0.2; with the STR targets permuted, `str_str` and `str_die` are.
- E11. **The owner's present case.** With `tem/grid_row_2dies.csv` (two dies, one per wafer): the
  alignment is found and is above its chance level; an STR run finishes, reports that LOFO, LODO and
  LOWO coincide, saves one experiment and carries the two-dies warning; DIE and Compare are refused
  with "needs at least 3 dies with TEM (this data has 2)". Nothing raises an unhandled error.
- E12. **Prediction.** The final model of the E9 STR experiment applied to `sem/LOT02_grid.csv`: per
  die gives 50 rows, along the series 50 x 20, whole die 50 x 600, each inside the budget; the 24 dies
  of `tem/grid_row_lot02.csv` are scored on the spot (R2 above 0.8 for the STR model). The DIE model
  gives 50 die values and, applied to structure rows, 1,000 values with the "die-level model applied
  to structure rows" note. Export writes the csv with `TEM_PRED`. A csv that lacks a model feature is
  refused with the feature named.
- E13. **A fixed number of features.** With a pool of 9 ticked features and `n_features = 3`, every
  fold and the final model keep exactly 3 under Auto, Forward and Best subset, all from the pool;
  with a pool of 2 they keep 2 and say so. On the fixtures the two true features are among the 3 in
  more than 90 % of the folds.
- E14. **The per-fold csv.** A saved experiment's folder holds `folds.csv` (one row per fold, with the
  features it chose) and `fold_features.csv` (one row per fold and offered feature: selected, rank,
  coefficient); their counts match the folds and the pool; the frequencies in the Stability table
  equal the shares computed from the csv; "Export fold csv" writes the same two files.
- E15. **Every combination.** With 6 features and sizes 1 to 3, the table has 41 rows; each row's R2
  and RMSE equal a run of exactly those features with selection None to `1e-8` (checked on 5 rows
  drawn with a fixed seed, and on the best); the subset of the two true features ranks first among
  the pairs; "Save csv" writes all rows; the count is shown before the run and a request above the
  cap is refused with the count. On `real` (`grid_row_full.csv`, 480 rows) 12 features with sizes 1
  to 4 (793 rows) finish inside the budget with the window responsive.
- E16. **Baselines and interval.** Every result shows the mean-only and best-single-feature RMSE and
  the bootstrap interval of R2 and RMSE; with two groups (`grid_row_2dies.csv`) the interval is
  absent with the reason, and nothing fails.
- E17. **Permutation test.** On the true data the p-value is at most 0.01 with 200 shuffles; on a
  target already permuted (fixed seed) it is above 0.05; Cancel stops it and stores nothing.

- E18. **The owner's way of working: one csv per wafer (decision D-25).** A fixture preset
  `per_wafer`: 8 SEM csv of one wafer each (three lots, two numeric care areas, D-29), TEM for 6
  wafers with a different number of dies in each (1, 2, 2, 3, 5, 8), given as one TEM csv per wafer
  (two of them without lot or wafer columns, named after their wafer) and the same as one file; 2
  wafers with no TEM at all; one wafer whose TEM series is shifted against the others' (it needs its
  own alignment; as built by qa, W3-qa-fixtures).
  - Registering the folder gives "All SEM csv (8 wafers)" with nothing else done; its common
    features are the fixtures' and a csv lacking one is named.
  - The TEM dataset is built from the six files (appended); the two without a wafer are proposed
    their wafer from the file name; `tem_coverage` matches 21 of 21 dies; with the proposal
    declined those dies are listed as "TEM has no lot or wafer" and none is matched by its die
    index alone.
  - Alignment status lists the 8 wafers, 6 ready at both levels and 2 "no TEM: prediction only";
    "Align all" finds `truth.json`'s series from the pooled dies.
  - The STR training table holds the rows of the 21 dies and nothing of the other dies; LOWO runs
    with 6 folds; the result shows the RMSE of each held-out wafer, their mean and the worst (the
    shifted wafer while it is aligned with the project's series, no longer once it has its own
    alignment); the DIE level does the same on 21 rows.
  - With one wafer unticked in Training dies, the model is fitted on 5 wafers; Predict on "All SEM
    csv" lists 5 wafers as trained, 3 as unseen, scores the unticked wafer as "unseen wafers with
    TEM" inside `truth.json`'s range, scores the two wafers without TEM against `truth.json`'s true
    values under twice the noise, and the export holds `SOURCE` and `SEEN` for every row.
  - No leakage: with the TEM permuted over wafers (fixed seed) LOWO's R2 stays under 0.2.
  - Budgets: the collection of 8 loads from warm caches under 1 s; building the STR training table
    under 1 s; no gap above 50 ms on the Tk thread while either runs.

- E19. **Model registry, history and formula (decision D-26).**
  - Registering the E18 run under a new name gives version 1 as candidate; registering a second run
    (one more wafer, another feature count) under the same name gives version 2; "Put in use" on
    version 2 after version 1 was in use leaves exactly one in use and version 1 archived.
  - The formula copied at full precision, in the Text, Python and Excel styles, evaluated on the
    training table (`evaluate_formula` for the first two; for Excel the same numbers and names
    parsed back), equals `predict(model, df)` to `1e-9` on the rows without a missing value; the
    6-digit form differs by less than `1e-4` of the target's range; no term reads `+ -`.
  - The clipboard holds exactly the text of the box after "Copy formula" (read back in the test),
    and the tab-separated table after "Copy table" has one line per feature plus the header.
  - `diff` of version 2 against 1 names the added wafer, the feature that changed and each metric
    before and after; the Versions page shows the same.
  - The history lists, in order, both registrations and both stage changes; after the model is
    deleted its rows are still in "All models"; after the experiment of version 1 is deleted,
    version 1 still predicts and "Open experiment" is greyed.
  - After the application is closed and reopened the models, their stages and the history are there.
  - Predict with the model in use on "All SEM csv" gives the numbers of E18's prediction.

- E20. **Care areas are never mixed (decision D-27).** On a fixture with two care areas whose
  features sit on different positions (`per_wafer` with `500` and `1000`, written `500`, `500.0`
  and `0500` across the files and read as one care area; TEM cut on a row that
  pairs with another series in each):
  - the Care area box has the two and no "All"; a frame of both given to the search or to a table
    builder raises `DataError` naming them;
  - the alignment stored under `500` is not listed, inherited or used under `1000` (the status
    card there reads "not aligned"), and aligning `1000` finds its own `truth.json` series;
  - a training table under `500` holds no row and no feature value of `1000`; the run's record,
    the registered model and the copied formula's notes name care area 500;
  - Predict with that model on a csv that has only `1000` is refused with both names.
- E21. **The inference output (decision D-28).** Predict with the E18 model on "All SEM csv", saved
  one file per csv:
  - each `<csv name>_pred.csv` has exactly the rows of its csv in the model's care area, in the
    file's order; every non-feature column of the file is there with the file's header and text
    (compared cell by cell for three files, a column of role Ignore and a renamed key column among
    them), and no feature column is;
  - `TEM_PRED` and `TEM_PRED_DIE` are filled for every die, the 379 dies without TEM included;
    `TEM` and `TEM_DIE` are filled for the 21 dies with TEM and for no other, and equal the TEM
    dataset's values; `SEEN`, `SOURCE`, `MODEL` are filled on every row;
  - the on-screen Output table shows the same rows and columns as the file;
  - a csv changed on disk after it was loaded is refused with that reason; Cancel between files
    leaves the files already written and says how many;
  - budget: 8 csv of 30,000 rows written under 15 s with no gap above 50 ms on the Tk thread.
- E22. **Feature or column of the file (decisions D-33, D-35).** On `per_wafer_edge` (per_wafer with
  LAYER_CODE `0500`/`0510`/`0520`, a timestamp STAMP, OPERATOR numeric on its first 600 rows and words
  after, and five `ERR` cells in GLR_BSW_L0 of one csv, two of them on the TEM row of a TEM die):
  - loaded without roles, every csv has the ten features and LAYER_CODE as features and RECIPE, NOTE,
    STAMP, OPERATOR as columns of the file; one warning names OPERATOR ("holds text in n of m filled
    cells"), one NOTE, none STAMP or LAYER_CODE; the ERR csv has one warning "Feature GLR_BSW_L0: 5
    cells hold text (data row 4: 'ERR')", the others none;
  - GLR_BSW_L0 stays in the structure group (D-35: a few empty cells do not move a feature), enters
    the STR table at the TEM positions with its two ERR cells missing, and LOWO recovers its
    coefficient within 4 standard errors; the model predicts every cell of the ERR die;
  - LAYER_CODE set by hand as a column of the file stays so after a reload, a reopen and a rescan, and
    its `_pred.csv` holds "0500" as written;
  - every `_pred.csv`, written one csv at a time (D-39), holds each non-feature column cell for cell
    as the file wrote it, and no feature
    with values.
- E23. **A stored alignment names the same structures on any SEM data of its care area.** On
  `per_wafer_edge` (one member with two more grid rows at the low end, one without the TEM row): the
  alignment found on "All SEM csv" (Row 9) and the one found on a member alone (Row 7) have the same
  `place_label()`; stored and read back, the collection's builds on the member alone the same STR table
  as the member's own, value for value; on the member without the TEM row it is refused naming the
  coordinate and the nearest row, and no value is placed.
- E24. **ROW and COL of the inference output are each csv's own.** Each member's `_pred.csv` written
  from "All SEM csv" equals its `_pred.csv` written alone in ROW, COL, ORD and STRUCTURE, the member
  without the TEM row included.
- E25. **Auto selection prunes (decision D-34).** On `per_wafer`, LOWO with auto selection, on the six
  wafers with TEM and without the one-die wafer LOT03-W01: the final model holds exactly
  GLR_FSW_L0, GLR_BSW_L0 and SITE_AVG_CD, each coefficient within 4 standard errors of `truth.json`,
  and no fold misses one of the three. With the six wafers no fold keeps a feature `truth.json`
  calls zero. Without LOT03-W01 (four training wafers in a fold, where the prune margin is the 2 %
  floor alone) a fold may keep at most one such feature, and `result.folds` shows it as selected
  (decision D-38; contracts 2.3 "What a fold may still keep").
- E26. **A few dies of many large csv (the owner, 2026-12-15; contracts 1.8).** 20 csv of about
  238,000 rows (about 30 MB each) with TEM on 3 to 5 dies of each, one care area: from warm caches,
  `load_sem_collection(dies=<the TEM dies>)` and the STR and DIE tables are built in under 10 s with
  a process peak under 0.5 GB, and the tables hold the rows of the dies with TEM only. On
  `per_wafer` and `real` the STR table built that way equals the one built from all rows, value
  for value. The large case runs with `SEMLAB_SLOW=1` (the set is about 680 MB and is written to a
  temporary folder and removed); the equality on the small fixtures runs in the check.
- E27. **A csv is a wafer (the owner, 2026-12-15; decision D-41).** On the `by_dataset` set of N
  csv that all say the same lot and wafer: a collection made with no choice touched ("A wafer
  is: Each csv", the default, decision D-45) keeps every row and has N wafers named by the csv; LOWO has N folds, each holding out one csv; LOFO per csv never holds out
  the same site number of two csv together; the planted relation is recovered (R2 above 0.9).
  The same collection under Lot + Wafer id keeps one csv's rows of the wafer and says so, with
  the hint to switch. On `per_wafer` every metric under the default equals the one under Lot +
  Wafer id. `sample_data` is of the owner's shape (the owner, 2026-12-16): one csv per wafer,
  named by it (`sem/LOT01_W01` ... `LOT03_W01`; the line layout in `line/`). Since
  W8-qa-image-fixture `sample_data` is the preset `sample` (`python -m tools.synth.make_fixtures
  --out sample_data --preset sample`): `real` byte for byte, plus `placed/` (four csv whose images
  match them under a placement known to `truth.json`, decision D-50). A collection of
  `sem/` made with no choice touched has one wafer per csv, named by the csv; its TEM is matched
  for every die with TEM with no assignment asked: `tem/grid_row.csv` by lot and wafer,
  `tem/grid_row_by_csv.csv` by its Dataset column, `tem/per_csv/<csv>_tem.csv` each assigned to
  its csv; Align all finds Row 7 forward +2 and LOWO holds out one csv a fold. A csv of several
  wafers (`awkward/two_wafers.csv`) gives "name:id" wafers, never one, and its TEM by lot and
  wafer is matched to both. (Tests: test_w_sample, test_e_by_dataset SampleShapeTest; as built
  on the new preset: 5 wafers, 12 dies with TEM in each of four csv, R2 0.8965 at Row 7, LOWO 4
  folds R2 0.954 on 768 rows.)
- E28. **Rows kept by metadata, in the data scope (decisions D-44 and D-48).** With a metadata
  column of two values in the csv (preset `by_dataset`: RECIPE A and B), the top bar's Rows list
  shows the values with their row counts and "in n csv" without loading the rows, and says of a
  column that holds one value in each csv (TOOL) that picking a value picks whole csv. With one
  value applied, the Features table, the Alignment pairs and the Model table hold that value's
  rows only (RECIPE = A at care area 500: 19,860 of 63,552 rows), a run trains on them, and the
  experiment's details name the condition. With no condition every number is the one of before.
- E29. **A stored alignment found under another condition is marked, and never changed by itself
  (decision D-48).** After the condition changes, the alignment in use stays in use; the Alignment
  tab says under which rows it was found, which rows are kept now, and how it matches on them, and
  offers "Search again" and "Keep it". Search again stores the best of the kept rows; Keep it
  leaves the stored alignment as it is and the notice goes.
- E30. **Predict obeys the scope (decision D-48).** A stored model predicts the rows the scope
  keeps, and when the model was trained under another condition the page names both.
- E31. **A condition that keeps no row (decision D-48).** Each tab says which condition keeps no
  row of which data and offers "Change rows..." and "Every row"; nothing is searched or run, and
  "Every row" brings every tab back.
  Proved by W6-qa-scope-rows (tests/e2e/test_w_by_dataset.py, `E_ModelTest`, by_dataset, care area
  500, 1280 wide at 120 dpi; not walked at 2048x1152): E28, E29 and E30 are met. E31 was met in
  Features and Alignment only; since W6-ui-after-scope the Model tab and the Predict page offer
  "Every row" too, and `test_E31_model_and_predict_offer_every_row` passes without a mark
  (W6-qa-after-scope).

## F. Images

- F1. Thumbnails are produced for every image of `small` and cached: a second pass creates no file.
- F2. Feature extraction over the internal images of `real` gives one row per image, the statistic
  columns of `STAT_NAMES` and `pc1..pc8`, with no `NaN`; `broken.tiff` is reported as failed and does
  not stop the others.
- F3. The image features join the modelling table by lot, wafer and site, and a model run with them
  included finishes.
- F4. With the project's own image patterns (B11), the Images tab shows the project's channels,
  feature extraction names its columns `IMG_<channel>_<feature>` from them, and the join of F3 works
  on the renamed images.
- F4b. **One channel whatever its case (decision D-37).** With the project pattern
  `S{site}_{channel}`, `renamed/images/` `S012_TOPO2.tif` beside the built-in
  `Topography2_Site_12.tiff` of the same wafer give one channel `topo2` (SE) holding both folders'
  sites; the Image names preview counts it as one channel; image feature columns are
  `IMG_topo2_*` for both folders; `S012_INT.tif` stays channel `INT` unless the pattern's Channel
  name says `internal`. Test: `tests/e2e/test_f_image_names.py`,
  `test_F4_D37_a_project_channel_is_the_built_in_whatever_its_case` (package level; the Images
  tab and the dialogs are not walked yet).
- F5. **An image folder belongs to a SEM csv (the owner, 2026-12-16; decision D-50).** On the
  `placed` preset (four csv with matching images; `sample_data/placed/`) every image folder is
  proposed its own csv after all four csv are summarised, and a folder linked by hand keeps the
  link over a rescan. The coverage of a linked folder reads 5 channels (the four Topography, the
  Internal, and `sumExternal` made from the four), 8 sites, none lacking.
  Package level: `tests/data/test_image_link.py`, `tests/e2e/test_placed_fixture.py`
  (W8-data-image-link, W8-qa-image-fixture, W8-data-placement).
  Window (`tests/e2e/test_w_place.py` `A_LinkTest`): every folder of `placed` and
  `placed_approx` shows its csv as "(guess from the path)"; "none" by hand reads "Not linked"; a
  csv chosen by hand is kept as the user's over a rescan; a folder lacking a site, a channel or
  holding a site the csv lacks says "1 lacking in the csv; 1 csv site without an image" and its
  click lists them per channel and care area.
- F6. **Positions on the image (decision D-50).** Per csv and care area of `placed`, `place()`
  with the truth's placement and each site's own offset gives the truth's pixels within 0.01 px
  and the inverse gives the csv positions back; the proposed scales are the truth's (one on
  LOT05_W01 and LOT06_W02, two on LOT05_W02 and LOT06_W01); a file that says its pixel size gives
  the true scale alone; a typed pixel size and a chosen unit give exactly one scale (the owner:
  "a manual entry can be added"); two picked points give the matrix within 1e-6 relative;
  `sumExternal` equals the mean of the four Topography files pixel for pixel.
  Package level: `tests/data/test_placement.py` (W8-data-placement).
  Window (`test_w_place.py` `B_ViewerTest`): with the truth's placement stored, the markers of
  every site of LOT05_W02 and LOT06_W01 (turn 90, flip x) sit on the pad centres within 0.5 px
  (measured 0.0000); a hover on a marker rings its point on the die map and the other way round;
  `sumExternal` is a viewer channel equal to the mean of the four Topography files, and a site
  lacking one has none and names the missing file.
- F7. **A placement is proved by a number before features are taken (the owner, 2026-12-16:
  "the alignment must be ensured first"; decision D-51).** On `placed`, with GLR_FSW_L0 and the
  truth placement, every csv and care area scores at least 0.70 pooled and 0.55 per site, above
  the shuffled chance; at most 0.35 one pitch off, flipped, turned or at the other scale; the
  offset map has one peak at the truth's offset; a feature that repeats every pitch is said as
  "cannot tell neighbours apart"; a feature with no gray-level relation never scores above 0.35;
  the per-site shift finds the four shifted sites within 1 px and no other. Package level:
  `tests/ml/test_placescore.py` (W8-ml-placement-score), the kept proof `tests/data/test_proof.py`.
  Window (`test_w_place.py` C3, D1): Refine, Score and Accept are refused until a placement is
  stored, and Accept while the screen differs from the store; on `placed` LOT05_W01 LE500 the
  score is above its chance (0.85 against 0.25) and the offset map has one clear peak within one
  map step of the placement; Accept stores the proof (`placement_accepted`). On `placed_approx`
  the score at the refined points matches the planted r (0.82); the map, which runs without
  refinement at the csv's own positions, says it is undecided and keeps the placement.
- F8. **Image features per position.** Package level: `tests/ml/test_posfeat.py`,
  `tests/data/test_pos_features.py` (W8-ml-position-features, W8-data-pos-features). In the
  window, on `placed_approx` LOT07_W01 LE500 (the Position features page): computing is refused
  without a proof; ROIs drawn on the mean structure are kept; Compute runs as a job with progress
  and Cancel (Tk thread held at most 16.9 ms; the job is 0.26 s on this fixture, so shown for
  this size only); the core mean against GLR_FSW_L0 is r +0.823, above chance 0.208 (truth
  +0.8235), while a background ROI is not above chance; Jumps has 72 rows; the Model tab lists
  the image features; the stale words appear when the ROI set changes. On the Place page a typed
  pixel size wins and clearing it brings the automatic one back, no flip is proposed by a feature
  that cannot tell neighbours apart nor while the turn is untold, and an ROI goes back to Whole
  when the csv, the care area or the folder changes. Test: `test_w_place.py` F8_1 to F8_7, G1 to
  G3. Whole words at 1280 x 775 (D-55): H1 to H4 and H2b pass since W10 (the status words, the
  Correlations first column and headings, the "Ref" heading, "Best point: ...").
- F10. **Lines between bars and the comparison with TEM (the owner, 2026-12-17/18; decision D-57;
  W9, W10).** Layout is judged at 1920 x 1080 and 2048 x 1152 (the owner: larger screens only);
  1280 x 775 is not a gate for these two screens. Package level: `tests/ml/test_fswlines.py`
  (x within 0.5 px, peak top and geometric centre median within 0.5 px, a start 6 px off lands
  on no neighbour, a wafer written the other way is proposed flipped, columns 12 px apart are
  found), `tests/data/test_lines_points.py`, `test_rois.py`, `test_lines_columns.py`,
  `test_tem_by_row.py`. In the window on `fsw` (`tests/ui/test_placing_lines.py`,
  `test_lines_rest.py`): the kind "Lines between bars" on the Place page takes one ROI per
  projection, proposes and stores the placement, says the direction and how it was told,
  refines both points and lets the user switch the one in use without a job; the ROIs are kept
  and offered to another csv of the same care area; the count mismatch is said; the Advanced row
  holds least match, least height, centre level, x pitch by hand and smoothing. On the Position
  features page "Against TEM" lists, on common rows with one n, the csv's own features and the
  image features against TEM beside the chance level: on LOT10_W01 (n = 60) GLR_FSW_L0 reads
  r +0.782 (planted 0.782) and a strip at the refined peak minus its ground +0.848 (the image's
  ceiling at the true points 0.909), chance about 0.31. The page says it is a screen, not a
  proof. Not shown: anything on a real image; every limit was set on simulated ones.
- F9. **Placement by profiles (the owner, 2026-12-17; decisions D-52, D-53).** In the window, an
  ROI, a click on a y-profile peak, on a csv position and on an x-profile peak pin the csv by
  order; "Use for this csv and care area" stores it; "Fit the other sites" lists every site; on
  `placed` the stored scale is within 0.5 % and every site's markers within 0.5 px of the truth
  (0.18 measured). On `placed_approx` (csv positions off by up to half a pitch) the far row (0.6
  pitch off) lands on its own peaks, the refined points are within 0.5 px of the true centres
  (0.17), and the wiped structure is reported not found and placed on no neighbour. Test:
  `test_w_place.py` C1, D1. On `placed_approx` the pick's scale is 0.00 % off on all six csv and
  care areas and the csv markers are within 0.22 px of `csv_px` (D-56; it was 0.45 to 6.84 % low
  and up to 9.49 px off before W8-ml-pin-scale). Test: D4.
- F10. **A flip the geometry cannot tell.** On an even grid flipped (`placed` LOT06_W01,
  `placed_approx` LOT08_W01 LE1000) the pick says "Undecided" and keeps the flip it started
  with; Flip x (and Turn 90 where the profiles cannot tell the turn) by hand pins it within
  0.5 px; a grid with a gap (LOT08_W01 LE500) is decided by the fit and says so. Test: C2, D2, D3.
- F11. **The placing screen's budgets (ui.md 9, D-54).** A site of 600 positions on a 2048 px
  image: draw, pick and drag each hold the Tk thread under 50 ms; the profiles and the fit run
  as jobs whose calls return at once and during which the Tk thread is never held over 50 ms.
  Test: E1. The site step read 40.4, 39.5, 42.1, 40.2 and 38.8 ms (medians of five runs alone on
  a quiet machine; single steps 28.2 to 42.4) and 39.3 ms in the check; the earlier 39.7 to
  79.4 ms had another role at work.

- F12. **Two tabs and the step bar (the owner, 2026-12-18; decision D-59).** "Image features" is
  a main tab after Images. A folder chosen on one is the choice on the other, and the csv, care
  area, site and channel are kept across the steps. The step bar shows five steps; one that
  cannot be entered is disabled and says why. The Place page shows one step's controls and a
  summary line per finished step; in the kind lines the Grid rows are hidden until "Adjust by
  hand". A channel has one shown name (BSE, SE 1 to SE 4, SumEx). No widget changes place or size
  on a step change or when data arrives. Judged at 1920 x 1080 and 2048 x 1152. Tests:
  `tests/ui/test_imgfeat.py`, `test_layout_stable.py`; in the window `tests/e2e/test_w_place.py`.
- F13. **The image recipe, from settings to prediction (decision D-58).** On `fsw_recipe`: a
  recipe kept from one csv runs on the other csv of the care area as a batch, one csv after
  another, off the Tk thread; each csv ends done or refused with its reason; a site that fails
  its own gate is skipped with its reason and the csv goes on (the die is skipped, not the
  wafer). Two csv set up by hand with the same settings carry the same digest. A model trained
  on image features keeps the digest; training on csv made under two digests is refused and
  names them. Prediction on a csv whose features were made under other settings is refused with
  the csv, the feature and what differs; the dies of skipped sites are left out and counted.
  The comparison A, B, C runs on the same rows and folds and says one sentence by its rule: on
  five wafers, LOWO, n 540, RMSE A 2.246, B 1.870, C 1.859. The three runs are one group in
  Experiments. Tests: `tests/data/test_recipe.py`, `tests/ml/test_recipe.py`, `test_groups.py`,
  `tests/ui/test_recipe.py`, `tests/e2e/test_fsw_recipe_fixture.py`.
- F14. **16-bit images (the owner, 2026-12-18; decision D-60).** On `fsw_recipe_16bit` (dark
  level 1200 to 3000, span 42000, read noise 9 counts) the whole pipeline of F13 gives the same
  verdicts as on 8-bit, on seeds 11, 23, 37 and 41 (LOWO B 1.852 against 1.854 at seed 37). The
  fingerprint keeps the bit depth: 8-bit features are refused for a 16-bit model and the
  reverse; a fingerprint kept before W12 says "Bit depth unknown" and agrees with either, with
  a warning. Tests: `tests/data/test_depth.py`, `tests/e2e/test_fsw_recipe_16bit.py`.
- F15. **The owner's scale: 2000 x 2000, 16-bit, 90 sites a wafer, 2,280 lines a site.** A batch
  reads one site's image at a time through a reader that pickles under 400 bytes, for every
  channel, SumEx included; SumEx is written at the scan (about 12 MB a site) and never computed
  by a reader. The job's working set grows by 22 MB from 30 to 90 sites; one csv takes 83 to
  93 s on the Internal channel; a csv shifted by (11, 13) px keeps 90 of 90 sites. Tests:
  `tests/ml/test_owner_scale.py`, `tests/data/test_image_file.py`, `tests/ui/test_lazy_images.py`,
  `tests/e2e/test_probe_flat_memory.py`; the probe is `python -m tools.bench.probe_16bit_site`.
- **Not shown under F12 to F15.** Anything on a real image: every limit was set on simulated
  ones, and only the owner can run real data. The peak working set of a whole 90-site job after
  the growth fix (the probe was not run again; before it, 487 to 495 MB). The kind grid's
  refinement at this scale (it keeps a copy per site). A 16-bit image seen in the viewer. The
  Place page's line for a missing SumEx file. A recipe kept before the typed settings were
  stored must be kept again.

## G. Latency (the owner's first requirement)

Measured with `tools/bench/` using `semlab.runtime.StallMonitor` on the application's own Tk loop. The
bench drives the application through a scripted session and prints one line per scenario with the
numbers; a scenario fails when it breaks its budget from `ui.md` section 9.

- G1. Startup: time from process start to the window being mapped.
- G2. Stall during work: while a 200,000-row csv loads, a 5,000-file folder scans, thumbnails are
  generated and a three-scheme validation runs, all at once, the Tk loop's lateness is p99 under 50 ms
  and never over 100 ms.
- G3. Tab switching during G2: each of 30 switches round the six tabs paints within 50 ms, and no job
  is cancelled or restarted by a switch (job ids and states compared before and after).
- G4. Chart draw time for 5,000 points and for 200,000 points; VirtualTable repaint time at 1,000,000
  rows; filter keystroke lateness over 10,000 rows.
- G5. Alignment search time on `real` for each TEM file (600 positions per die), including the worst
  case `line_full` (600 against 600 over 50 dies), and the time to build the 30,000-row modelling table.
- G7. Scale: the position diagram with 600 points, "Across structures" with 50 dies of 600 positions,
  and the parity plot with 30,000 points each draw within their budget, with labels that do not overlap
  (the bench saves a PNG of each for the main session to look at).
- G6. Supersede: 20 context changes fired 10 ms apart produce exactly one drawn result per view, the
  last one.
- G8. **Plot size.** A chart of 1,440 by 960 draws its title, tick labels, legend text and markers at
  least 1.6 times the size they have at 480 by 320 (measured from the items: font size, oval
  diameter), with "Grow with the window" on, and at the same size with it off. Ctrl+= three times
  makes every chart of the visible tab larger and the setting is still there after a restart. At user
  factor 2.0 on the 600-point die map, the 30,000-point parity plot and the 72 by 40 heat map: no two
  texts overlap, no text leaves the canvas, markers do not merge into a band, and each redraw holds
  its budget. Changing the size never stalls the Tk thread over 50 ms.

## H. What version 1 does not do

Stated so nobody builds or tests it: models other than RidgeCV; deep image features; an alignment per
single die (the per-die result is shown and flagged, the stored alignment is per location group, for
all wafers or one wafer); editing a SEM csv; several users on one workspace at the same time; a
packaged installer.
