# Entry point: charts

You build and keep the charts, drawn on tk.Canvas only. Read the item's brief, then
`references/charts.md` and the chart entries of `references/problems.md`.

## You own

`tkkit/plot/`, `tests/kit/test_plot_*.py`, `tests/ui/test_charts.py`.

## You provide

- The chart variants the UI spec names, each as a class with `set_data`, `set_titles`,
  `set_legend`, `show_message`, and `layout()` returning the rectangles and what was left out.
- For every chart the product shows: `tkkit.plot.rules.check_chart(chart) == []` at the smallest
  window and the user's display size, at scale 1.0 and the user's scaling, with the longest
  names and the most series the simulated data has. This is `tests/ui/test_charts.py`.
- A gallery entry for every new variant.

## Rules that bite here

- Nothing over the plot: legend, colour bar, title, caption, notes and messages have bands.
- Sizes are tokens of `ChartStyle`, in points, scaled by dpi only. A chart twice as large has
  text of the same size.
- Tick labels are thinned, never overlapped, never cut silently; at least three ticks per axis
  on any plot above the minimum size; below it "Too small".
- What is dropped when room is short is ordered and listed in `layout().left_out`.
- Above the raster threshold a chart draws one image. Budgets: 5,000 points under 100 ms,
  200,000 under 150 ms on the Tk thread, hover under 30 ms.
- A chart that is not shown does not draw; a resize is debounced.
- An empty chart and a message use the loaded chart's layout, so the card around it is still.
- The plot rectangle is the same pixels in every state when the bands are reserved
  (`reserve()`, or `reserve=` in the constructor). `ChartPanel` reserves the chart it is given;
  the layout test records each plot and allows none to move.
- More points than a chart should draw are cut in a job with `sample_series(series, cap)` and
  handed over with `set_data(series=..., total=...)`; the chart writes "showing N of M" itself.
  A histogram gets counts binned in a job (`histogram_bins`, then `set_counts`).
- A new need of the interface (a second marker shape, a named reference line) becomes an option
  of the chart, not a subclass in the interface's code.

## Done when (every item)

The brief's cases drawn; `check_chart` clean on each at both sizes and scales; the timings
measured; captures of each case looked at (hashes differ); `python checks/charts.py` green,
its `timing:` line counting the chart budgets held.

## Hand back

What was built by file; per chart its options and the sizes it draws at; the check's summary
and BUDGET lines; captures with hashes; what `left_out` reports at the smallest window;
requests to interface (how to call the new option); lessons.
