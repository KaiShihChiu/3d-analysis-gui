# builder-plot W2e-plot-heatmap: Add the HeatMap and Histogram charts

Your W2b-plot-600 run was integrated and passed. Both requests are accepted into
`docs/spec/contracts.md` section 3.3: the raster threshold of 1,000 visible points with no outline
above 300, and the density shading for group colours only.

The owner asked for the record of every validation fold, to judge how stable a feature is across
folds, and the main session added a permutation test (decision D-14, in your brief). The Model tab
shows the first as a heat map (folds down, features across, coloured by the coefficient, white where
the fold did not select the feature) and the second as a histogram of shuffled R2 values with the
observed one marked.

Read first: `docs/spec/contracts.md` section 3.3, `HeatMap` and `Histogram`; `docs/spec/ui.md`
section 6, **Stability** and **What the score is worth**.

## Items

1. **`HeatMap`** as the contract says: cells coloured by value with a colour bar, diverging by
   default around zero; `NaN` white with a thin outline, never a colour of the scale; row and column
   labels thinned, column labels slanted when they would overlap; rows scroll when there are more
   than fit; select and hover give `(row, col)` and the hover text names both labels and the value.
   Sizes to test and to look at: 2 folds by 3 features (the owner's present data: it must not look
   broken when nearly empty), 24 by 12, 72 by 40, 600 by 40 (raster above 4,000 cells).
2. **`Histogram`**: equal bins, the marker line with its label kept inside the plot area whether the
   marker is inside the bins, at an edge, or far outside them (an observed R2 of 0.9 against
   shuffled values near 0).
3. **Gallery and timing.** Both on a gallery page, exported as PNG; the timing test gets the 72 by 40
   and 600 by 40 heat maps and a 200-value histogram, printed and asserted like the others.
4. **Look at every PNG** before you hand back, at each size, and fix what you see. Long feature names
   (`GLR_FSW_L0_LE1000`, `IMG_Topography3_glcm_homogeneity`) are the usual case, not the exception.

## Done when

- `checks/builder-plot.py` passes inside its 300 s limit.
- The handoff gives the timings as printed, says what the PNGs showed and what you fixed, and names
  the folder in your scratch folder where the final PNGs are.
