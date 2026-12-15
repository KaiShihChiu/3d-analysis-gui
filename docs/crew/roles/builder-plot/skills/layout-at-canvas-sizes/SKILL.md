---
name: lessons-builder-plot-layout-at-canvas-sizes
description: Use when you change where the plot, an axis title or an index-placed mark sits, how a chart falls back to a smaller factor or says Too small, or write a test that builds a chart at a given size.
---

# layout-at-canvas-sizes

Layout faults hide where the test inputs agree with a shortcut: a plot that fills the canvas, x that equals the index, a root that happens to have the right size. Each fault here passed every test and showed only in a capture at a size or shape the tests never built.

## Do first

- Place a title from the plot rectangle and the labels drawn beside it, never from `w` or `h`.
- Test placement on a tall and a wide canvas, and index-drawn marks with x not starting at 0.
- In a test, build each sized chart in a fresh Toplevel and assert `chart._size()` first.
- A chart that does not fit draws at a smaller factor (`_fit_scale`); a bar chart needs min(n, 3) bars in view.

## Rules

### Place a text from the rectangle it labels and the labels drawn there, and test it on a tall and a wide canvas

Anchor an axis title to the plot rectangle it labels, not to the canvas edge, and measure tick labels on the rectangle they will stand beside before placing the title next to the widest one drawn. Test the distance between title and axis at a tall and a wide canvas as well as the reference size.

Why: the x title was anchored at `h - 6k`; every test used a chart whose plot filled the canvas, so the square parity plot left it 248 px under its axis at 640x760 and 404 px at 300x700, seen only in the walk's screenshot. Later the y title was placed from first-guess ticks ("20") while the square plot drew "20.0", and "Predicted" stood 5 px over its labels at 300x700.

Example: `semlab/plot/core.py` `square_rect`, `title_shift` and `_draw_axes(..., full=)` move the titles with the plot; `_layout_rect` measures the y tick labels a second time on the final rectangle. tests/plot/test_band_titles.py checks the title distance at five canvas sizes for parity, wafer map and die map.

Lessons: L-90, L-117

### Test a mark drawn by index with series whose x does not start at 0

A mark that takes positions 0..n-1 is right only while x equals the index. Take its x from its series, and test it with x = 1..n, uneven x and a NaN in x.

Why: the "Wafers needed" band took positions 0..3 under a line at x 1..4, so its polygon began at 48 px instead of 159 px; the gallery used only category positions, where index and x agree.

Example: `semlab/plot/line.py` `band_points(band, series)` ties `(lo, hi)` to the x of a series of the same length, and `(x, lo, hi)` gives explicit x; tests/plot/test_band_titles.py covers the shifted and the NaN-x band.

Lessons: L-91

### Give each sized chart in a test its own fresh Toplevel and assert its size before measuring

A Tk window keeps the size of its first content, so a chart packed into a shared root may not get the size the test asked for. Make a new Toplevel per sized chart, assert `chart._size()` equals the size asked for, then measure, and destroy it after.

Why: a cap test packed a 1440x960 chart into the class's withdrawn root, which had kept the 480x320 of an earlier test; `winfo_width` said 480 and the test measured k 1.0 instead of 1.75.

Example: tests/plot/test_plotsize.py `FactorTest.test_user_on_auto_is_capped_on_a_chart` builds its own window; tests/plot/test_fit.py `make_chart(kind, parent, w, h)` sizes each chart; a root for timing or capture comes from `tests/plot/_background.py` `background(win, "WxH")`.

Lessons: L-67

### Let a chart that does not fit draw at a smaller factor, and count a bar chart as drawn only with min(n, 3) bars in view

When the plot at the wanted factor would be under `_min_plot`, `redraw` draws at the largest factor, in steps of 0.05 down to the display's factor, at which it fits; it says "Too small" only when it does not fit even there. A bar chart's `_min_plot` asks for min(n, `MIN_BARS` = 3) slots, so it falls back rather than show one bar of six. Any new chart sets its own `_min_plot` the same way.

Why: contracts 3.3 (W3-plot-fit, W3-plot-fit-b): at 250 % bar charts of 320-480 px showed 1 bar of 6 and scrolled, and charts at 150 % on the owner's display said "Too small" where a smaller drawing fitted.

Example: `semlab/plot/core.py` `_fit_scale(w, h, want, painter=None)`, `_plot_slack`, `_plot_fits`, `_layout_memo`; `drawn_scale()` and `shown_scale()` report the result (bars 320x260 at 250 %: wanted 3.15, drawn 1.60, shown 1.30, 3 bars). tests/plot/test_fit.py `FitScaleTest` walks 72 cases with `bars_in_view` and `text_faults`.

## Before hand-back

- Placement tests ran at a tall and a wide canvas as well as the reference; index marks were tested with x not starting at 0.
- Every sized test chart asserts its `_size()`; `FitScaleTest` and test_band_titles pass in the check.
- A capture at 150 % and 250 % of the charts the change reaches was read (export-and-look).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- docs/spec/contracts.md section 3.3: the fit and "Too small" sentences.
