# W9-tem-correlations: old and new features against TEM, side by side

Owner, 2026-12-17: "So in concept I can compare the old and the new features' correlation with
TEM at the same time, right?" Agreed, with the reference rows below.

On the Position features page, when a TEM is chosen in the data scope and an alignment is in
use, the Correlations table gains a **TEM** column, and the comparison is one table:

- a row per image feature (`IMG_...`, the new ones, read at the point in use: peak top or
  geometric centre for the lines kind; the row says which);
- **reference rows**: the csv's own features (the old ones; the check feature first, e.g.
  `GLR_FSW_L0`, then the other GL columns), with the same TEM column;
- per row r, n and the chance level, **all on the same rows**: the positions where the csv
  feature, the image feature and TEM all have a value; n is one number for the table and is said
  ("n = 412 positions with TEM"); where a row cannot be computed on those rows it says why.
- Words under the table: "A screen, not a proof: an ROI chosen by this number is judged by the
  Model tab's validation (LOWO, LODO, LOFO)."

The alignment is not searched again: TEM per csv row comes from the alignment in use.

Who builds what (plan items, in order):

1. **qa, W9-qa-tem-image-fixture** (answers E-536): a fixture with images, a placement and a TEM
   dataset aligned on the same csv, with a truth for TEM per position; planted so that an image
   feature at the true points follows TEM better than the csv's GL column does (the csv's GL is
   the image's with an error of place, as the owner describes the tool), both numbers in the
   truth. The preset `fsw` may carry it (a TEM csv for its wafers) if that is the cheaper way.
2. **builder-data, W9-data-tem-by-row** (answers E-535): the TEM value of each csv row (SRCROW)
   under the alignment in use, NaN where not aligned.
3. **builder-ui, W9-ui-tem-correlations**: the column, the reference rows, the common rows, the
   words. Judged at 1920 x 1080 and 2048 x 1152 (125 %).
