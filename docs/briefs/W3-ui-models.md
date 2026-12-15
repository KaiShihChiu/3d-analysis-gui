# W3-ui-models (builder-ui)

The run after W3-ui-tabs-c. Two things: the alignment the user sees is the alignment the tables
use (first, small, and a matter of correctness), then the Models tab.

## First: the Alignment tab after W3-data-grid-anchor (E-149)

A stored alignment now carries an anchor in die-relative coordinates and is resolved on the grid at
hand (`docs/spec/contracts.md` 1.5, "A stored alignment names the same structures on any SEM data
of its care area"). The tables, the pairs and the inference output already do this. The UI does
not yet: it still calls `grid.series_cells(spec.axis, spec.index)` on stored specs, so a project
alignment found on "All SEM csv" (Row 8 on `sample_data`) is drawn and listed one row off when one
csv is selected (Row 7 there), while the model built from it is right. What is drawn must be what
is used.

1. `resolve_spec(spec, grid)` before every use of a stored spec's numbers: `tabs/alignment.py`
   (`_series_exists`, the Positions diagram, the "in use" mark in Candidates:
   `resolve_spec(in_use, grid) == candidate.spec`), `tabs/features.py` (the series the Across chart
   follows), the Predict page if it draws a series. A spec that does not resolve shows the
   reason builder-data's error gives, not an empty chart.
2. Where a stored alignment is named (the In use line, the status card's STR level, Groups, the
   experiment's Data page, Predict's notes): `spec.place_label()`, which reads the same on every
   selection, with the grid's own "Row 7, forward, offset +2" beside it where there is room. One
   made before anchors reads "... (made before anchors: check)" and the status card counts it
   under "to check".
3. **The re-search trap you found**: after a search the Candidates table pre-selects the alignment
   in use, so "Use this alignment" stores the old one again. Pre-select the best candidate; mark
   the one in use in its own column as now. When the best differs from the one in use, say so in
   one line ("The best candidate differs from the alignment in use.").
4. **A wafer marked "check" gets its fix in one step.** On `per_wafer` the status card reads
   "LOT01 / W02 ... R2 here 0.00 check" and the Own best column is empty until Align all; your
   walk then had to select the csv, search, pick the candidate and store it. Wanted: Own best is
   filled for a wafer under its chance level as soon as its score is known (a thread job, one
   wafer at a time, after the status), and the row offers "Use own best" (stores the wafer's own
   alignment, `source` user), with Undo in the toast.
5. **Charts' text (W3-plot-ticks landed; E-160, E-161)**: a chart annotation now drops its last
   fields until it fits, and fields are told apart by three spaces: write every annotation you
   pass as fields separated by three spaces ("R2 = 0.95   RMSE 0.385   n = 768"), most important
   first. The coefficient bar chart drops its share column, then its value labels, when narrow
   (the hover keeps them): look at the Result page at 1280x775 once and say what it shows.
   `ROW` / `COL` in the inference output are now each csv's own grid numbers (your E-155).
6. Walk, cloaked, both sizes: `sample_data` with All SEM csv then `LOT01_grid` alone (the diagram
   marks the same structures, the In use line reads the same place); `per_wafer`: Align all, "Use
   own best" on LOT01 / W02, Model LOWO. Write the numbers you expect from `truth.json` before
   you look (each wafer's R2 here, the shifted wafer's own offset, the model's RMSE against the
   noise of 0.30).

## Then: the Models tab (D-26)

The owner: "A trained model also needs a model history and a model registry, and the complete
formula, model to feature coefficients, that can be copied directly (if it is Ridge)."

Read `docs/spec/ui.md` section 8b whole and `docs/spec/contracts.md` 2.6. `semlab.ml` has it all:
`ModelRegistry` (register, models, versions, get, final_model, set_stage, update, rename, delete,
history, diff, export, formula, in_use_at), `formula(model, style=..., digits=None, ...)`,
`coefficient_table`, `evaluate_formula` (E-113).

In this order, each whole before the next:
1. **Register model...** in Experiments on a selected run (new model or new version of an existing
   one, a note, "Put in use now"), and in the toast of a finished run in Model.
2. **Models tab**, seventh, after Experiments: the Models card (name, version in use or latest,
   stage, RMSE; Rename, Delete).
3. **Formula page**: the text box with exactly what Copy puts on the clipboard; the four styles;
   "full precision" ticked by default (`digits=None`); "Copy with notes"; **Check** (applies the
   copied text to the training table with `evaluate_formula` and shows the largest difference from
   the model's own prediction). The test reads the clipboard back through the widget's clipboard
   hook, never the owner's clipboard (your rule R-16).
4. **Coefficients** (table, Copy table tab-separated, Save csv, bar chart), **Versions** (list, Put
   in use, Archive, Compare with: `diff`), **History**, **Predict** (the page you built in
   W3-ui-tabs-c, with this version as the model), **Export**.
5. Experiments gains the Model column.

If context runs short: the first section whole, then 1 to 3 of the Models tab; name what is left.

## Limits

- No visible window, nothing in the foreground (D-18). The owner's display is 2048x1152 at 125 %.
- Before a scripted or multi-place edit: copy the file to scratch.
- Results from `.venv` (pandas 2.0.3).
- `py -3.12 -I checks\builder-ui.py` ends OK with every scan OK.
