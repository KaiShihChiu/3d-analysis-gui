# W6-scope-rows: the rows condition belongs to the data scope (decision D-48)

For builder-data (part A), then builder-ui (part B), then qa (part C).
Owner, 2026-12-16, on the Rows line of the Model tab (D-44): "not so sure about the filter, think
about it". Main's answer is decision D-48; the owner may overturn it, so build it so that the
condition's place is one module's matter, not spread over every tab.

## Why the Model tab alone is the wrong place

The owner's rule for the care area: alignment and training are filtered in advance and never
mixed, because the rows are measured under other conditions. A metadata condition (a recipe, a
tool, a re-measurement) is the same kind of thing. As built:

- the alignment and the main feature are found on every row of the care area, and the training
  then leaves some of those rows out: the model is fitted at positions chosen with rows it never
  sees;
- the Features tab plots rows the model never sees, so the user cannot look at what the
  condition keeps before training;
- Predict ignores it;
- the user finds it only in one tab, after the alignment is done.

## What is asked

One condition, in the top bar with SEM data, Wafer, Care area and TEM, kept with the project,
obeyed by every tab.

### Part A, builder-data

1. Everything that reads SEM rows for a tab takes `where=`: the loads have it; add it where it is
   missing on the way to the Features tables, to `suggest_main_feature`, to the alignment search
   and its "R2 here" check, to `tem_coverage` / `collection_die_rows` where they count rows or
   dies, and to the predict table. With `where=None` every result is equal to that of before,
   cell for cell: prove it on by_dataset and on the 20-csv set.
2. A stored alignment says the condition it was found under (`where_key` of rows.py, empty for
   none): `set_alignment_series` / `alignment_series` and the project-level alignment record carry
   it; reading an alignment with another condition gives it back with a mark that it differs, it
   does not vanish. Schema and cache versions as your rules say; `cache_fields` updated.
3. `meta_values` also says in how many csv each value lies and whether the column is constant
   inside every csv (with one csv per wafer such a column is a choice of csv, and the window says
   so).
4. Timing: the first show of the condition's list stays without a table read; a tab switch under
   a condition costs no more than without one beyond the row mask itself: measure on 20 x 238k.

### Part B, builder-ui (after part A)

1. Top bar: `Rows` after Care area. It reads "all" or the condition cut to fit, with the whole
   text and the rows kept in a tooltip; a click opens the list of today (`semlab/ui/rows.py`:
   column, values, row counts, and now "in n csv"). It is part of the project's state as the care
   area is.
2. Features, Alignment, Model and Predict read the scope's condition. The Model tab's Rows line
   stays as a line that shows it with the rows kept and opens the same list ("Change..."), so the
   count the user trains on is still said where they train.
3. Alignment: when the stored alignment was found under another condition than the scope's, the
   tab says which ("found under RECIPE = A; rows now: all") and offers to search again; it does
   not search by itself and does not drop what is stored.
4. Predict applies the scope's condition to its target, and its report line says when it differs
   from the condition the model was trained under (the record has it).
5. A condition that keeps no row of the scope is said in the top bar itself and in each tab's
   empty state with "Change rows...", never as an empty plot or table.
6. Changing the condition repaints the open tab under the budgets of a care-area change (ui.md
   9); other tabs refresh when shown.

### Part C, qa (after part B)

Acceptance lines for D-48 (one condition, every tab; the alignment's mark; Predict's line), proved
on by_dataset with RECIPE and TOOL; E28 (the Model tab's Rows) rewritten to the scope.

## Check

Each role's own check, green at hand-back. Tests in the background: no visible window.

## (Moved to W6-ui-small, not part of this item) Small things from the W4-ui-budgets captures

1. Model tab at 1280 by 775 (`walk4/1280x775/03_rows_applied.png`): with the wafers shown, the Run
   card is cut at the bottom of the left pane and the Run button is under the fold (the pane
   scrolls). The Run button and the progress bar are the one thing of that pane that must always
   be in sight: pin that row at the pane's bottom, outside the scrolled part.
2. Features tab at 1280 by 775 on a 125 % display (`walk45d/1280_125/02_features_maps.png`): the
   chart buttons (Wafer map, Across structures, Distribution, Scatter...) run under the "Chart"
   drop-down, which covers "Scatter". Not a target size, but one control over another is never
   right: let the buttons give way (the drop-down alone on a narrow card, or a second line).

## What builder-data built for part B (W6-data-scope-rows, integrated; its hand-off, copied)

- to builder-ui: part B of W6-scope-rows. The exact signatures, as built:
  - `ws.load_sem_collection(cid, features="union", carearea=, where=w)` and `ws.load_sem_dataset(did, features="union", carearea=, where=w)`.
  - `ws.collection_facts(cid, carearea=, features="union", cancel=, progress=, where=w) -> CollectionFacts` (`.where`).
  - `ws.load_sem_collection(cid, features="union", carearea=, dies=, facts=facts_w, where=w)`.
  - `ws.collection_die_rows(cid, dies, carearea=, features="union", facts=facts_w, where=w)`.
  - `ws.tem_coverage(tem_id, collection_id=|dataset_id=, carearea=, where=w)`. Notes say "die(s) ... ha(s/ve) no row where RECIPE = A", and `attrs["where"]` holds the condition.
  - `ws.collection_plan(cid, carearea=, features="union", cancel=, progress=, where=w)` and `ws.load_sem_member(plan, did, cancel=, where=w)`.
  - `suggest_main_feature(df, features, tem, top=, cancel=, progress=, facts=, only=, where=w)`.
  - `search_alignment(points, tem, grid, feature, min_pairs=, allow_partial=, die=, slope_sign=, only=, where=w)` and `alignment_pairs(points, tem, grid, spec, die=None, where=w)`.
  - `build_model_table(..., facts=, where=w)`, `build_die_table(..., facts=, where=w)`, `build_predict_table(..., facts=, groups=, where=w)` and `die_aggregate(df, features, how="mean", where=w)`.
  - `ws.save_alignment(..., feature=, where=w)`, `ws.save_project_alignment(..., feature=, where=w)` and `ws.set_alignment_series(tem_id, carearea, only, where=w)`.
  - `ws.alignment_rows(tem_id, sem_id, carearea=, where=w)` and `ws.project_alignment_rows(carearea=, where=w)`, with new last columns `where` (dict) and `where_differs` (bool).
  - `ws.alignment_series(tem_id, carearea, where=w)`: a SeriesChoice, equal to `(axis, index)`, with `.where` and `.where_differs`.
  - `ws.meta_values(column, collection_id=|dataset_id=, carearea=, limit=)`, with column `n_csv` and `attrs["n_csv"]`, `attrs["constant_in_csv"]`.
  - Words: `semlab.data.where_words(w)` ("RECIPE = A and TOOL = T1, T2"; "every row"), `same_where(a, b)`, `where_of(x)`, `where_json(w)` and `WHERE_ATTR`.
  - Kept as they were: `CollectionFacts.warnings` and `layout_note`.
  - done when: every tab reads the scope's condition through these calls, and the Alignment tab shows `where_differs` as the brief's B.3 says.

Contract 1.6, "Changed by decision D-48", says the same and gives the measurements. The Model tab
still gives facts of every row with a condition (the D-44 path): move it to
`collection_facts(where=)` in this item, so that one path is left.

## What builder-ui built for part C (W6-ui-scope-rows, integrated; its hand-off, copied)

The acceptance lines are E28 (rewritten), E29, E30 and E31 in docs/spec/acceptance.md. The as-built
words are in docs/spec/ui.md section 2, "Rows, in the context bar".

- to qa: part C of W6-scope-rows needs exact assertions => done when: tests assert these state names and words.
  - `app.scope.page_state()` keys: where, text, full, tip, style, none, counts, line, open, columns, column, values, csv, checked, note, draft.
    - text: "all" / "RECIPE = A" / "no row: ...".
    - style: Rows / RowsOn / RowsNone.
    - counts: `{"kept":19860,"total":63552,"exact":True,"where":{"RECIPE":["A"]}}` on by_dataset care area 500.
    - values: `[("B",43692),("A",19860)]`; csv `{"B":6,"A":6}`.
    - The TOOL note starts with "TOOL holds one value in each csv: picking a value picks whole csv".
  - Features test_state: `table_where`, `table_rows` (19860), `no_rows`.
  - Alignment test_state: `table_where`, `in_use.found_where`, `no_rows`, plus the notice text and choices `["Search again","Keep it"]`. The text starts with "The alignment in use (project) was found on every row; the rows now are the rows where RECIPE = A (top bar)." and ends with "Search again stores the best of these rows for the project." The actions are `act_search_again(confirm=False)` and `act_keep_found()`.
  - Model `rows_line`: "Rows: RECIPE = A (19,860 of 63,552 rows)".
  - Predict page_state: `where`, `predicted_where`, `where_note` (the `rows.predict_note` words), `rows_button`, and the refusal fix "rows".
  - The no-row words: "No row of All SEM csv is kept by TOOL = NOPE" + ". Change the rows in the top bar (Rows), or keep every row."

Known and left by builder-ui (say what you see, do not fix): at 1280x775 at 120 dpi the Alignment
Positions chart reads "Too small" while rows are kept; at 1280 the no-row note covers the left edge of
the Candidates card's empty text; `test_tabs.StallWithRealJobsTest` failed once inside the full suite
and prints no numbers when it fails.
