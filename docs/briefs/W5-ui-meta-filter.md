# W5-ui-meta-filter: the Model tab's Rows line, and what main found in the W5-ui-wafer-by captures

For builder-ui. Plan item `W5-ui-meta-filter`, after builder-data's `W5-data-meta-filter`.
Owner, 2026-12-15 (requirements.md section 2: roles set in the Registry "so that filtering at
training is easier"); decision D-44; ui.md section 6, the bullet "Rows"; contract 1.6, "Rows kept
by metadata". Your W5-ui-wafer-by run is integrated; main read walk2 at both sizes.

## 1. The Rows line (the item)

- A line "Rows: all" in the Model tab's setup opens a small list of conditions: a metadata
  column of the SEM data, and the values kept (a checked list with row counts from
  `Workspace.meta_values`: nothing is loaded to show it; a column of more than 200 values is
  said, not listed). Several conditions are joined by "and".
- Applied before the table is built, where the care area is (`where=` on the loads): the line
  then reads "Rows: RECIPE = A; TOOL = T1, T2 (61,200 of 81,625 rows)".
- Recorded with the experiment (`data["where"]`) and shown in its details; a model's details say
  it too; Predict with a stored model does not apply the conditions and says so in its report line.
- A condition whose column a csv of the collection lacks, or that leaves no die with TEM, is said
  in the readiness list with what to do, never as an empty table.
- Done when, on qa's `by_dataset` preset (`RECIPE` A/B, `TOOL` per csv; counts in `truth.json`):
  the list shows the truth's counts without a load job; a run on RECIPE = A trains on that
  value's rows only and its details name the condition; a run with no condition gives the
  metrics of before to the last digit shown. Captures at both sizes.
- The collection role list moves to `Workspace.sem_roles` (E-337): first show under 0.5 s on
  20 x 238k; quote it.

## 2. The Registry at the owner's size: main's requirement was wrong, and the result shows it

`walk2/2048x1152/02-csv-roles.png`: the role list has its 14 lines, and the Files table shows
**one row** (the second is cut), the Sources list one line, and the right half of the details
card is four lines of text over an empty area 1,100 px wide. `walk2/1280x775/10-...png`: the same,
Files one row. Main asked for "at least 8 and 14 lines" and said nothing of the Files table; the
table is where a file is picked, so one row there is worse than what the lines gained.

- The requirement now: at 2048 by 1152 at 125 %, Files at least 6 rows **and** the role list at
  least 12 lines; at 1280 by 775 at 100 %, Files at least 3 rows and the role list at least 6
  lines; with nothing selected the Files table has the room.
- The room is there, to the right. On a window wide enough (say from 1,500 px at 100 %) the
  details card stands **beside** the Files table instead of under it (Sources | Files | Details,
  with Collections and TEM datasets under them), so both are as tall as the tab; under that width
  they stack as now with the heights above. The summary text goes under the buttons in either
  layout. If you find a better arrangement that meets the row counts, build that and say why.
- The splitter the user drags is still remembered, per layout.

## 3. Small things from the same captures and your "left"

- A note that pops up at the bottom right ("2 experiments #1 to #2 saved  Register model...")
  lies over the TEM datasets buttons (`1280x775/10`: "Assig" is all that shows of Assign to
  csv...). No note covers a control: say where notes go and how long they stay.
- The Alignment tab's "assign to a wafer" still assigns a lot and a wafer. Under Each csv it
  assigns a csv (`ws.assign_tem`), by the same dialog as the Registry's.
- Assign to csv... matches a group that has no Dataset value by its dies, so it could take
  another group's rows on the same die. Match by what the group says (lot, wafer and dataset
  cell), and add the test with two groups on one die.
- At 1280 by 775 the Model tab's feature table shows only its header. Say what it would cost to
  show 4 rows there (D-40: every control reachable; a table need not show rows, so this is a
  finding first).
- `tests/ui` runs 405 s; the check's limit is now 540 s. Say the suite's time, and which tests
  are the long ones.

## Not here

G2/G3 (paused by the owner), and W4-ui-budgets (its own item: tests/ui takes the quiet-machine
rule from tests/_timing.py; `predict_jobs._member` passes `groups=` and `predict_table=`, E-334;
the Predict trace rerun, E-347).

## What builder-data built (W5-data-meta-filter; contract 1.6, "Accepted as built")

- `where=` is the last keyword of `load_sem_collection`, `load_sem_dataset`, `load_sem_member`;
  `filter_rows(df, where)`; `Workspace.meta_values(column, collection_id=, dataset_id=,
  carearea=, limit=200)` with `attrs["more"]` and `attrs["note"]`, no table read (0.17 s for a
  column of the 20 x 238k set at CPU 48 %).
- `Workspace.sem_roles(dataset_ids)`: 0.019 to 0.021 s on 20 x 238k; `_member_roles`
  (registry.py near 308 to 327) moves to it. **Before a csv's first load it gives the roles the
  scan proposed, not the ones the load settles** (on `by_dataset`, NOTE shows as a feature and
  the load makes it metadata, D-33). So: the list shows at once from `sem_roles`; the lines of a
  csv never loaded are marked as proposed ("as scanned") and a job in the background loads
  those csv and settles them; Apply is not offered on a proposed line until it is settled, or
  it settles first. Say what you built.
