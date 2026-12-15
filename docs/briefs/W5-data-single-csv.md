# W5-data-single-csv: one csv picked alone names its wafer as the collections do; then the metadata filter

For builder-data. Plan items `W5-data-single-csv` (this run) and, if the run allows after it is
proved, `W5-data-meta-filter` (E-337). Do the first whole before touching the second; hand back
after the first if the second would be half-built.

W5-data-wafer-by is integrated. Contract 1.8 has its "Accepted as built" bullet and the rule for
this run: "One csv picked alone is a collection of one (to be built: W5-data-single-csv)".

## 1. The single csv (the owner: one csv is always one wafer)

What you listed in your hand-back is the task:
- `Workspace.load_sem_dataset(dataset_id, ...)`: one csv as a collection of one member under
  ALL_SEM's rule (the rename and `WAFERID_CSV`); `load_sem` and the table cache stay the file's
  cells. It takes what the window needs of a single csv today (care area, `dies=`, facts): say the
  signature you built and which of `load_sem`'s callers in semlab/ui should move (a list with file
  and line, as you did for `tem_values`).
- `tem_for(dataset_id=)` and `tem_coverage(dataset_id=)` in that spelling; the alignments stored
  for one csv read through the rename; `predict_report`'s seen and unseen wafers then agree
  without a change in semlab.ml (say if they do not).
- Tests: the training wafers of a model trained on ALL_SEM, a member read alone and the same
  member inside ALL_SEM carry one name; under `"ids"` before against after, 0 cells different on
  every fixture; qa's `by_dataset` preset (`tools.synth`, 6 csv all saying LOT01/W01) read csv by
  csv gives 6 different wafer names.
- per_wafer_edge at care area 500, "groups same: False" under the two rules with equal rows and
  tables: find out what differs and say whether it is a name in a note or a real difference.

builder-ui is moving the window to `tem_for` at the same time (W5-ui-wafer-by). Do not change
what `tem_for(collection_id=)`, `load_sem_collection` and `collection_die_rows` return; the
single-csv spelling of `tem_for(dataset_id=)` is the one change it will see, and its brief says so.

## 2. The metadata filter (W5-data-meta-filter; contract 1.6, "Rows kept by metadata")

- `filter_rows(df, where)`, `where=` on `load_sem_collection`, `load_sem_member` and
  `load_sem_dataset`, applied where the care area is; a few-row load stays a few-row load.
- `Workspace.meta_values(column, collection_id=None, dataset_id=None, carearea=None, limit=200)`
  from stored counts, no rows loaded (your note: the distinct meta cells per member kept beside
  the member facts; say the version that moves).
- `Workspace.sem_roles(dataset_ids)` (E-337): each member's header columns and stored roles with
  no row read; builder-ui's collection role list then first shows under 0.5 s on 20 x 238k
  (0.73 to 0.85 s today; 28 to 36 ms a member through `load_sem(...).roles`).
- qa's `by_dataset` preset has `RECIPE` (two values, the same split in every csv) and `TOOL`
  (one value per csv) with the expected row counts in `truth.json`.

## Standing

The data suite runs in 202 s of the check's 240 s: main raises nothing yet; keep new tests on the
shared fixture trees and say the suite's time. Python 3.8; isolated before and after trees for
equality claims; expected counts before each run; numbers with their CPU baseline; no window.

## Part 2 goes on as W5-data-meta-filter: main's answers to your two questions

Both are in contract 1.6 ("Two things settled before the build"):
1. `where=` with `facts=` keeps the whole collection's groups, grids and die pitch, as `dies=`
   does; `where` is not in the facts' key. A condition keeps rows, not positions.
2. The per-csv metadata counts live in a file of their own beside the member facts
   (`<table key>.meta.pkl`, its own `META_VERSION`), as the keys file does; `FACTS_VERSION` does
   not move. `Workspace.sem_roles(dataset_ids)` may read that file or the database.
Also `where=` on `load_sem_dataset`, and E-364 is qa's (the "Dataset column" words in a note).
