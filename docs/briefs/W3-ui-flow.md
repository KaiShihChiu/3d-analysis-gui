# W3-ui-flow (builder-ui)

Finish the owner's own flow in the two tabs that carry it, before any new tab is built: register a
folder of csv (one per wafer), pick the care area, name the main feature, align, train on the dies
that have TEM, read how the model does on a wafer it never saw. The last run (W3-ui-collections)
built the collection, the care area, the status card and the training table; what it left open is
below, with what main saw in its walk (walk6, both sizes).

Decisions: D-31 (every feature of a care area enters), D-32 (the main feature; the owner agreed
that selection keeps it by default), D-30 (alpha chosen like the scheme). Text: ui.md section 5
("The main feature"), section 6 ("Every feature of the care area is a candidate"); contracts.md 1.6
("Inside one care area every feature enters" and the "Accepted as built (W3-data-inference)" block),
1.8 ("The main feature"), 2.6's "Accepted as built (W3-ml-registry)" block (`alpha_by`, the alpha
end, the main feature baseline and `keep`).

## First: a crash that stops the check

At integration the check died once with `Tcl_AsyncDelete: async handler deleted by the wrong
thread` right after the capture test of `tests/ui/test_background.py` printed its "cloaked root"
line (264 polls, the process gone, no test result). That message is Tcl aborting the process
because an interpreter was deleted from a thread that did not create it: a Tk root, or an object
that keeps one alive, was collected in a worker thread. In the product it would close the
application without a word, so it is worth more than a retry.

Find which object crosses: a job closure, a result or a callback that holds a widget, a
`tkinter.Variable`, a `PhotoImage` or the root itself and is dropped in the job's thread; or a test
that leaves a root undestroyed for the collector to find later. State the rule you end with (for
example: a job function and its result never reference a Tk object; a test destroys its root in the
thread that made it and collects there) and hold it with a test or a scan. Say how many times you
ran the suite to see it gone.

## Then, in this order

1. **The main feature, whole (D-32).**
   - With none stored, no search starts: the card asks for it. The tests set one first.
   - **Suggest** (`suggest_main_feature`, a thread job): the first five with R2 and the margin over
     chance; the user picks.
   - `feature=` on every `save_alignment` / `save_project_alignment`; the status card says when the
     stored alignment was found with another feature than today's main one.
   - The "TEM" tag beside the main feature in the Features tab, and Show TEM on it by default.
   - The "check" mark of a wafer from that wafer's chance level (`r2_chance`), not a fixed 0.5.
2. **Every feature of the care area in the Model pool (D-31).** `features_in_carearea`; the column
   **Enters as** from `report["enters"]` ("value at the TEM position", "site average", "mean over
   the site" with the "align it" link); the readiness line without a count of groups; the words
   from `label_groups` instead of `project.group_words` if they say the same.
   On `sample_data` LE500 the pool must list 12 features (6 of G1, 4 of G2, `OVL_X`, `OVL_Y`).
3. **The main feature in the Model tab.** Ticked in the pool; "always keep the main feature"
   beside the selection method, ticked by default (`SelectionConfig.keep`); "main feature alone"
   among the baselines (`metrics["main_feature_rmse"]` is on the result before it is saved);
   `ValidationConfig.main_feature`; `data["main_feature"]` in the record.
4. **Alpha.** "Alpha chosen by: the validation's groups | single rows (RidgeCV)" (`alpha_by`,
   default the first); the folds table shows `alpha_end` and `alpha_trend`; the result's warnings
   already carry the sentence.
5. **Layout.**
   - 1280x775: the scrollable setup column in Model and the folded search options in Alignment you
     proposed; nothing may read "Too small" and no list may be down to its header.
   - 2048: the Alignment status table shows two rows of five and a scrollbar while half the card is
     free: let it take the rows it has, up to eight.
   - `observed=True` on your groupbys over the collection frame (`features.py`, `model_jobs.py`).
     The steward's scan `docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py`
     finds three today: `alignment.py:401`, `features.py:81`, `registry.py:187`. Done when the
     scan is clean; main wires it into `checks/builder-ui.py` after this run.
   - **Landed in semlab.data (W3-data-observed; E-126):** `die_aggregate` returns only the dies
     present and plain-text `LOTID` / `WAFERID` on a collection frame (main's probe on
     `sample_data` under `.venv`: 125 dies of 5 wafers, six aggregates, no phantom). The `isin`
     filter in `_die_means` (`features.py` about line 96) is now redundant: remove it, or keep it
     and say why; the walk shows no "LOT03 / W02".
   - **Landed in semlab.plot (W3-plot-band, integrated and green; E-122, E-123):**
     `LineChart.set_series(band=(lo, hi))` now draws the band at the x of its series (the first
     emphasised series of the same length), and `band=(x, lo, hi)` gives the x itself. Your own
     shift of the band in "Wafers needed" would now move it a second time: take it out, or pass
     `(x, lo, hi)`. The parity chart keeps its square plot at the top under the title, centred
     across with the legend beside it, and its axis titles sit at their axis. In the Result page
     at 2048x1100 that leaves the lower part of the parity canvas empty: give the canvas the
     height the square needs and the rest of the page's height to the tables under it, if that
     reads better; say what you chose.
6. The walk at both sizes on `sample_data`, as the owner would go: All SEM csv, LE500, Suggest,
   pick GLR_FSW_L0, Align all, Use for the project, Model with LOWO, the per-wafer line, untick one
   wafer. One note for the walk's data: a TEM dataset mixed from `grid_row_full`, `grid_row_lot02`
   and `grid_row_lot03` has a different series in each file (`truth.json`), which is why your last
   walk's pooled R2 was 0.31; use `grid_row` with `grid_row_lot02` (both Row 7, forward, +2), or
   say in the handoff which truth each wafer has.

## Read once: `alignment.py`

You rebuilt it after the damage of the last run. Main checked it two ways: no undefined name and
no `self` attribute that is not inherited; and of its 620 distinct words only 20 occur nowhere else
in the repository, all of them real words. What neither check sees is a sentence shown to the user
with a word that is wrong but exists. Read the user-visible strings of the file once in this run.

## Limits

- No visible window and nothing in the foreground (D-18); the walk is cloaked.
- Before a bulk edit of a file, copy it to your scratch folder; a replace that touches every line is
  done with the Edit tool or a script that you run on the copy first.
- `py -3.12 -I checks\builder-ui.py` ends OK with both scans OK.
- If your context runs short: the crash and parts 1 and 2, whole; then name what is left.
