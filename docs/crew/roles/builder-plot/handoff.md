## as of
- run 20261216-151439-e0ce10 (written by the hook at the hand-back)
- 2026-12-16
## did
- W6-plot-grid (D-47 keeps the grid inside the plot). Both parts are done.
  - W6-plot-grid.1, why the grid went, which kinds had it, restored: done.
    - Cause: the grid was never filtered, hidden or given way. It is drawn at the ticks, and the plot got a few px lower when the legend and caption moved outside it. `Chart._numeric_ticks` asked `tick_step` for int(height / 42 k) ticks, and one n less can halve the ticks: the parity's export plot is 249 px high, target 5.9, n 6 -> 5, so 7 ticks (step 2.5) became 3 (25/30/35). With 3 faint 1 px lines (#ebebeb) it reads as having no grid.
    - main's after capture still has those 3 lines: the pixel at (110,152) of `<scratch>`/plot-outside/after/parity_480x360_100.png is (235,235,235). They do not show in a scaled-down look.
    - Fix in semlab/plot/core.py `_numeric_ticks`: it takes n or n + 1, whichever gives a tick count nearer the height's own target (2 extra `nice_ticks` calls). The kind names, `PLOT_KINDS` and the signatures are unchanged.
    - Parity at 480x360: the plot is 249 px high in the export and 255 px on the canvas. At 42 px a tick that asks for 5.9 ticks; a label needs 17 px, so up to 14 would fit. 3 was wrong: it is the step-5 cliff. 7 is right: the nice count nearest 5.9 (8 at step 2 is 2.1 away). At display 1.25 and 480x360 the target is 4.3, so 3 is right there: it is nearer than 7.
    - Grid lines per chart kind, y | x, (before eddb292 / HEAD / now). Canvas and export, from `<scratch>`/table_*.txt.
      - ScatterChart parity: 480x360 d1.0 export 7 / 3 / 7; 720x540 d1.25 (Model-tab-like) 7 / 3 / 7; 640x480 and 900x520 d1.25 3 / 3 / 7. x stays 3.
      - ScatterChart scatter: no loss (480: 4|3, 720 d1.0: 9|3, all three trees).
      - ScatterChart raster: y no loss; x at 480 d1.0 2 / 2 / 4.
      - LineChart: no loss (7|6 at 480 d1.0; 3|6 at d1.25, all three trees).
      - BoxChart (y only): no loss at d1.0 (5); at d1.25 480 and 900: 3 / 3 / 5.
      - BarChart horizontal (x only): no loss; 720 d1.0 3 / 3 / 6.
      - BarChart vertical (y only): no loss; d1.25 480: 3 / 3 / 6.
      - DieMap: 900x520 d1.0 9 / 4 / 9; 640x480 d1.25 6 / 3 / 6; 480x360 d1.25 canvas 4 / 3 / 3 (still lost, see left).
      - WaferMap points: no loss (7|5 at d1.0). WaferMap dies, HeatMap, ImageView: no grid in any tree (by design).
      - Histogram (y only, `int_ticks` at 28 k px): 5 / 4 / 4. The plot is lower now; not restored, see left.
  - W6-plot-grid.2, a test per chart kind that has a grid: done (tests/plot/test_grid.py, 3 tests). It runs at 480x360, 720x540 and 900x520 and at display 1.0 and 1.25, on 10 charts: scatter, parity, raster, line, box, bars, vbars, diemap, wpoints, hist_far.
    - `GridInsideTest`: one kind-`grid` line per tick, inside the plot and spanning it; `inside_faults` is []. It passes on HEAD too, because the grid items never went.
    - `GridDensityTest` (canvas and export): a numeric y axis draws at least 0.6 of the lines its height asks for.
    - On a HEAD copy it fails for ScatterChart parity (480 d1.0 export 0.51; 720 d1.25 0.53; 900 d1.25 0.58) and DieMap (900 d1.0 4 lines, 0.59). On today's tree the lowest share is 0.63 (line 480 d1.25, 3 lines; same as HEAD). Logs: `<scratch>`/tgrid_head.log and tgrid_fixed.log.
    - The other kinds never lost lines, so no honest test of them can fail on HEAD.
- Captures, as exports at display 1.0, in `<scratch>`/captures/{before,head,after}/: {parity,scatter,line,box,hist_far}_{480x360,720x540}.png. I looked at the after set:
  - parity 480 now has 7 y lines (22.5 to 37.5), as before eddb292.
  - The scatter, line, box and histogram exports match HEAD at 480; line at 720 has the same 0.5 step on the left axis.
- Other PNGs I looked at:
  - Fixed exports at 480x360: diemap with 4 x lines and raster with 4 x lines; no overlaps.
  - At 720x540: bars with 6 x lines.
  - At 1440x960 scale 2.0: scatter, diemap and hist_far, all clean.
  - HEAD against now, by pixels: at 1440x960 bars, diemap, hist_far, raster, scatter and scale_diemap_line differ (more grid lines); every other widget is identical.
## checks
- `.venv/Scripts/python.exe checks/builder-plot.py`: exit 0, 238 tests OK, `[background] 2175 window poll(s), 0 violation(s)`, text scan OK (`<scratch>`/check.log). test_outside (`inside_faults`) is in it and passes.
- Timing (test_timing alone, cloaked root, 3 rounds now and HEAD in turn, `<scratch>`/timing.log). Baseline CPU was at most 14 % in every round, lateness p95 15.0-15.5 ms: quiet. builder-ui's suite did not load the machine during these rounds.
  - scatter 5,000 redraw at 900x600: now 22.7 / 22.6 / 23.0 ms, HEAD 24.2 / 22.7 / 22.2 ms (W5: 22.6; budget 100).
  - die map 600 tab switch median: now 8.2 / 7.8 / 8.4 ms, HEAD 8.1 / 7.6 / 8.1 ms (W5: 7.9; budget 25).
  - Same within noise. The largest-factor classes passed inside the check.
## left
- DieMap at 480x360, display 1.25: the canvas shows 3 y lines, 4 before eddb292 (its plot is lower now; 3 is the nearest nice count to the target 3.75).
- Histogram: y lines 5 -> 4 at every size, because the plot is lower and `int_ticks` keeps 28 k px per tick. I left this alone.
- Square parity: x keeps 3 vertical lines while y has 7-8. x targets 90 k px per tick for label widths; this is unchanged since before eddb292.
- The Model tab's real size was not measured. I used 720x540 at display 1.25 as its stand-in; a capture from the real window would confirm it.
## Discovered
- semlab/plot/core.py `Chart._numeric_ticks`: `target` (height / 42 k, width / 90 k); takes n or n + 1 by the count nearer the target.
- tests/plot/test_grid.py: `grid_charts`, `canvas_grid`, `numeric_y`, `share`, `_GridPil` (records kind-grid lines in an export), `MIN_SHARE = 0.6`. With `GRID_VERBOSE=1` it prints every case.
## Requests
- none
## Lessons
- The brief said the parity lost its grid; its own after capture held the lines (235,235,235), only 3 of them, invisible in a scaled look => rule: read the pixels (or count the kind-grid items) before taking "gone" from a picture of a faint 1 px mark.
- A plot a few px lower dropped from 7 y ticks to 3 because `tick_step` picks the step nearest int(target) => rule: when a layout change makes plots smaller, compare tick and grid counts per chart with the tree before it, on canvas and export, at display 1.0 and 1.25.
