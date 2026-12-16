# W7-csv-label: a csv can be given a display name, and charts show it (decision D-49)

Owner, 2026-12-16: "can we give a csv an extra name, and have it shown when we plot?"

## The decision (D-49; the main session's reading, the owner may overturn it)

- A SEM csv (`sem_dataset`; one csv is one wafer, D-45) may be given a **display name**: free text,
  optional, set and cleared by the user in the Registry.
- The display name is for reading only. **The csv's own name stays its identity**: TEM that names a
  csv (the Dataset column, an assigned csv) names the file's name, never the display name; keys,
  caches, facts, stored alignments, experiment records and the names of saved files use the csv's
  own name, lot and wafer as today. Giving, changing or clearing a display name rebuilds nothing,
  invalidates no cache and changes no number.
- Where the window names a csv or its wafer for the reader (chart titles, legends, hover text, the
  Wafer list of the top bar, wafer columns of tables, the wafer maps of Features and Predict), it
  shows the display name when there is one, and "LOT / WAFER" as today when there is none. The
  Registry shows both, and a tooltip on a display name gives the csv's own name, lot and wafer.
- Two csv may not share a display name (the reader could not tell them apart), and a display name
  equal to another csv's own name is refused for the same reason. The refusal says which csv has it.
- A saved inference output and an experiment's record keep the csv's own names. The record's
  details show the display name of today beside them when there is one.

## Part A, builder-data

1. The workspace stores a display name per SEM csv (`sem_dataset`; `SCHEMA_VERSION` up by one, an
   older workspace opens and gains the empty value; say what the first open writes).
2. A call to set and clear it (your name for it; `set_sem_label(sem_dataset_id, label)` is a
   proposal), which strips the text, takes "" or None as "none", and refuses the two duplicates
   above with a `WorkspaceError` or `DataError` whose message names the other csv.
3. The calls the UI lists csv and wafers from (`sem_datasets()`, the collection's members and plan,
   whatever `semlab/ui/project.py` reads for its wafer labels: read it, do not edit it) give the
   display name, so the UI needs no query of its own. One helper that turns (lot, wafer) or a csv id
   into the display name for a whole collection in one call, not one query per wafer.
4. Proof that it is display only: with a display name set on two csv of `by_dataset` and of the
   sample, `collection_facts`, the modelling tables and the inference output are equal to those of
   before to the last value, no cache file is written again, and TEM that names a csv still finds it
   by the csv's own name.
5. In Requests to main: the exact contract words (1.x and the signature); to builder-ui: the calls
   and fields as built, for part B.

Check: `checks/builder-data.py` green. Follow your skill on changing what others read (schema
version, cache fields). Tests in the background, no visible window.

## Part B, builder-ui (after part A and after W7-ui-fit-and-radius)

1. Registry: the csv list shows a column "Display name"; a double click (or F2) on the cell edits
   it in place, Enter stores, Esc leaves it, empty clears; a refusal is said beside the cell.
2. Every place of the decision's third point reads one function (in `semlab/ui/project.py`, beside
   `wafer_label`), so a new chart cannot forget it. A change of a display name repaints the visible
   tab and marks the others stale; it starts no job on the data.
3. A long display name is cut with "..." where the place is narrow (a chart title, a legend line, the
   top bar) and whole in the tooltip; nothing is pushed out of the window at 1280x775.
4. Captures at 1280x775 (96 and 120 dpi) and 2048x1152 at 120 dpi: the Registry edit, a Features
   wafer map, the Model results legend, the Predict page and the radius chart with display names.

## Part C, qa (after part B)

An acceptance line for D-49 in the window on `by_dataset`: the display name is shown where the
decision says, the csv's own name still matches TEM, numbers do not move, a duplicate is refused.
