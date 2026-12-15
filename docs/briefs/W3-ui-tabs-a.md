# builder-ui W3-ui-tabs-a: Build the Registry, Features and Alignment tabs against the real packages

Your W2-ui-shell run was integrated and passed. Accepted as built into `docs/spec/contracts.md`
section 4: the runtime additions, the 0.5 ms switch interval, and the idle-baseline rule for timing
tests. `semlab.data`, `semlab.ml` and `semlab.plot` are built and tested at the owner's scale; you now
put the first three tabs on them.

What the owner said since you started (decisions D-7 to D-13, in your brief):

- One die is one field of view. One die holds **600 structures on a grid of 30 rows by 20 columns**;
  there are **50 dies**.
- TEM cuts one row or one column, normally the same one in a project. **The project's alignment is the
  default for every csv; aligning one csv again is the user's choice** and stays local to that csv.
- At present TEM exists on **two dies** (one on each of two wafers). The tabs must behave well on
  that: say what is thin, never fail.
- Every alignment R2 is shown with its **chance level**; a die under it is undetermined, not
  disagreeing.

Read first: `docs/spec/ui.md` sections 1 to 5 and 9 (section 5 was rewritten: project alignment,
scope drop-down, inherited line, Series control, chance level); `docs/spec/contracts.md` sections 1
(all of it: the functions you call), 3 (the charts) and 4 (the test hook you build);
`docs/crew/roles/builder-data/handoff.md` and `docs/crew/roles/builder-plot/handoff.md` for the names
as built.

## Items

1. **The application opens its project.** After the first paint, a thread job opens
   `semlab.data.Workspace` and `semlab.ml.ExperimentStore` (workspace root as `artifacts_dir`) and
   exposes them on the app; the context bar is fed from thread jobs; an LRU of 3 loaded `SemTable`s;
   the menu's Add folder and Add files commands are handled; shared dialog helpers (confirm, the TEM
   mapping dialog). The parent sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to
   `1` before the process pool is created (builder-ml measured small solves 100 times slower without).
2. **Registry tab** (`ui.md` 3): scan with progress and cancel, role editing, the TEM mapping dialog
   and the TEM editor. Both hold **600 structure columns**: the grid virtualises columns as well as
   rows, the mapping dialog lists structures in a searchable list with select all and range selection.
3. **Features tab** with its four views (`ui.md` 4), on 600 positions per die and 50 dies.
4. **Alignment tab** (`ui.md` 5), all of it: die picker, feature list, position diagram, candidates
   table with the Chance column, fit, dies that disagree and dies undetermined; `resolve_alignments`
   with the origin shown; "Use this alignment" with its scope drop-down (Project / This csv and TEM
   dataset only / This wafer only) and the one confirmation when the project's is replaced; the
   inherited line with "R2 here", the amber line when a fresh search prefers another candidate (three
   choices, none taken for the user), the red line when the csv lacks the series; "Re-align this csv"
   and "Back to the project's alignment"; the Series control (`only=`). An `AlignmentSpec`'s row and
   column index refer to the feature's grid over every die of the csv (builder-data's note, inbox
   E-12): build the diagram from the same `position_grid` call the search used, never from one die's
   own grid.
5. **The test hook** of `contracts.md` section 4 (`App(workspace, test_mode)`, `select_tab`,
   `set_context`, `wait_idle`, `tab(name).test_state()`, `tab(name).test_action(...)`, `close`), with
   each tab's state keys and actions listed in its module docstring. Your own tab tests use it, and qa
   will.
6. **Closing early must not hang** (qa, inbox E-24): closing the window about 0.5 s after it is mapped
   hung 3 of about 14 runs of `tools/bench/app_driver.py <ws> 0.5`. Done when 10 runs in a row print
   `E2E_EXIT 0` within 10 s each.
7. **Stall test with real jobs**: a scan, a csv load, an alignment search and a chart redraw running
   while the tabs are switched; p99 under 50 ms and nothing over 100 ms, measured with an idle
   baseline as your helpers do.
8. **Walk the real application.** Generate data with `python -m tools.synth.make_fixtures` (qa is
   moving the generator to the `real` preset in parallel; until it lands use `medium`, and
   `tests/data/synth.py` has the 600-position geometry) and drive Registry, Features and Alignment
   through the test hook end to end: add the folder, load the TEM file, align, store for the project,
   switch to a second csv and see it inherited. Save a screenshot of each tab into your scratch
   folder and look at each one; fix what looks wrong. Say in the handoff where the screenshots are.

## Not yours

The Model, Images and Experiments tabs (your next item, W3-ui-tabs-b, which also brings the two
levels of D-12). Leave their placeholders.

## Done when

- `checks/builder-ui.py` passes inside its 300 s limit, on a quiet baseline.
- The handoff gives the stall report, the ten close runs, the screenshots' folder, and lists what
  W3-ui-tabs-b needs from the shell that is still missing.
