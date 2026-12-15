# W3-ui-tabs-e (builder-ui): the last build run before acceptance

After this run qa proves acceptance A to G on the application (W4-acceptance). So this run closes what
the window still lacks and then walks the whole product the way the owner will use it.

## First: small things

1. **Feature sets page at 1280x775**: the PC plot's title is cut and with it the hint "hover: the
   image; click: open it". The hint is a caption under the plot, the title is the set's name and the
   two axes.
2. **Thumbnails at 2048x1100**: an empty band right of the last column. The cells take the free width
   evenly (the image stays its size, the gap grows) or the grid is centred: no dead band on one side.
3. **D-35 in the window** (builder-data, integrated): `LocationGroup.notes` holds one sentence per
   feature and csv with empty cells inside its group ("GLR_BSW_L0 in LOT01_W03 has no value at 5 of
   30,000 positions of its group ...; they are read as missing."). The table builders already copy
   them into `report["warnings"]`, so the Model tab shows them. Show the same on the Features tab
   (the feature's row: a mark and the sentence on hover) and in the Registry's summary of the csv.
   Check on qa's `per_wafer_edge` (`python -m tools.synth.make_fixtures --out <scratch> --preset
   per_wafer_edge`): GLR_BSW_L0 is in G1 with the other three, aligned with them, and the Model run
   recovers about 0.85 for it.
4. **D-36 in the window, done just before the walk** (builder-ml works on it while you start: read
   `docs/crew/roles/builder-ml/handoff.md` then; if its `## as of` does not yet name W3-ml-nested-rank,
   leave this and say so): the result's field that says the selected model does
   not beat the main feature alone becomes a line with an action, "Use the main feature alone", which
   reruns with that one feature and says what it did. Any config field builder-ml added is sent
   explicitly and read back from the stored config by a test (your lesson from D-34).
5. **The stall during a model run.** Your last handoff: `test_model` "during a run" reads p99 60 to
   63 ms, "the test passes". The budget of ui.md section 9 is p99 under 50 ms and never over 100 ms,
   with any jobs running. Find what the Tk thread does for 60 ms during a run (the monitor's longest
   gaps with what ran in them), cut it into slices or move it off the thread, and make the test hold
   the budget itself (`check_budget`: a missed budget fails on a quiet machine).

## Then, each whole before the next

1. **Project > Names...** (ui.md section 3, "Names that differ from the defaults"; contracts 1.2 for
   the name map): the pages Columns and Features, the rules and exact aliases, **Add from two
   files...**, the live preview with collisions in red that block Save, saving reloads the datasets
   it changes as jobs. **Treat as SEM csv...** on an "other csv" with "Remember these names for the
   project". "Open Names..." from the messages that name a missing feature (a csv that inherits an
   alignment by similar features; Predict refused because the csv lacks `GLR_FSW_L0`), with the
   closest names of that csv listed. Evidence on qa's `renamed/` files (`tools/synth/renamed.py`;
   acceptance B9, B10).
2. **View > Plot size and Interface size** (ui.md section 2, decision D-17; contracts 3.1
   `set_plot_scale`, `SCALE_STEPS`, `set_auto_scale`; acceptance G8; inbox E-66): Smaller, Larger,
   Reset with Ctrl+-, Ctrl+=, Ctrl+0 and Ctrl+wheel over a chart (the chart's own wheel zoom already
   ignores Ctrl+wheel), the steps as a list with the current one ticked, "Grow with the window", the
   status bar's "Plots 130 %" for two seconds, every chart of every tab redrawn through the
   debounce, remembered for the application. Interface size 90 to 150 % through the theme, tables
   recompute their row height. "Plot size for this chart" in a chart's own menu. At 250 % no chart
   may cut its own text (builder-plot's rule: text whole or absent) and no card may lose its
   controls: walk it.
3. **The stall test with three jobs** (acceptance G2, G3 as far as they are yours): a csv load, a
   folder scan with thumbnails and a model run at once, 30 tab switches round the seven tabs
   meanwhile: p99 under 50 ms, none over 100 ms, each switch painted within 50 ms, no job slowed by
   more than you can say. Numbers in the handoff with the machine's state.
4. **The walk of all seven tabs as the owner would use the product**, cloaked, at 1280x775 and
   2048x1100, from an empty workspace, on `per_wafer` first (the owner's case: one csv per wafer,
   training dies from several csv, prediction on unseen wafers) and on `sample_data` for the Images:
   add the folder; Registry (roles, the TEM dataset); Features (wafer map, across structures,
   positions); Alignment (main feature, Suggest, Use, the wafer that needs its own best); Model
   (STR and DIE, LOWO and LODO, auto); Experiments (note, compare, export); Models (register, the
   formula copied in the four styles, Check); Predict on the two unseen wafers and Save output;
   Images (extract, a run with the set). Expected numbers written before the walk; every screenshot
   read by you; every sentence on screen read as the owner would read it (a word that needs the code
   to be understood is a fault: list them even if you do not fix them all).

## Evidence

- Tests in `tests/ui` for each item; the walk's folder with its expected and seen numbers.
- `py -3.12 -I checks\builder-ui.py` ends OK with every scan OK. The check prints every skipped and
  every not-passed test by name now (`SKIPPED ...`, `NOT PASSED ...`).

## Limits

- No visible window, nothing in the foreground (D-18). The owner's display is 2048x1152 at 125 %.
- Only tkinter, Pillow, numpy and the standard library in the window. No edit outside your owned
  paths; a need in another package is a Request with its done-when.
- Before a scripted or multi-place edit: copy the file to scratch.
- Results from `.venv` (Python 3.8.20, pandas 2.0.3). `sample_data` is read, never rewritten.
- If context runs short: the small things, then 2, 3 and the walk; Names... (1) may be left whole for
  a run of its own, said plainly.
