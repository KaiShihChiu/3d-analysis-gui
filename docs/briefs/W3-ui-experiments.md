# W3-ui-experiments (builder-ui)

The run after W3-ui-models. The product is, in the owner's first sentence, "a GUI made for keeping
records of ML experiments". Today the Experiments tab is a list, a summary line, Register and
Predict. This run makes it the record: a run can be reopened, read, annotated, compared, exported
and deleted.

## First: small things main saw in your walk5 (W3-ui-models)

1. **Two numbers called "R2 here" disagree on one screen.** On `per_wafer` the status table reads
   0.99 for every wafer while the In use line and the Candidates table read 0.61 for the same
   alignment (pooled over the 21 dies). Both are right for what they measure, and the user cannot
   tell what that is. Say in the handoff what each computes; then name them apart on the screen
   (the column and the line each say what they are: within the wafer, pooled over the dies with
   TEM, with or without the die means removed) or show the same quantity in both places.
2. **1280x775, Alignment**: the Positions diagram and the die map read "Too small" while the
   status table is open. At that height the status table starts folded to its head line (it
   already has Show wafers / Hide wafers) and opens over the cards, or the cards keep a minimum
   that draws: your rule R-49, and no chart may read "Too small" in a walk at the reference size.
   The Own best cell is cut to "Row 7, f...": let the column take the width the STR level column
   does not need.
3. **Models tab**: the list's last header is cut ("RMSI"); a version's note can be edited (Versions
   page; `ModelRegistry.update`, written to the history); "Names as in [csv]" on the Formula page
   (ui.md 8b); a switch "one term per line" beside "full precision" (the box and the copy change
   together; one line stays the default, it is what pastes into a cell).
4. **Auto selection, decision D-34** (builder-ml is finishing it as this brief is written; read its
   handoff's Requests to you): under the selected features one line says what the selection did
   ("auto chose the top 8 by correlation, then dropped 5 that did not lower the inner error"), and
   the warning for a feature of the final model that was selected in under half the folds stands
   in the notes. The coefficient side of the Result page at 1280x775 was not captured last time:
   capture it and say what it shows.

## Then: Experiments as the record (ui.md section 8, whole)

In this order, each whole before the next:
1. **Detail pages** of the selected run: Summary (metrics, counts, alpha and its end, selection and
   what pruning did, duration, versions), Parity (from the stored predictions), Features (the
   selection table and coefficient bars), Folds, Settings (the stored configuration, readable),
   Data (datasets with size and date, care area, the alignments by `place_label()`, the features
   offered, the wafers and dies trained on). Drawn only when shown (your rule R-48).
2. **Notes and tags** edited in place, saved 500 ms after the last keystroke, never losing a
   keystroke when the selection changes; the filter matches name, tags, notes, dataset names and
   feature names.
3. **Load settings into Model**: fills the Model tab from the record and switches to it; what
   cannot be restored (a csv no longer registered, a feature gone) is named, not skipped silently.
4. **Compare** with two or more rows selected: the table of metrics and settings with the
   differences highlighted, the parity plots overlaid (one colour per run), the selected features
   side by side. The Level column and the cross-level R2; the two runs of a Compare run as
   neighbours.
5. **Export** (one JSON per run plus its predictions csv, into a folder; a thread job with
   progress) and **Delete** (asks once, naming the runs; a run that is a registered model's
   version says so and the model keeps working, contracts 2.6).
6. The table at 2,000 runs: scroll and sort with no stall over 50 ms (a test that fills the store).

## Evidence

- Tests in `tests/ui` for each of 1 to 6; the notes test types, changes the selection and reopens
  the workspace.
- The walk, cloaked, at 1280x775 and 2048x1100, on `per_wafer`: three runs (LOWO auto, LOWO with
  all features, LODO), a note and two tags on one, Compare of the three, Load settings of the
  second into Model and Run again (the numbers must come out the same: say them), Export to
  scratch and open one JSON, Delete one. Expected numbers written before the walk.

## Limits

- No visible window, nothing in the foreground (D-18). The owner's display is 2048x1152 at 125 %.
- Before a scripted or multi-place edit: copy the file to scratch.
- Results from `.venv` (pandas 2.0.3).
- `py -3.12 -I checks\builder-ui.py` ends OK with every scan OK.
- If context runs short: the first section and 1 to 3 of the record, whole; name what is left.
