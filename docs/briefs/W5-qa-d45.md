# W5-qa-d45: the acceptance suite follows "one csv is one wafer", then proves the owner's new items in the window

For qa. Plan item `W5-qa-d45`; it answers E-343, E-354, E-364, E-377 (docs/crew/inbox/).
Everything the owner asked on 2026-12-15 is built and integrated but the Model tab's Rows line and
the Registry layout, which builder-ui is building now (W5-ui-meta-filter). Your W5-qa-by-dataset
run was deferred, not integrated; its work is in the tree.

## 1. The suite green again (first)

On the tree as it is, `checks/qa.py` fails the older tests on `per_wafer` (E18 to E26,
`PerWaferWindowTest`, `test_e_edge`; builder-ml counted "Ran 30 / FAILED (failures=2,
errors=22)" on two modules). Cause, decision D-45: a collection's wafers are named by the csv
(`LOT03_W01`; `name:id` for a csv of several wafers), TEM finds them through
`Workspace.tem_for(tem_id, collection_id=...)`, a single csv is read through
`Workspace.load_sem_dataset`, and the shared project still joins TEM by lot and wafer and keys
the shifted wafer from truth.json.

- Move them the product's way (contracts 1.8: "Or a wafer is one csv dataset", "TEM finds its
  wafers through `Workspace.tem_for`", "One csv picked alone is a collection of one"). builder-ml
  did the same for its two tests (`tests/ml/test_nested.py`, `per_wafer(test)`): 336 rows in the
  same order, largest difference 0.0, the same metrics. builder-data's list of the files that
  name a collection's wafer is E-354.
- Every asserted number stays, or its change is explained in the hand-back. A test about the old
  rule pins `wafer_by="ids"` and says so; `sample_data` is of the other shape (contracts 1.8,
  "Data of the other shape"): a walk on it that means the old shape sets Lot + Wafer id.
- Rulings: a `_pred.csv` keeps the csv's own LOTID and WAFERID cells (E21 asserts that and is
  right); the note for TEM whose lot and wafer several csv hold names the csv ("lot LOT01 wafer
  W01 is in 2 csv: LOT01_grid, LOT01_line"), so `test_D14_lot_and_wafer_alone...` follows the
  note (E-364).

## 2. The new lines, in the window

B13 (two csv of one name told apart by the Path column and in the Group dialog), B14 (roles in
place for a csv and a collection), D13 and D14 through the Alignment tab and the TEM dialog
(Series Rows only / Columns only stored and obeyed; a Dataset column; a file assigned to one csv;
Assign to csv...; the alignment after assignment is the same flow: Suggest, Use for the project,
the check per wafer), E27 (Each csv with nothing chosen; N wafers named by the csv; LOWO N folds;
the experiment's details say what a wafer was), and D15: on every chart a walk shows, no canvas
item whose tag `kind:<name>` is outside `semlab.plot.PLOT_KINDS` overlaps the chart's plot
rectangle, with `chart.shown.outside` and `left_out` logged (E-377; contract 3.1, "The plot area
holds the data only"). E28 (the Rows line) only if builder-ui's part is in the tree when you get
there; otherwise leave its window test skipped on the missing control and say so.

builder-ui is editing semlab/ui while you work: a window test may fail on its half-state. Show
which failures are of that kind (the same test on a copy of the tree as you found it) and do not
chase them.

## 3. What W4-acceptance still owes (as far as the run allows, in this order)

The whole window flow on `by_dataset` and on `per_wafer` with real pixels read by you at 1280 by
775 and 2048 by 1152 at 125 % (D12); E26 in the window; the strict-mode run
(`SEMLAB_E2E_STRICT`); 20,000 images and 50 csv registering. G2/G3 is paused by the owner: keep
its expected failure as it is.

## Standing

Python 3.8, unittest; no window of a test or a probe may be seen or take the foreground;
expected numbers written before a run; numbers with their CPU baseline; the suite's time against
its 540 s limit. Hand back in the seven sections: what is green, what fails and why, what is left.
