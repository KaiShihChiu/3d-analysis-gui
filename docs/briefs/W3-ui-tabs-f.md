# W3-ui-tabs-f (builder-ui): Names..., what the owner cannot read, the two walks again

W3-ui-tabs-e left three things, said plainly in your handoff: Project > Names... was not started; the
tab-switch budget is not met with three jobs; two walk steps went wrong in the walk's script. This
run does them, and the list of sentences you found that an owner would not understand.

## 0. First: your check is red

When main reran `py -3.12 -I checks\builder-ui.py` to integrate W3-ui-tabs-e, 139 of 140 tests passed
and one failed, on a quiet machine (idle p95 6.3 and 6.2 ms, no other role working):

    FAIL: test_scan_load_search_redraw_while_switching_tabs (tests.ui.test_tabs.StallWithRealJobsTest)
    AssertionError: stall budget with real jobs (p99 < 50 ms, max < 100 ms) missed on a quiet machine

It passed in your own last run and failed in one of your intermediate runs: it sits at the limit. The
run was closed without a passing check for that reason alone ("deferred"); nothing else failed.
Latency is the owner's first requirement, so section 3 of this brief is done **first**, on this test
as well as on your three-jobs test: find what fills the long gaps (`timed_samples()` with what ran in
each), fix it, and show the test passing in five runs in a row of the module, with the five reports.
A test that passes three times in five is not passing. Do not loosen either test.

## 1. What the owner cannot read (your own list, and what main saw in the screenshots)

Each is a fault of the window, fixed in words the owner uses (wafer, die, site, structure, feature,
TEM, care area), with a test or a `test_state` key where one can say it.

1. **"Too small" at the reference size.** Features: the die panel under the list at 1280x775 (walk
   03). Alignment: Die and Positions on their first view. Your rule R-49: no chart reads "Too small"
   at 1280x775 with plots at 100 %. (At a larger plot size it is builder-plot's: it gets a request
   to fall back to the largest size that still draws.)
2. **Lines cut in the middle** at 1280: the baselines line ("main feature alone (GLR_FSW_L0) ...
   feature (GLR_FSW_L0) RMSE 1.26") and the first note ("- The chosen alpha is the lowest of
   ...uares), so it needs no wider grid"). A cut that removes the numbers says nothing. The
   baselines line is short enough to be whole when written short ("GLR_FSW_L0 alone: RMSE 1.26;
   no feature: 4.01"); a note that does not fit shows its first words whole and "more" (the
   tooltip and "All notes" have the rest).
3. **Alignment's vocabulary**: "R2 pooled", "R2 raw", "Chance", "die means removed: 0.61 (chance
   0.05)", "Grid: 30 rows x 20 columns (tolerance 0.00211, 0.00236)". Column headers and the In use
   line in words, each with a tooltip that says what the number answers ("how well this choice
   lines the feature up with TEM across all dies; 1 is perfect, about 0.05 is what a random choice
   gives here"). The tolerance goes to the tooltip.
4. **Internal keys on screen**: "LOT01|W02" in the per-wafer note (and wherever else a group key is
   printed) reads "LOT01 / W02", a die reads in the owner's form (D-23). If the sentence comes from
   `semlab.ml` with the key inside, format it where you show it and put a Request to builder-ml to
   give the parts.
5. "1 rows" (Models) and every other count of one: singular.
6. **The status bar's note** is cut ("All SEM csv: 1 note: LOT01_W01, ... Column NOTE holds text ...
   it is a colu"): the bar says how many and where to read them ("8 csv have 1 note each: click"),
   the popup has the text.
7. **"Enters as"** is cut at 1280 ("mean over the site (align i"): shorter words that fit the
   column, the whole in the tooltip.
8. **A run with an image set whose columns are dropped** lists 31 names "IMG_internal_* (missing
   50 %)": one sentence ("the 31 columns of image set bse-sample have no value for 50 % of the
   rows (12 of 24 dies have images): left out"), the names behind "more".
9. **Registry at 2048x1100**: the Details card shows two rows of the column-to-role list while
   Collections below holds one row and empty room. Details takes the free height; Collections is as
   tall as its rows (a few at least).
10. **Predict's notes name features the model does not use** (a three-feature model: "EDGE_RGH_L1,
    EDGE_LWR_L1 (G2, 2 features) are not measured at the TEM positions", "OVL_X, OVL_Y ..."). Only
    what concerns the model's own features is said.

## 2. Project > Names... and Treat as SEM csv (carried from W3-ui-tabs-e item 1, whole)

ui.md section 3, "Names that differ from the defaults"; contracts 1.2 (`NameMap`, `preview_names`,
`Workspace.name_map`, `save_name_map`); acceptance B9, B10; qa's `renamed/` files
(`tools/synth/renamed.py`, generated into scratch).

- Pages Columns and Features; rules (pattern, replacement) and exact aliases; **Add from two
  files...** (the two feature lists side by side, paired by the rules, the rest by hand); the live
  preview on a chosen csv with every column, its role, the name it will carry, collisions in red
  that block Save; Save reloads the datasets it changes as jobs.
- **Treat as SEM csv...** on an "other csv": the column-to-role list with the program's guess,
  "Remember these names for the project" ticked, Apply disabled with the missing roles named until
  the four required ones are set.
- "Open Names..." from the messages that name a missing feature (a csv inheriting an alignment by
  similar features; Predict refused because the csv lacks `GLR_FSW_L0`), with the closest names of
  that csv listed.
- "Names as in [csv]" on the Models formula page now has something to show: check it on a renamed
  csv (it was disabled in your walks because no csv renamed anything).

## 3. Tab switching with jobs running (acceptance G2, G3)

Your numbers: with three jobs, p99 81.9 ms and max 101.6 ms; outside the switches p99 50 and max 56;
the switch paint of Registry, Alignment and Images is 45 to 55 ms of Tcl and Windows work. The
budget is a first paint under 50 ms and no gap over 100 ms. One bounded attempt, in this order, each
measured before the next (say the numbers, keep what helps, undo what does not):
1. What is mapped at a switch: the count of native widgets per tab (`winfo_children` walked), and
   which cards cost the most to map (a tab with half its cards withdrawn, measured). A table or a
   list built of many small widgets instead of one canvas is the usual cost.
2. Raising instead of mapping: every built tab stays mapped in one container and the shown one is
   lifted (`place` or `grid` with `tkraise`), so a switch is an expose, not a map of each window.
3. Whatever a tab does in `on_show` moved after the first paint (`after_idle`), in slices.
If after these the paint of a tab is still over 50 ms, say what it is made of; the acceptance run
then measures it on a quiet machine and the owner decides on the number. Do not loosen the test.

## 4. The two walk steps again, and D-35 on qa's fixture

- `sample_data` with **both** image folders selected: 50 BSE images, 24 of 24 dies with images, the
  run with the set: expected now (D-36) the two true features in every fold and a validated RMSE
  about 0.63 against 0.742 for the main feature alone. Then a run that does trigger "does not beat
  the main feature alone" (you choose how: a pool of noise columns only beside the main feature, or
  selection None with every image column), so the line and "Use the main feature alone" are seen
  in a screenshot, not only in a test.
- `per_wafer`: Predict on the two unseen wafers alone (LOT02_W02, LOT03_W02) and Save output; the
  Output pane read against `truth.json`.
- `per_wafer_edge` (qa's preset): GLR_BSW_L0 "(5 empty)" on the Features tab, in G1, aligned with
  the group, and a LOWO run recovering about 0.85 for it.

## Evidence

- Tests in `tests/ui` for sections 1 to 3; the walk's folder with expected and seen numbers, each
  screenshot read by you at 1280x775 and 2048x1100.
- `py -3.12 -I checks\builder-ui.py` ends OK with every scan OK (the limit is 360 s; your last run
  took 252 s: say the time, and which new module is slow).

## Limits

- No visible window, nothing in the foreground (D-18). The owner's display is 2048x1152 at 125 %.
- Only tkinter, Pillow, numpy and the standard library in the window. No edit outside your owned
  paths; a need in another package is a Request with its done-when.
- builder-plot works in `semlab/plot` during your run (one-render setter, the selection frame's
  redraw, the fall-back instead of "Too small" at a large plot size): a chart test of yours that
  fails inside `semlab/plot` mid-run is probably that edit: rerun once, then say.
- Before a scripted or multi-place edit: copy the file to scratch.
- Results from `.venv` (Python 3.8.20, pandas 2.0.3). `sample_data` is read, never rewritten.
- Order: section 0 with 3, then 1, then 4, then 2. If context runs short, Names... (2) is what may
  be left, said plainly.
