# W3-ui-tabs-c (builder-ui)

The run after W3-ui-flow. One thing, whole: **a trained model is applied to wafers it never saw, and
the user gets the file they asked for.**

## Why this, in the owner's words

- "We always train on dies of differing numbers from different csv (one csv is one wafer), and then
  infer on other dies, which will be the dies of unseen wafers."
- "The inference output must contain all the columns of the original csv that have nothing to do
  with features, with their predictions and the ground truth, if that die has TEM."

Until this run the product trains and validates; it cannot yet hand back a prediction for a wafer
without TEM. That is the owner's daily use, so it comes before the Models tab.

## Read first

- `docs/spec/ui.md` section 8, from "**Predict** (decision D-12)" to "nothing is stored": the page,
  the wafer list (D-25), the Output pane and Save output (D-28).
- `docs/spec/contracts.md`: 1.6 "The inference output (D-28)" and its "Accepted as built"; 2.2
  "Trained on some wafers, applied to others (D-25)" (`predict_report`, `where`, `seen`,
  `FinalModel.train_wafers` / `train_dies` / `x_min` / `x_max`).
- Your own handoff for what the Experiments tab already has of Predict.

## What is wanted

1. **Predict as one reusable page** (`semlab/ui/...`, a widget that takes a `FinalModel`, a level,
   a model name and the experiment it came from): Experiments opens it for a run; the Models tab of
   the next run opens the same page for a registered version. Do not build it into the Experiments
   tab's own class.
2. **Target**: the context bar's SEM data by default (a collection or one csv), any other of the
   project by choice; the care area is the model's and is shown, not chosen. A target with no
   alignment for the model's features says what is missing and offers the Alignment tab.
3. **Wafer list** left of the map: wafer, `trained (3 of 50 dies)` or `unseen`, dies, share of
   feature values outside the trained range (amber above 5 %), RMSE where the wafer has TEM.
   Selecting a wafer draws its map; training dies are ringed.
4. **Output pane** (the third pane): the table of `inference_output` in a `VirtualTable`, the added
   columns tinted, the two filters ("only dies with TEM", "only unseen wafers") and sorting without
   recomputing. With 240,000 rows the table must scroll with no stall over 50 ms: it shows rows
   from the frame, it does not hold them as strings.
5. **Save output...**: folder, "one file per csv" (default) or "one file", progress per file,
   Cancel between files, the summary line of ui.md, a toast that opens the folder. Written by
   `write_inference_csv` in a thread job; the tab stays usable while it writes.
6. **Score line**, split by `seen`: "unseen wafers with TEM: RMSE 0.44 (2 dies); training dies:
   RMSE 0.31 (not validation)".
7. Every section a card (D-24). Empty and refused states say what to do next.

## Carried from W3-ui-flow: what main saw in your walk10 (do these first, they are small)

- **1280x775, Model, Result page**: the two charts side by side are about 130 px wide; the bar
  chart's value labels are clipped on the left so `-1.24` reads `.24` and `-0.0444` reads `444`,
  and both titles are cut ("Predicted against TEM (S..."). A number that loses its sign and first
  digit is worse than no number. Below the width where both fit whole, show one chart at a time
  (a Parity | Features switch) or stack them in the scrollable page: your rule R-49. builder-plot
  is asked (W3-plot-ticks, after you) to never draw a clipped value label; do not wait for it.
- **Alignment status table**: the STR level cell is cut ("G1 Row 8, forward, offset +2 (pro...")
  and the DIE level cell too ("no TEM: predicti...") while the Own best column and the space right
  of it are empty at 2048. Let the widths follow the content. At 1280 the head line is cut at the
  right edge: wrap it or shorten it.
- **Status bar "10 notes"**: only the first shows; a click opens all (the Jobs popup pattern).
- **Column roles (D-33, E-137, E-147)**: `load_sem_csv` now decides feature or column of the file
  over the whole file, so `SemTable.roles` can differ from what the Registry's preview proposed,
  and there are new warnings ("Column NOTE holds text in ... it is a column of the file, not a
  feature.", "Feature X: 3 cells hold text (data row 701: 'ERR'); they are read as missing.").
  `Workspace.set_sem_roles` (Apply roles) marks the roles as the user's and the load then keeps
  them. Check that the Registry shows the decided roles after a load and that the warnings reach
  the user; Apply roles is how the user keeps a code column of digits.
- **Row numbers of an alignment** (your Request E-140): builder-data works on it beside you
  (W3-data-grid-anchor): a stored alignment will name the same structures on a collection and on
  its member csv. Its label may change form. Do not work around it in the UI.

## Evidence

- Tests in `tests/ui` for: the page on a model of two training wafers applied to a collection of
  five; the Output table's columns against the original csv's headers (every non-feature column
  present, under its own header, in the file's order); TEM filled only on dies that have it; a
  saved file read back with pandas equal to the table; Cancel between files leaves whole files only.
- The walk on `sample_data`, cloaked, at 1280x775 and 2048x1100: train on LOT01 W01 + W02 (TEM
  `grid_row`), Predict on "All SEM csv", select an unseen wafer, open Output, filter "only unseen
  wafers", Save output to a scratch folder; open one written csv and paste its header and three
  rows into the handoff. Expected numbers written before the walk (5 wafers, 2 trained, 3 unseen,
  rows per csv from the files).
- qa is building a preset `per_wafer` with the true value at every position of the unseen wafers
  (`truth.json`); if it has landed, score the walk's predictions against it and give the RMSE.

## Limits

- No visible window, nothing in the foreground (D-18).
- Before a scripted or multi-place edit: copy the file to scratch.
- Results from `.venv` (pandas 2.0.3).
- `py -3.12 -I checks\builder-ui.py` ends OK with every scan OK.
- If context runs short: parts 1 to 5 whole on Experiments; name what is left.
