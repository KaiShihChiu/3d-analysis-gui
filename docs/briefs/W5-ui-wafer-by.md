# W5-ui-wafer-by: the window offers what W5-data-wafer-by built

For builder-ui. Plan item `W5-ui-wafer-by`, after `W5-data-wafer-by` and `W5-ui-registry`. Owner,
2026-12-15 (requirements.md section 2, the last bullet, lines 1 to 4); decisions D-41, D-42, D-43.
ui.md has the text: section 2 "What a wafer is, per collection", section 3 "Create TEM dataset from
file" (the Dataset column), section 5 "Series", section 6 "Validation" (per csv).

1. The Group dialog and the Collections card: "A wafer is: Each csv | Lot + Wafer id". Each csv
   is the default (decision D-45; the owner: one csv is always one wafer), a small choice on the
   dialog's second line. Changing it reloads the collection as a job; every tab's Wafer list names
   the csv. builder-data's default change renames the wafers your tests see on a collection:
   start from the list in its Requests and bring tests/ui back to green first.
2. The TEM dialog's Csv line: a Dataset column of the file, or one csv picked from the registered
   SEM csv (path beside the name; the context's csv proposed), or none (decisions D-42, D-46; the
   owner: a TEM file with only die and T columns is assigned to a csv directly). The live count
   "names 6 csv, 5 of them registered" and the names no csv has. The TEM datasets card says what
   each dataset is assigned to and has Assign to csv... and Add file... (ui.md section 3). The
   TEM editor shows `DATASET` as a drop-down of the csv.
3. Every reader of TEM for matching moves from `tem_values` to `Workspace.tem_for`; what it left
   out (`attrs["unmatched"]`) is said once in the line under the context bar.
4. Series: Auto, Rows only, Columns only, Row r, Col c; stored through `set_alignment_series`;
   Suggest, the search after a main feature is picked and the check per wafer pass it; the status
   line says "rows only" when it is not Auto.
5. Model tab under an Each csv collection: "Site is unique: per csv / by number"; the experiment's
   details say what a wafer was.

The owner on assigned TEM: "the alignment after it is the same flow, and the automatic alignment
can be done together as it is now." Nothing in the Alignment tab asks how TEM found its csv: the
walk below goes on through Suggest, Use this alignment for the project, and the check per wafer.

Done when a walk on a set of 4 csv that all say lot A, wafer 1 (builder-data's or qa's fixture)
shows: Each csv with nothing chosen, 4 wafers in every list, TEM with a Dataset column
matched 4 of 4, LOWO with 4 folds, LOFO with one fold per site of each csv; and the same walk on
sample_data under the default gives the metrics of before to the last digit shown.

## TEM that finds no csv must say what to do

qa measured it on sample_data: `LOT01_grid.csv` and `LOT01_line.csv` both hold LOT01/W01 and
W02, so under the default `tem/grid_row.csv` (lot and wafer only) matches 0 of 24 dies on "All
SEM csv". That is the rule (contracts 1.8, "Data of the other shape"). A user must never be left
at "0 dies with TEM": the line under the context bar says "TEM tem_grid_row names lot LOT01,
wafer W01, which is in 2 csv (LOT01_grid, LOT01_line): assign it to a csv, or set the collection
to Lot + Wafer id" and its two words open Assign to csv... and the collection's choice. The walks
and tests on sample_data that mean the old shape set Lot + Wafer id.

## From main's reading of the W5-ui-registry captures (walk6)

Your W5-ui-registry run was not integrated: its check failed 12 tests on builder-data's unfinished
edits (E-338, E-339). Start by running `checks/builder-ui.py` on the tree as it is now and sort
what fails by builder-data's list (a collection's wafer named by its csv) and anything else.

1. **The role list is too short for its work.** `03-csv-roles-marked` and `04-csv-role-picker`:
   3 lines of 22 columns show at 1280 by 775, 5 at 2048 by 1152, while the Files table keeps 8
   and 12 rows and the right half of the details card is three lines of text over empty room.
   The owner asked for this list to set many columns quickly; a csv has 30 or more. With a SEM
   csv or a collection selected the list shows at least 8 lines at 1280 by 775 and 14 at 2048 by
   1152: the splitter gives the details card the room (and remembers what the user then drags),
   or the card has a control that makes it the tall one. The summary text may go under the
   buttons or into one line; the list may also take the card's full width with the buttons above.
2. **The note covers what it is about.** "1 SEM csv file could not be read: see its Status in the
   Files table" lies over the Wafers and Dies cells of the Collections card and over the TEM
   datasets buttons in every capture of the walk. A note never covers a control or a number:
   say how long it stays, and put it where nothing is under it (the status line has the room).
3. The role list's first show on a collection of 20 csv (0.73 to 0.85 s) waits for
   `Workspace.sem_roles` (builder-data, W5-data-meta-filter, E-337); move to it when it exists.

## The experiment record (builder-ml's finding, W3-ml-predict-report)

`data` of the record is free JSON and takes `data["wafer_by"]` and `data["where"]` as they are
(keys must be strings; a tuple comes back as a list). Neither shows in the experiments list unless
you show it in the details, which is what is asked. A stored model keeps its training wafers under
the names the training frame used and does not record `wafer_by` itself: read it from the
experiment the model links to, and where Predict's target names its wafers by another rule than
the model's training did, say so in the Predict report line instead of showing every wafer as
unseen. `predict_report` on 119,000 rows is now 24 ms (164 ms before): the Predict trace of E-316
is rerun in W4-ui-budgets, not here.

## What builder-data built and asks of you (W5-data-wafer-by, integrated)

Contract 1.8, "Accepted as built (2026-12-15, builder-data W5-data-wafer-by)", and 1.5 point 10.
On the tree as it is, `checks/builder-ui.py` fails 12 tests and 1 error; builder-data sorted them:

- **(b) The window joins TEM itself, by `tem_values`, to rows whose wafer is now the csv.**
  `TemCache.get` (semlab/ui/project.py near 791) reads `tem_values`. It reads
  `ws.tem_for(tem_id, collection_id=cid)` (or `dataset_id=`), cached by (tem id, side). Callers
  to go through: images_jobs.py:219, models_jobs.py:351, predict_jobs.py:731, project.py:574 and
  742 (and `tem_dies` near 527, `_holds_any` near 722), alignment.py:177, 354, 403, 433, 538,
  640, features.py:91, model_jobs.py:110 to 121 and 249; dialogs.py:65 (`tem_long_to_grid` now
  has DATASET); alignment.py:686 `_assign_tem_wafer_job` becomes `ws.assign_tem`. Failing for
  this: test_tabs.py:452, 599, 713, 312; test_predict.py:117, 210, 264, 471; test_tabs_e.py:157.
  Its probe on tests/ui's own project: `tem_values` joined finds 0 of 5 and 0 of 24 dies,
  `tem_for` 5 of 5 and 24 of 24.
- **(a) Names only.** test_tabs.py:392 expects ('LOT01','W01'), now ('LOT01','LOT01_grid:W01');
  test_tabs.py:629 ("LOT02","W01") is ("LOT02","LOT02_grid:W01"); test_predict.py:448's wafers
  become `<csv>:<id>`.
- The searches of the window (alignment.py:268, 284, 414, 605, 626) and every
  `suggest_main_feature` call pass `only=ws.alignment_series(tem_id, carearea)`.
- `StallWithRealJobsTest` missed its stall budget in one of builder-data's two runs (p99 91 ms):
  timing; G2/G3 is paused, do not chase it here.
- A `_pred.csv` keeps the csv's own LOTID and WAFERID cells (D-28); only the report names the
  wafer as the collection does.
- builder-data is in W5-data-single-csv while you work: `Workspace.load_sem_dataset(dataset_id)`
  (one csv as a collection of one, wafer named by the csv) and `tem_for(dataset_id=)` in that
  spelling will appear under you. A test of yours on a single csv may change its wafer name in
  the middle of your run; that one change is expected, anything else is not.

Order for this run: first the TemCache move and the names, until `checks/builder-ui.py` is
green on collections; then the five numbered parts at the top; then the role list's height and
the note. If the run cannot hold all of it, hand back with the check green and say what is left.
