# W14: three follow-ups the owner agreed to (2026-12-20)

The owner's words: "都做照建議". Three things, each small. Limits as always: Python 3.8, tkinter, numpy, pandas,
scipy, scikit-learn, Pillow, standard library. No window in the foreground from a test.

## A. "Against TEM" follows the scope's Rows condition

Now: Image features, Position features, the table "Against TEM" (`semlab/ui/posfeat_jobs.py` `tem_build_job`) reads
`Workspace.tem_common_rows(tem_id, dataset_id, columns, carearea)` on every row of the care area. Every other tab
obeys the scope's Rows condition (D-48). The owner reads an r on this table beside an r on another tab and the two are
of different rows.

Wanted:

- builder-data: `tem_common_rows` (and `tem_by_row`, which the page falls back to) take `where=` as the other reads
  do (`{column: values}`, `{}` or None for every row). Rows the condition drops are not in the rows, not in `n`, not
  in `counts` / `with_tem`. A condition that keeps no row, or names a column the csv lacks, fails as the other reads
  do (the same error class). The result says which condition it was read under. The care area rule is unchanged.
- builder-ui: `tem_build_job` passes the scope's condition (`semlab.ui.project` has the helper the other tabs use).
  The table's head line says the condition in words and the one n (for example "Rows: SITE in 1, 2, 3; n = 412");
  with no condition it says "all rows of the care area". The table is built again when the condition changes, as
  the other tabs are. The words must not change the page's layout (a fixed line, cut with an ellipsis and the whole
  text in the tooltip).

## B. The level-2 points survive a reopened workspace

Now: the positions csv of "Save profile..." has `level2_pixel_x`, `level2_pixel_y`. They are filled only in the
session that refined (`placing_save.py` `_save_level2` reads the live result); after the workspace is reopened they
are blank, because the store keeps the refined points and not the level-2 points they started from.

Wanted:

- builder-data: the stored refined set keeps, per site, the level-2 points (pixels, the same order as the refined
  points). A set stored before this change reads back with none (NaN), and nothing else about it changes: no stale
  mark, no new digest for old sets unless a version bump cannot be avoided; say which you chose and why. Say the size
  this adds at the owner's scale (90 sites, 2,280 lines each).
- builder-ui: `_save_level2` falls back to the stored points when no live result is at hand.

## C. The curve the peaks are read on can be saved

Now: the profile csv of "Save profile..." has `position`, `raw`, `smoothed`. `smoothed` is the owner's Gaussian. The
peaks are read on another curve (the detrended profile, `semlab/ml/profiles.py` `_detrend`, used by `fswlines.py`),
which the owner cannot see or save.

Wanted:

- builder-ml: a public function that returns, for a pooled profile and the arguments the refinement used, the curve
  the peaks are read on (same length as the profile), with a test that the peaks the refinement reports are the
  maxima of this curve within its tolerance. No change to what the refinement finds.
- builder-ui: the profile csv gets a fourth column `read_on` (that curve), and the PNG draws it as a thin grey line
  named in the legend outside the plot ("curve the peaks are read on"). If drawing it makes the picture harder to
  read, keep it in the csv only and say so with the two pictures.

## Order

1. builder-data (A and B) and builder-ml (C) together: neither opens a window.
2. qa: W12-qa-sample-16bit (already in the plan).
3. builder-ui (A, B, C) alone, after 1 is integrated.

## Not asked

No change to the alignment, to what a model trains on, or to the recipe fingerprint.
