# W7-ui-fit-and-radius: the fitted line on predicted against TEM; die predictions against wafer radius

Role: builder-ui. After W6-ui-after-scope. Owner, 2026-12-16 (docs/requirements.md section 2):
"model training is missing the fitting line"; "is there die-level predictions vs waferrelradius?"
and then "the radius chart is to be made".

## 1. The fitted line

The charts of predicted against TEM draw y = x only (`identity=True`): the Model tab's results
(`semlab/ui/tabs/model.py`, three `set_data` calls near line 2047 to 2077), the Experiments Parity
page and the compare view (`semlab/ui/tabs/experiments.py` near 600 and 649).

- Each draws the fitted line of its points as well (`ScatterChart.set_data(..., fit=True,
  identity=True)`: the chart already draws both, y = x dashed grey and the fit solid).
- The reader must be able to tell the two lines apart and read the fit without a ruler: outside the
  plot (D-47: nothing lies over the plot) the chart says which line is which and the fit's slope and
  intercept, next to the R2 and RMSE it says today (for example "fit: slope 0.97, intercept +0.61
  (solid)   y = x (dashed)"). If the chart cannot name its lines outside the plot, ask builder-plot
  in Requests and put the words in the caption meanwhile.
- With groups (folds, wafers, the two models of a compare) one fit over all the points shown, not
  one per group; say so if you find a reason for another choice.
- The fit is computed on the points the chart already holds, on the UI thread only if it stays
  inside the budgets of ui.md section 9 at the largest run you have (say the number of points and
  the time).

## 2. Die-level predictions against the wafer radius

A new chart, **Radius**, on the Predict page beside the wafer map (a view switch or a second chart:
your choice at 1280x775, say why):

- one point per die: x = the die's radius on the wafer (the mean `WAFERRADIUS` of the die's rows of
  the care area; the loader computes it from the positions when the csv has no such column), y = the
  die's prediction (`TEM_PRED_DIE`);
- coloured by wafer (csv), legend outside the plot; the dies with TEM also show the TEM value as a
  second marker (the same wafer colour, another shape), so prediction and truth are read at the same
  radius; training dies marked as on the wafer map;
- "All wafers" and one wafer follow the Wafers list of the page; hover says the wafer, the die,
  the radius, the prediction, the TEM and the residual where known; a click selects the die on the
  wafer map and the reverse;
- axis titles with units as the data gives them ("Wafer radius", "Predicted TEM"); the rows
  condition of the scope and the care area apply as on the rest of the page;
- the radius is read in the prediction's job, where the csv is loaded anyway, and kept per die: the
  chart loads no csv again and holds one value per die, whatever the number of rows. If the data
  layer gives no per-die radius without reading the rows a second time, ask builder-data in Requests
  and say what the job costs meanwhile.

The same chart for a run's own dies in its results (the Model tab and the Experiments details,
beside Parity): build it if the run's record can carry the die radius inside your own paths; if it
needs a change in builder-ml's record, ask in Requests and leave this part open, saying so.

## Check

`checks/builder-ui.py` green at hand-back; tests for both parts in tests/ui. Every test and probe in
the background, no visible window. Captures at 1280x775 (96 and 120 dpi) and at 2048x1152 at
120 dpi: the Model results with the fitted line, the Experiments Parity page, the Predict page's
Radius chart for all wafers and for one wafer. Say the numbers on a capture (slope, intercept, n)
so that main can check them against the caption.

## 3. Two things W6-ui-after-scope left (do these first)

- **The tab switch during a Model run is at its budget.** `tests/ui/test_model.LatencyTest`
  failed one full check in five (run A: switch paint median 53 ms against 50 ms, a quiet machine);
  the Alignment tab's paint alone reads 38 to 54 ms. Find what the Alignment tab paints on a switch
  that it need not (what was already drawn and is still valid), and bring the switch clearly under
  the budget; the budget is not loosened and the test is not made to skip. Proof: the whole check
  three times, each green, with the switch list of each run (the check now prints every budget
  verdict as `BUDGET ...` lines and every failure block whole).
- **The status table's row for a TEM wafer no csv has** still reads "LOT01 / W01 (no csv)" while its
  note and the head line name `W07_LE`: the row names what the TEM file names.
