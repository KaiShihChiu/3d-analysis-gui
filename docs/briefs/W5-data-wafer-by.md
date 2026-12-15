# W5-data-wafer-by: a csv can be a wafer, TEM can name its csv, the search can keep to rows or columns

For builder-data. Plan item `W5-data-wafer-by`. Owner, 2026-12-15 (requirements.md section 2, the
last bullet, lines 1 to 4); decisions D-41, D-42, D-43. The owner put these before everything else.

The contract has the text, written before the code; where the built form differs, say so in the
hand-back with the reason and main changes the text:
- 1.4: `TemMapping.dataset`, and the bullet "A TEM row may name its csv" (long form `DATASET`).
- 1.5 point 10: "Rows only, columns only" (`only=("row", None)`), `set_alignment_series`,
  `alignment_series`.
- 1.8: `wafer_by` on `sem_collections`, `create_sem_collection`, `set_sem_collection`; the bullets
  "Or a wafer is one csv dataset" and "TEM finds its wafers through `Workspace.tem_for`".
- 2.2: the note under `group_labels` (nothing to build in semlab.ml).

## 1. `wafer_by` on a collection (D-41)

The owner's data: csv files whose WAFERID cells coincide, or say nothing useful, and "a different
name is a different wafer". Today two such members are read as one wafer and the later one's rows
are left out with a warning. That is the wrong answer for this owner.

- **The owner, asked whether one csv is always one wafer: "always" (decision D-45).** So
  `"dataset"` is the default: a new collection, ALL_SEM, and a collection stored before this.
- `"dataset"`: WAFERID = the member's dataset name, LOTID stays the csv's own, the csv's wafer
  cell in `WAFERID_CSV`; a csv that holds several (LOTID, WAFERID) gives one wafer per id, named
  `<dataset name>:<wafer id>`, never one folded wafer; no row is left out for a wafer already
  held; the plan, the facts, the keys files, `dies=` and `load_sem_member` follow; `wafer_by` is
  in the collection facts' key.
- `"ids"` is kept as a choice and behaves to the last cell as today.
- The default changes the wafer names that every other role's tests see on a collection. Your
  own tests change in this run. List in Requests, for builder-ui and for qa, every place you know
  where a test or a stored key names a wafer of a collection (per-wafer alignment keys, coverage
  rows, `_pred.csv`), so that their next runs start from a list. Their suites may fail on those
  names until then; main runs their items next and knows it.
- Prove with numbers: a set of your own of 4 csv that all say lot A, wafer 1, with the same dies:
  under `"ids"` the rows kept and the warning as today; under `"dataset"` every row kept, 4 wafers,
  `group_labels` (import it only in the test) gives 4 LOWO groups and one LOFO group per site of
  each csv. Every fixture under `"ids"`: code before against code after, 0 cells different. Every
  fixture under `"dataset"` against `"ids"`: the same rows in the same groups (the STR and DIE
  tables equal once the wafer names are mapped), and sample_data's csv of several wafers gives
  "name:id" wafers.
- The cache versions: say which change and why (cache_fields.py must stay OK).

## 2. The TEM `DATASET` column and `tem_for` (D-42)

- `TemMapping.dataset`, the sniff's proposal, the long form's `DATASET`, the grid form; a stored
  TEM dataset from before reads as `DATASET == ""`; `append_tem_values` and `replace_tem_values`
  carry the column.
- **Assigned directly (decision D-46; the owner: "the TEM file holds only die, T<n> and so on,
  and we assign the TEM to a csv").** `TemMapping.default_dataset`, and
  `Workspace.assign_tem(tem_dataset_id, sem_dataset_id, rows=None)` as contract 1.4 says. Prove:
  a TEM file with die and T columns only, read with `default_dataset`, matches that csv of the 4
  csv set and no other; a second file appended for another csv; `assign_tem` moves rows.
- **One flow after it (the owner: "with the assignment, the alignment after it is the same flow,
  and the automatic alignment can be done together as it is now").** No branch for assigned TEM in
  the search, the project's alignment, the check per wafer or the builders: prove it as equality
  (contract 1.8, "After `tem_for` there is one flow"), on per_wafer: its TEM with lot and wafer
  against the same values with only an assigned csv per file.
- `Workspace.tem_for(tem_dataset_id, collection_id=None, dataset_id=None)` as the contract says,
  with `attrs["unmatched"]`; `tem_coverage` gives the same answer in `note` and names a csv that
  no member has. Name matching: exact, then without regard to case, then with or without `.csv`;
  two members answering is no match. Never by guess.
- Prove: the four combinations (collection by ids or by dataset, TEM with or without DATASET) on
  the 4 csv set and on sample_data, each with the expected matched and unmatched counts written
  before the run.
- builder-ui will move its callers from `tem_values` to `tem_for` in its own run; list in Requests
  every caller in `semlab/ui` that you see reading `tem_values` for matching.

## 3. Rows only, columns only (D-43)

- `only=("row", None)` and `("col", None)` in `search_alignment`; the empty case's `reason`.
- `set_alignment_series` / `alignment_series`, stored with the TEM dataset and the care area as
  the main feature is; every automatic search inside `semlab.data` that runs a search of its own
  (project alignment, anchors, the check per wafer) passes it. Say which do.
- Prove: on grid_row TEM, `("row", None)` finds the row found by Auto with the same score, and
  `("col", None)` gives no candidate of a row; the timing of the search against Auto.

## Standing

Python 3.8; no file of another role is edited; isolated before and after trees for the equality
claims (R-110); the split of the time before any speed claim (R-137). The metadata filter
(`filter_rows`, `meta_values`: contract 1.6) is the next item, W5-data-meta-filter: do not start
it, but say in Discovered what in the facts it will need.
