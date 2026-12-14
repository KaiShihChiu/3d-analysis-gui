# Version 1 acceptance

Each line is something qa proves with a test under `tests/e2e/` or a measurement under `tools/bench/`,
on Python 3.8 from `.venv`, against the synthetic fixtures of `data-formats.md` section 4 (their
`truth.json` holds the expected values). A line passes with an artifact: the test's name and result, or
the bench's printed numbers. "The application" in a test means an `App` built in the test process and
driven through its widgets and its `after` loop, with no real mouse.

## A. Limits

- A1. Every `.py` under `semlab/`, `tests/` and `tools/` parses as Python 3.8 and imports nothing but the
  standard library, numpy, pandas, scipy, sklearn and PIL (`checks/_scan.py` over the three folders).
- A2. `semlab.data`, `semlab.ml` and `semlab.runtime` import in a process where `tkinter` is blocked
  (a test puts `None` in `sys.modules["tkinter"]` first).
- A3. `python -m semlab --workspace <tmp>` starts, shows its window, and exits cleanly when closed, with
  no traceback on stderr.

## B. Registry

- B1. Adding the fixture root finds every SEM csv, TEM csv and image, including the one under
  `awkward/nested/a/b/c/`, and classifies each as `truth.json` says.
- B2. Adding a second, different root keeps both; adding the same root twice gives one source.
- B3. The awkward files do not stop a scan: `not_sem.csv`, `empty.csv`, `broken.tiff` and the image with
  an unparsable name are listed or skipped as the spec says, and the scan ends without an error job.
- B4. `mixed_case.csv` loads with the right roles; `no_optional.csv` loads with one wafer `("", "")`.
- B5. `-999` is read as missing: for every feature of the `small` fixture the count of valid values
  equals the count in `truth.json`.
- B6. Each TEM file of the fixtures imports through its guessed mapping without a correction, and gives
  the value, die and structure counts of `truth.json`.
- B7. A TEM dataset typed by hand (a grid of 3 dies by 4 structures set through the editor's model)
  round-trips through the database unchanged.
- B8. An image folder under `images/<LOT>/<WAFER>/` is attached to that lot and wafer by the guess.

## C. Features

- C1. The location groups of the `small` SEM csv are the three of the fixture, with the right features.
- C2. The position grid of group A is 2 rows by 6 columns and of group B 4 rows by 1 column, in every
  preset and in `die_relative.csv`.
- C3. Each of the four views of the Features tab draws for a group A feature without an error, for one
  die, one wafer and all wafers.

## D. Alignment

- D1. For each TEM file of the fixtures, the pooled search on `GLR_FSW_L0` returns as best the
  `AlignmentSpec` of `truth.json`: forward, reversed, offset +1 (TEM shorter), offset -1 (TEM longer),
  one value per die.
- D2. The best candidate's R2 is above 0.8 and the best candidate on row 1 or on any column is below
  0.5.
- D3. The search on a single die returns the same best for at least 10 of the 12 dies of a wafer, and
  the dies that differ are listed as disagreeing.
- D4. With `slope_sign=-1` on `tem_forward.csv` the true alignment is not listed.
- D5. The Alignment tab shows the position diagram with the aligned points labelled `T1..T6`, the
  candidates table with the best selected, and "R2 =" in the fit annotation; "Use this alignment"
  stores it and it is still stored after the workspace is reopened.

## E. Model and experiments

- E1. With group A aligned on `tem_forward.csv`, the modelling table has one row per TEM value that
  has a SEM partner, and `truth.json`'s row count.
- E2. LOFO, LODO and LOWO each run to the end on `medium`, each with an out-of-fold R2 above 0.8, and
  `GLR_FSW_L0` and `GLR_BSW_L0` are selected in more than 90 % of the folds under Auto.
- E3. No leakage: with the target values permuted at random over all rows (fixed seed), the
  out-of-fold R2 under Auto selection stays below 0.2 for each scheme. A selection step that saw the
  held-out group would score well above that on 12 candidate features.
- E4. `run_validation` and the batched path (`make_fold_batches`, `run_fold_batch`, `combine`) give the
  same predictions to within `1e-9`.
- E5. Each run appears in the Experiments tab with its metrics; after the application is closed and
  reopened it is still there, its parity plot draws from the stored predictions, and its notes and tags
  edited before closing are kept.
- E6. "Load settings into Model" restores the scheme, the selection method and the feature choice.
- E7. Cancelling a run in flight leaves no experiment record and no job running.

## F. Images

- F1. Thumbnails are produced for every image of `small` and cached: a second pass creates no file.
- F2. Feature extraction over the internal images of `medium` gives one row per image, the statistic
  columns of `STAT_NAMES` and `pc1..pc8`, with no `NaN`; `broken.tiff` is reported as failed and does
  not stop the others.
- F3. The image features join the modelling table by lot, wafer and site, and a model run with them
  included finishes.

## G. Latency (the owner's first requirement)

Measured with `tools/bench/` using `semlab.runtime.StallMonitor` on the application's own Tk loop. The
bench drives the application through a scripted session and prints one line per scenario with the
numbers; a scenario fails when it breaks its budget from `ui.md` section 9.

- G1. Startup: time from process start to the window being mapped.
- G2. Stall during work: while a 200,000-row csv loads, a 5,000-file folder scans, thumbnails are
  generated and a three-scheme validation runs, all at once, the Tk loop's lateness is p99 under 50 ms
  and never over 100 ms.
- G3. Tab switching during G2: each of 30 switches round the six tabs paints within 50 ms, and no job
  is cancelled or restarted by a switch (job ids and states compared before and after).
- G4. Chart draw time for 5,000 points and for 200,000 points; VirtualTable repaint time at 1,000,000
  rows; filter keystroke lateness over 10,000 rows.
- G5. Alignment search time for one feature over all dies with TEM of `medium`.
- G6. Supersede: 20 context changes fired 10 ms apart produce exactly one drawn result per view, the
  last one.

## H. What version 1 does not do

Stated so nobody builds or tests it: models other than RidgeCV; deep image features; an alignment per
single die (the per-die result is shown and flagged, the stored alignment is per location group, for
all wafers or one wafer); editing a SEM csv; several users on one workspace at the same time; a
packaged installer.
