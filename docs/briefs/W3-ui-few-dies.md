# W3-ui-few-dies: the Model tab trains from the dies with TEM only

For builder-ui. Plan item `W3-ui-few-dies`; it answers E-226 (builder-data's request).

## Why

The owner (2026-12-15): one csv can be about 30 MB, there can be many, and training takes only a few
dies of each ("就算是同時訓練 也只會挑30MB CSVS裡面各幾個dies而已"), so it must stay fast.

Today the tab does not do that. `model_jobs.build_tables` gives the whole stacked frame (`prep.df`)
to `build_model_table` and `build_die_table`. builder-data measured 20 csv of 237,780 rows (33.8 MB
each, TEM on 4 dies of each): the stack is 2.38 million rows, a traced peak of 2.0 GB, and the two
builders take 7.2 s and 5.2 s to use 1,280 rows.

builder-data built the data side: `Workspace.load_sem_collection(..., dies=)`. Read contracts.md
section 1.8, the block "A few dies of many large csv", before code: what is decided on the whole
member, the guard that keeps a member whole, the warnings, the measured numbers. With `dies` the STR
table equals the all-rows table value for value; the DIE table holds the dies with TEM only.

## 1. Build the two tables from a `dies=` load

- `build_tables` builds the STR and DIE tables from
  `ws.load_sem_collection(<collection>, features=<prep's>, carearea=<prep's>, dies=tem)`, where `tem`
  is the TEM left after the unticked wafers are taken out.
- The loader's warnings (a member kept whole, every row read) are shown with the run's notes, in
  words an owner can read. They are not errors.
- A single csv (not a collection) takes the same path if `load_sem_collection` serves it; if it does
  not, say what you did and why.
- Whatever reads the DIE table for the dies without TEM (a count, a list, the "Show wafers" table,
  the Compare page, Wafers needed) must still be right: the DIE table no longer has those rows. Find
  every reader before you change the call, and name them in the handoff.
- The experiment record's settings and data pages say the same as before for the same run: same
  rows, same features, same numbers. A run on `sample_data`, `per_wafer` and `per_wafer_edge` before
  and after gives the same metrics to the last digit shown; say so with the numbers.

## 2. What the tab still holds whole

builder-data's request keeps `prep` whole for the alignments, `prep.groups`, the image site and die
lists (`model_jobs` near lines 126 and 306) and prediction. If the tab still loads the whole stack
for those, the owner's case still costs 2 GB and the 1.84 s load, and section 1 buys time only.

- Measure first, on the 20-file set (section 3): what the Model tab holds after "Run" today and
  after section 1: process peak memory, and the time from the click to the result.
- Then say, for each thing that reads the whole frame, what it needs of it: a list of sites and dies
  is not 2.4 million rows of features. Where the need is small, take it from the `dies=` load or from
  the member facts and do not hold the whole frame for training. Where it is not small, leave it and
  say why with the number.
- Prediction on every die goes one csv at a time (contracts 1.8, and the inference budget in 1.6):
  check that Predict on "All SEM csv" does not stack every member first; if it does, say so with the
  measured peak. Fix it only if the fix is small; otherwise it is a request to main for an item.
- The Alignment tab keeps the whole load: the search reads its grid and its chance level from every
  die. Do not narrow it. Report its peak memory on the 20-file set as a number; no change asked.

## 3. The measurement

- The set: 20 csv of about 238,000 rows, TEM on 3 to 5 dies of each, one care area. builder-data's
  generator is in its handoff (`measure.py`); the set is about 680 MB and takes about 30 s to write,
  so it lives in your scratch folder and is never part of the check.
- Before and after, from the click on Run to the result on screen: seconds, process peak memory, and
  the Tk gaps (p99 and max) while it runs. Cold (first read of the csv) and warm (from the cache)
  are two different numbers; give both. The cold read is the csv parse and nothing here removes it.
- The STR table of the run equals the one from the whole load (E-226's "done when").
- Your check is at 291 s of its 360 s limit. A test at this size is a `SEMLAB_SLOW=1` test or a
  script in scratch, not a test the check runs. Tests on the small fixtures for section 1 go in the
  check as usual.

## Must hold

- Nothing visible on the owner's desktop: no window in view, nothing that takes the foreground.
- No new public call in `semlab.data` or `semlab.ml` from this run: what you need of them is a
  request. `semlab/data` is builder-data's.
- The stall tests stay as they are and stay green: the five-in-a-row evidence of W3-ui-tabs-f is
  not asked again, one quiet run of `tests.ui.test_tabs` and `tests.ui.test_tabs_e` is.
- Python 3.8 from `.venv`; tkinter, numpy, pandas, scipy, scikit-learn, Pillow, standard library.

## Not in this run

Project > Names..., Treat as SEM csv (B9, B10) and the walks left from W3-ui-tabs-f are the next
item (`W3-ui-tabs-g`). The three-jobs budget (G2/G3) is not asked here.
