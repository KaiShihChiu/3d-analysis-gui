# W7-ui-stall-stack: the stall budget with real jobs, met again on a quiet machine

For builder-ui. Plan item W7-ui-stall-stack (answers E-463). This stops the merge to main the
owner asked for, so it is first; nothing else of the crew runs while you work, the machine is
yours for readings.

## What qa read (run 20261216-230818-39e6f0, quiet machine: CPU 1 to 14 %, idle Tk p95 about 6 ms)

`tests.ui.test_tabs.StallWithRealJobsTest` (budget p99 under 50 ms, never over 100 ms):

| run | p99 ms | max ms | verdict |
|---|---|---|---|
| alone 1 | 55.9 | 87.2 | missed |
| alone 2 | 28.2 | 73.5 | met |
| alone 3 | 33.0 | 65.6 | met |
| alone 4 | 27.5 | 73.9 | met |
| alone 5 | 26.8 | 68.6 | met |
| in checks/builder-ui.py | 53.3 | 77.0 | missed (the check was red: 252 tests, failures=1) |

Three more near-plain runs in qa's probe: max 70.3, 120.4, 108.5 ms. So 4 of 13 quiet readings
miss. Before the tab stack (W6-ui-after-scope, four quiet runs): p99 21.9 to 26.8, max 41.7 to
67.9, all met. Even the met runs are slower now (p99 26.8 to 37.8, max 48 to 74).

qa's stack probe (a sample every 2 ms) put the gaps over 40 ms in:

- `registry._fill_files` from `_listed`, the done handler of the scan job: the refill, then
  `VirtualTable.fit_columns` / `_place_items` / `repaint`;
- `VirtualTable._layout` -> `repaint` / `_resize_items` on Configure;
- chart redraws: `wafermap._draw_plot`, `_colorbar_width` (font.measure), `diemap.typical_spacing`
  via `features._diagram_draw`;
- Tcl-only `mainloop` time after `app._raise_frame`.

qa's logs and its probe are copied to `<scratch>/qa-quiet/` of the main session's scratchpad
(`run_stall_1.log` to `_5.log`, `probe2_1.log` to `_4.log`, `probe_stall.py`, `run_probe.py`,
`ab_runs.py`, `builder_ui_check.log`); the main session's dispatch message gives the full path.

A thought to test, not a finding: with the stack, hidden tabs stay mapped under the shown one, so
work that the notebook used to defer until a tab was mapped again (a hidden Registry table
refilled by a finished job, a hidden chart redrawn on a data change, Configure of hidden frames)
may now run in the same Tk pass as the shown tab's own work. If that is the cause, the fix is at
the cause: what is not shown does not draw until it is shown (`App.shows`, the `tab_shown`
event), and what a done handler must draw is cut into slices (ui.md section 9).

## Done when

1. Five alone runs of `StallWithRealJobsTest` on a quiet machine and one inside
   `checks/builder-ui.py` all read [met], with the budget unchanged, no test skipped, and the
   tab-switch gains of W7 kept (LatencyTest median about 19 ms; say what it reads now).
   Say the CPU reading of every run. If a run reads "not shown", it does not count: run it again
   when the machine is quiet (per-process CPU first; OneDrive held a core for a while today).
2. You say what the cause was, with the probe reading that shows it before and after.
3. `checks/builder-ui.py` green twice on the final code.

## Second, only when 1 to 3 are done (short)

From the capture audit of W7-ui-fit-and-radius:

- `experiments_parity_2048x1152_120.png`, `predict_radius_all_2048x1152_120.png` and
  `predict_radius_one_2048x1152_120.png` were byte-identical (all three the Parity page). Take
  real captures of Predict > Radius and Radius, all wafers at 2048x1152 / 120 dpi (the owner's
  display at 125 %), and compare the hashes of every capture you hand back.
- At 2048 the Radius page of the Model results is small with its title and legend cut although
  there is room: it fills its room, with the whole title and legend. Legend names are cut
  elsewhere too where room exists.
- `test_meta_filter` test_7 depends on a 12 s toast outliving `_settle`: make the test not
  depend on the machine's load.

The csv display name (W7-ui-csv-label) is the next run, not this one.

Test windows never take the foreground. Nothing is committed.
