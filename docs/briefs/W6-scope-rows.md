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

## Small things for builder-ui, from main's read of the W4-ui-budgets captures

1. Model tab at 1280 by 775 (`walk4/1280x775/03_rows_applied.png`): with the wafers shown, the Run
   card is cut at the bottom of the left pane and the Run button is under the fold (the pane
   scrolls). The Run button and the progress bar are the one thing of that pane that must always
   be in sight: pin that row at the pane's bottom, outside the scrolled part.
2. Features tab at 1280 by 775 on a 125 % display (`walk45d/1280_125/02_features_maps.png`): the
   chart buttons (Wafer map, Across structures, Distribution, Scatter...) run under the "Chart"
   drop-down, which covers "Scatter". Not a target size, but one control over another is never
   right: let the buttons give way (the drop-down alone on a narrow card, or a second line).
