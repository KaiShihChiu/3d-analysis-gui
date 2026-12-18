# Charts on a Canvas

`tkkit.plot` draws charts on `tk.Canvas` with no plotting library. Read this before placing a
chart, changing a size, or writing a new chart type.

Contents

1. The one idea: plan, then paint
2. Chart types and their variants
3. The common calls
4. Where things go: the bands
5. Legend placement
6. Sizes: title, axis titles, x and y ticks, legend, markers, lines
7. Ticks
8. When there is not enough room
9. Large data
10. States: empty, message, error, busy, too small
11. The rules a chart is checked against
12. Writing a new chart type
13. The gallery
14. What it costs

## 1. The one idea: plan, then paint

A chart drawn straight onto a canvas ends the same way every time: a legend sits on the points,
tick labels run into each other, texts grow with the window, and every resize event repaints.
Each of those is a decision taken while painting, when it is too late to see the whole picture.

So a chart here first makes a **plan**: it measures every text, gives the title, the axis titles,
the tick labels, the legend and the caption each a band around the plot, thins the ticks until
none touch, and only then knows the plot rectangle. Painting follows the plan and nothing else.
`chart.layout()` returns the plan as data (`ChartLayout`), so a test can check a chart without
looking at pixels.

What follows from it:

- Nothing but the data's marks, the grid and reference lines is ever inside the plot rectangle.
- A text that does not fit is cut with an ellipsis or left out by a fixed order, and the plan says
  which (`layout().left_out`). Nothing is dropped silently.
- Sizes are tokens in `ChartStyle`. They scale with the display (1.0 at 96 dpi, 1.25 at 120 dpi)
  and never with the canvas: a chart of 1440 x 960 draws the same title and ticks as one of
  640 x 420.

## 2. Chart types and their variants

| chart | `set_data` | variants |
|---|---|---|
| `ScatterChart` | `x, y, groups=None, series=None, labels=None, name="", color=None, marker=None, fit=False, identity=False, square=None, max_points=None, total=None` | one series; groups (one colour each); explicit `Series` list; least-squares fit line with its equation as a legend entry; identity line `y = x` (parity); `square=True` gives both axes one range; a raster above 1,000 points, shaded by density where points pile up; above `style.point_cap` a sample that says so (section 9) |
| `LineChart` | `series, categories=None` | numeric x or category x; markers on or off per series; dashed; gaps where a value is missing (a line never bridges a gap); many series (colours cycle, then dashes) |
| `BarChart` | `categories, values, series_names=None, colors=None, horizontal=False` | single series; grouped (values is one list per series); horizontal; negative values (the zero line is drawn); hundreds of categories (labels at a round stride) |
| `BoxChart` | `categories, samples, colors=None` | box, median, whiskers at 1.5 IQR, outliers as hollow points; narrow boxes for many categories |
| `HistogramChart` | `values, bins=30, marker=None, marker_label=""` | bin count; a vertical marker line named in the legend |
| `HistogramChart.set_counts` | `counts, edges, marker=None, marker_label=""` | counts binned beforehand in a job with `histogram_bins(values, bins)`; nothing on the Tk thread grows with the data |
| `HeatmapChart` | `values, rows=None, cols=None, cmap="sequential", vmin=None, vmax=None, center=None, colorbar_title=""` | sequential or diverging colours; fixed limits; a centre for diverging data; missing cells in a neutral grey; the colour bar in its own band at the right |

`Series(name, x, y, color=None, marker=None, labels=None, dashed=False, width=None)` describes one
series of a scatter or a line chart. Markers: `circle`, `square`, `diamond`, `triangle`, `hollow`,
`ringed`, `cross`.

Every chart takes `style=` (a `ChartStyle`), `scale=` (leave it out: the theme's display scale is
used), `width=`, `height=` and `reserve=` (`True` or a dict: section 5).

```python
from tkkit.plot import ScatterChart

chart = ScatterChart(parent, reserve=True)    # the plot keeps its place whatever the data
chart.set_titles("Measured against reference", x="Reference (unit)", y="Measured (unit)",
                 caption="240 points in 3 groups")
chart.set_legend("right")
chart.set_data(x, y, groups=group_of_each_point, fit=True)
chart.grid(row=0, column=0, sticky="nsew")
```

## 3. The common calls

| call | what it does |
|---|---|
| `set_titles(title, x, y, caption)` | Texts around the plot. `None` keeps the old text, `""` removes it. |
| `set_note(text)` | A short muted text at the top right, in the title's band ("200,000 points"). |
| `set_legend("right" \| "bottom" \| "none")` | Where the legend's band is. |
| `reserve(on=True, title=, x_title=, y_title=, y_tick_chars=, legend=, legend_width=, legend_lines=, caption_lines=, colorbar=, colorbar_chars=, square=)` | Keep every band whatever is shown, so the plot rectangle depends on the canvas size and the scale only (section 5). |
| `reserved()` | What is reserved, as a dict; `None` for a bare chart. |
| `to_pixel(x, y)` | The canvas pixel of a data point in the present view. |
| `set_busy(True, "Updating...")` | A line above the plot and a word in the note's place. The layout does not change. |
| `show_message(text, kind="info" \| "error")`, `clear_message()` | A text in the plot's place; the axes' bands keep their size. |
| `clear()` | No data: the chart shows `style.empty_text`. |
| `min_size()` | The smallest `(w, h)` at which this chart, with its present texts, still shows a plot. Use it for `minsize` of the grid cell. |
| `layout()` | The plan of the present state (`ChartLayout`). |
| `redraw()` | Ask for a draw; many requests in one Tk pass cost one draw. |
| `draw_now()` | Draw at once (tests, capture). |
| `suspend()`, `resume()` | A hidden tab suspends its charts: data may change, nothing is drawn until `resume`. |
| `on_hover(cb)`, `on_select(cb)` | The mark under the pointer or the one clicked; `point(payload)` turns it into a dict. |
| `zoom(factor, x, y)`, `reset_view()` | The wheel zooms, a drag pans, a double click resets. |
| `test_state()` | A dict for tests: draws, plans, stale, busy, message, the view. |

## 4. Where things go: the bands

```
+------------------------------------------------------------------+
| title                                              note or busy  |   title band
+-------+----------------------------------------------+-----------+
|       |                                              |           |
|   y   |  y ticks |          plot                     |  legend   |   legend band (right)
| title |          |   (marks, grid, reference lines)  |  or the   |   or colour bar band
|       |          |                                   | colour bar|
+-------+----------+-----------------------------------+-----------+
|                    x tick labels                                 |   x tick band
|                    x axis title                                  |   x title band
|                    legend (bottom), up to 3 rows                 |   legend band (bottom)
|                    caption, up to 3 lines                        |   caption band
+------------------------------------------------------------------+
```

`pad` (8 px) separates the canvas edge from the outermost band, `gap` (6 px) separates two bands
and a tick mark from its label. `layout().bands()` gives each band's rectangle by name.

What goes where, and why it is not inside the plot:

| what | where | not here |
|---|---|---|
| series names | the legend band | a box in a corner of the plot: it covers points sooner or later |
| the fit's equation, R2, n | a legend entry beside the line's swatch, or the caption | a text along the line |
| what a reference line means | a legend entry (dashed swatch), or the caption when the legend is "none" | a label at the line's end |
| counts, filters in effect | the caption or the note | the plot's corner |
| the value under the pointer | a tip that follows the pointer, drawn last and removed on leave | a fixed readout in the plot |
| "Updating..." | the note's place, with a line above the plot | a veil over the plot |
| a colour scale | the colour bar band at the right | an inset |

## 5. Legend placement

- `"right"` (default): one column, at most `legend_max_frac` (0.38) of the canvas width. A name
  longer than `legend_name_max` (160 px) is cut with an ellipsis. More entries than fit: a second
  column while the fraction allows, then the last line reads "+N more" and the names left out are
  in `layout().left_out_names()`.
- `"bottom"`: entries flow in rows under the x axis title, at most `legend_max_rows` (3). Use it
  for a narrow chart and for a few long names.
- `"none"`: no band. Say what the lines mean in the caption.

Choosing: a chart wider than it is tall takes the legend at the right; a chart in a narrow column
(under about 420 px) takes it at the bottom; one series needs none.

### Reserved bands: a plot that does not move

A bare chart sizes its bands by its content, so its plot moves when data arrives: a longer legend
name, a wider tick label or a caption each take pixels from it. `chart.reserve()` (or
`reserve=True` / `reserve={...}` in the constructor) keeps every band whatever is shown:

| key | keeps | default |
|---|---|---|
| `title`, `x_title`, `y_title` | the title row and both axis titles | kept |
| `y_tick_chars` | room for the y tick labels, in characters | 8 |
| `legend` | where the legend's band is: `"right"`, `"bottom"` or `"none"` (no band) | where `set_legend` has it |
| `legend_width` | the width of a legend at the right, in px | one entry with a name of `style.legend_name_max` |
| `legend_lines` | the rows of a legend at the bottom | 2 |
| `caption_lines` | lines of caption | 0 |
| `colorbar`, `colorbar_chars` | the colour bar and its labels, in characters | none; the heat map: one, 6 characters |
| `square` | `True` or `False` fixes whether the plot is square, so an empty parity chart has the plot of a loaded one | the data decides |

The plot rectangle then depends on the canvas size and the scale only: the same pixels empty,
busy, in error, with one point or a million, with short names and the longest. What does not fit
gives way inside its band: a text is cut with an ellipsis and the hover shows it whole, the legend
ends in "+N more", tick labels and legend names are cut so that two never read the same (names
that would read the same after a cut at the end are cut in the middle). A band that is not
reserved is not drawn and `layout().left_out` says so. On a canvas too small for the plot, whole
bands give way in the order of section 8 by the canvas size alone. `layout().reserved` gives each
band's rectangle; `tkkit.plot.RESERVE_DEFAULTS` holds the defaults, and a chart type may carry its
own in `RESERVE` (`HeatmapChart.RESERVE = {"colorbar": True, "y_tick_chars": 12}`).

Reserve every chart whose data arrives after the window is shown, which in an application is
every chart. The default legend band at the right is wide (on a 700 px chart the plot is about
410 px wide): a chart in a narrow column should reserve `legend="bottom"` with `legend_lines`, or
a smaller `legend_width`. A chart whose y labels are long category names needs a larger
`y_tick_chars`. See `layout-stability.md`.

Swatches match the marks: a marker for points, a line (dashed if the series is) for lines, a
filled square for bars and boxes. An entry for a fit or a reference line uses `style.reference`.

## 6. Sizes: title, axis titles, x and y ticks, legend, markers, lines

All in `tkkit/plot/style.py`, `ChartStyle`. Typography, marks and strokes are in points (1 pt =
1/72 inch); paddings and minimum sizes in 96-dpi pixels. Both are multiplied by the display scale
only.

| token | points | px at 100 % | px at 125 % | used for |
|---|---|---|---|---|
| `title_pt` | 11 bold | 15 | 18 | the chart title |
| `axis_title_pt` | 10 | 13 | 17 | x and y axis titles |
| `tick_pt` | 9 | 12 | 15 | x and y tick labels, colour bar labels |
| `legend_pt` | 9 | 12 | 15 | legend names, "+N more" |
| `caption_pt` | 9 | 12 | 15 | the caption, the note |
| `message_pt` | 10 | 13 | 17 | "No data", a message, "Too small" |
| `tip_pt` | 9 | 12 | 15 | the hover tip |
| `marker_pt` | 5 | 6.7 | 8.3 | point markers (diameter), legend swatches |
| `marker_dense_pt` | 3 | 4.0 | 5.0 | points of a raster of 30,000 and more |
| `line_pt` | 1.2 | 1.6 | 2.0 | series lines, the fit line |
| `axis_line_pt` | 0.75 | 1.0 | 1.25 | axis lines, tick marks, box outlines |
| `grid_line_pt` | 0.75 | 1.0 | 1.25 | grid lines |
| `tick_len_pt` | 3 | 4.0 | 5.0 | tick marks |
| `busy_line_pt` | 2.25 | 3.0 | 3.75 | the busy line |

| token (96-dpi px) | value | at 125 % | used for |
|---|---|---|---|
| `pad` | 8 | 10 | canvas edge to the outermost band |
| `gap` | 6 | 7.5 | between bands; tick mark to label |
| `legend_swatch` | 14 | 17.5 | the swatch column of a legend entry |
| `legend_name_max` | 160 | 200 | longest legend name before it is cut |
| `category_label_max` | 120 | 150 | longest category tick label before it is cut |
| `colorbar_width` | 12 | 15 | the colour bar |
| `min_plot_w` x `min_plot_h` | 96 x 64 | 120 x 80 | below this: "Too small" |
| `x_tick_spacing` | 80 | 100 | one x tick about every so many pixels |
| `y_tick_spacing` | 40 | 50 | one y tick about every so many pixels |
| `hit_px` | 8 | 10 | how near the pointer must be to a mark |
| `box_half_max` | 34 | 42.5 | half the width of a box, at most |

Counts: `min_ticks` 3, `max_ticks` 12, `raster_threshold` 1,000, `outline_max` 300 (markers get a
separating outline up to this many), `legend_max_frac` 0.38, `legend_max_rows` 3,
`caption_max_lines` 3, `resize_debounce_ms` 40.

Why these: the tick, legend and caption texts are one size (9 pt) so that they read as one quiet
layer under the title (11 pt bold) and the axis titles (10 pt). Tick labels are the smallest text
a chart may draw; a chart that needs smaller ticks needs fewer ticks.

Changing a size for one project: `style = DEFAULT.with_(tick_pt=10)` and pass `style=` to the
charts, or define a dict `CHART = {"tick_pt": 10}` in `tkkit/theme.py`, which every chart then
uses. A number written in a draw path instead is found by the source scan (`checks/check.py`,
group `scan`).

Colours: ten series colours that hold apart for the common colour-vision deficiencies (smallest
pairwise CIELAB distance 26, each at least 47 from white). After ten series the markers change
(points) or the line becomes dashed (lines), so that series 11 is not series 1 again. Values (heat
map, density) use one sequential ramp or a diverging one with a neutral middle; missing values are
grey, never a colour of the ramp.

## 7. Ticks

Numeric axes

- Steps are 1, 2, 2.5 or 5 times a power of ten. The number of ticks follows the axis length:
  about one per `x_tick_spacing` / `y_tick_spacing`, at least 3, at most 12.
- Labels are written with the digits the step needs and no more (step 0.25 gives "1.25", step 10
  gives "20"). From a million up and under a thousandth they are written as "1.5e6"; never "-0".
- An axis may be declared `whole` (counts): its ticks are whole numbers only.
- After the labels are measured, any two that would touch are thinned (every second, then every
  fifth), keeping the round ones.
- Grid lines are drawn at the ticks and nowhere else.

Category axes

- Each label gets the slot of its category, up to `category_label_max`. Labels that do not fit
  are shown at a round stride (every 2nd, 5th, 10th, 20th, 50th, 100th), and a label longer than
  its room is cut with an ellipsis. The cut is chosen so that two different names never read the
  same: first at the end ("batch number…"), then in the middle ("a rath…ber 3") when the names
  differ only at their end, then down to the part that differs when they share a long beginning.
  Labels are never rotated and never shrunk.
- 600 categories give six or seven labels, not 600 slivers.
- The full name is always in the hover tip.

A y axis title is drawn rotated where Tk can (8.6 and later). Long axis titles are cut with an
ellipsis at the plot's length.

## 8. When there is not enough room

A chart is often given less room than it wants. What gives way, in this order (`GIVE_WAY`):

1. the caption (fewer lines, then none),
2. legend entries (the last ones become "+N more"),
3. the legend,
4. the axis titles,
5. the title,
6. the plot: under `min_plot_w` x `min_plot_h` the chart draws only the words "Too small".

Every step is recorded in `layout().left_out` as a line (`"legend: 4 entries"`, `"caption"`,
`"plot: 80 x 40"`). A test for a small size asserts on those lines; a user sees an ellipsis or
"+N more" and can enlarge the window.

`min_size()` is the size at which nothing has yet given way beyond the caption. Give it to the
layout as the cell's `minsize`, so that the window's minimum size protects the chart.

## 9. Large data

- Up to `raster_threshold` (1,000) marks are canvas items, so the hover can highlight one.
- Above it the marks are painted into one image (numpy to Pillow to one `PhotoImage`) and the
  canvas holds a single item. 200,000 points draw in tens of milliseconds; 200,000 canvas items
  would take seconds and make every later redraw of the window slow.
- In the image a series is shaded by density (`style.density_shade`) where its densest place holds
  four points or more, so that a cloud shows its structure instead of a solid mass; a thinner
  series keeps its plain colour. From 30,000 visible points the small marker (`marker_dense_pt`)
  is used. Shading is only allowed where colour names a group; where colour encodes a value (a
  colour bar) it would mislead, and a rule forbids it.
- Series do not bury each other. Series of the same marker shape and like size are one layer in a
  mixed order: each is on top in a place in proportion to its own points there, the same picture
  at every draw. A series with 64 times fewer points than the largest is painted over the larger
  ones, so a handful of points is never under a cloud. Series of like size with different marker
  shapes (from the eleventh series on) are separate layers, the later on top.
- Above `style.point_cap` (400,000) a scatter draws a sample and says so: "showing 400,000 of
  1,100,000" in the note's place (unless `set_note` gave a text) and in `layout().left_out`;
  `sampled()` gives both numbers. A small series keeps every point; the others keep their share,
  their lowest and highest x and y and a seeded sample, so the picture does not change from draw
  to draw. The axes and the fit are those of all points. `max_points=` changes the cap for one
  call, 0 removes it. Sampling costs `set_data` about 27 ms per million points; for more, call
  `sample_series(series, cap)` in a job and hand over `set_data(series=..., total=...)`.
- A histogram of many values is binned in a job: `counts, edges = histogram_bins(values, bins)`
  (about 1 ms per 100,000 values, every value counted, no sample), then
  `chart.set_counts(counts, edges)` on the Tk thread, which costs nothing that grows with the
  data.
- `set_data(x, y, groups=...)` takes the group of each point as a list or an array; the split
  (`split_groups`) costs about 14 ms for 200,000 points in 12 groups.
- Without numpy there is no image: every k-th point is drawn and `left_out` says so.
- The hover still works on a raster: the nearest point comes from one numpy scan of the drawn
  positions (about a millisecond for 200,000 points), not from canvas items.
- Preparing the arrays (sorting, binning, the fit) belongs in a worker; `set_data` on the Tk
  thread should receive arrays that are ready. See `latency.md`.
- A resize is debounced (40 ms) and repaints the marks once at the end, not per event.

## 10. States: empty, message, error, busy, too small

One chart, five states, one layout. The axes' bands keep their size across them, so a chart does
not jump when its data arrives.

| state | call | what is seen |
|---|---|---|
| empty | `clear()` or no data yet | the axes, the titles, "No data" in the plot's place |
| message | `show_message("Select a group on the left to see its series")` | the text in the plot's place, wrapped |
| error | `show_message(text, kind="error")` | the same, in the error colour: what failed and what to do |
| busy | `set_busy(True, "Updating...")` | the old marks stay, a line above the plot, the word in the note's place |
| too small | (by size) | the words "Too small" and nothing else |

A message is the one text allowed inside the plot rectangle, because there are no marks to cover.

## 11. The rules a chart is checked against

`check_chart(chart)` returns a list of violations, each a line "`<rule>: <what and where>`";
`assert_clean(testcase, chart, what)` fails a test with them. `check_layout(layout)` does the same
from a `ChartLayout` alone.

| rule | fails when |
|---|---|
| band over plot | the legend, the colour bar, a title or the caption band meets the plot rectangle |
| text over plot | any text other than a message lies in the plot rectangle |
| tick labels overlap | two tick labels of one axis touch |
| text outside canvas | a text's box leaves the canvas |
| band outside canvas | a band leaves the canvas |
| plot too small | the plot is under the minimum and the chart does not say "Too small" |
| too few ticks | an axis with data has fewer than 3 ticks |
| cut without ellipsis | a text was shortened and does not show it |
| silent drop | something was left out and `left_out` does not name it |
| title far from plot | an axis title is further from what it labels than 1.5 times its height |
| grid not at ticks | a grid line is not at a tick |
| font family | Tk draws the texts in another family than the chart asked for (a name Tk cannot resolve silently becomes a fallback face), or a named font such as "TkDefaultFont" was given as a family |
| value colours shaded | the marks' colours encode a value (the chart has a colour bar) and the chart also shades them by density |
| marks touch | the marks of neighbouring category slots (bars, boxes) leave no gap although a slot is four pixels or wider |

Use it in the application's own tests for every chart, in every state the tab can reach, at the
smallest supported window and at the display scales in use:

```python
from tkkit.plot import assert_clean

def test_chart_clean_at_minimum(self):
    self.app.set_size(1280, 720)
    for state in ("empty", "loaded", "many_series", "long_names"):
        self.app.put(state)
        chart = self.app.tab("results").chart
        chart.draw_now()
        assert_clean(self, chart, "results/%s" % state)
```

## 12. Writing a new chart type

Subclass `Chart` and fill the hooks; do not draw outside them.

| hook | returns |
|---|---|
| `_has_data()` | whether there is anything to draw |
| `_home_view()` | `(xlo, xhi, ylo, yhi)` showing all the data |
| `_clamp_view(view)` | the nearest allowed view (category axes stay inside their categories) |
| `_axis(which)` | the kind of axis "x" or "y": `{"kind": "numeric"}`, `{"kind": "whole"}`, `{"kind": "category", "names": [...]}`, or None for no axis; the base makes the ticks |
| `_grid(which)` | whether grid lines are drawn at that axis' ticks |
| `_square()` | True to make the plot rectangle square |
| `_legend_entries()` | a list of `LegendEntry` |
| `_caption_lines_extra()` | lines the chart adds to the caption (the names of reference lines when there is no legend) |
| `_colorbar()` | `{"limits": (lo, hi), "cmap": name, "title": text}` or None |
| `_draw_marks(plan)` | nothing; paints inside `plan.rect` with `self.markers`, `self.polyline`, `self.image` (anything beyond the rectangle is masked afterwards) |
| `_hit(x, y)` | the payload of the mark at a pixel, or None |
| `_tip_text(payload)` | the tip's text |
| `_mark_xy(payload)` | the pixel of a mark, for the hover ring |

Then: add the type to `tkkit/plot/gallery.py` with its variants (few, many, long names, empty), a
test that runs `assert_clean` over those variants at two sizes and two scales, and a draw-time
test at the largest data the type claims to carry.

A defect met while building these, kept here because it will be met again: a `tkinter.font.Font`
object that is garbage-collected on a thread other than Tk's makes that thread call into Tk and
can stall the program. `Chart` keeps its fonts in a dict and deletes them itself on `<Destroy>`;
a new chart must take its fonts from `Chart` and not create its own.

## 13. The gallery

```
python -m tkkit.plot.gallery                      every chart and variant, by page
python -m tkkit.plot.gallery --size 1280x775      at a given window size
python -m tkkit.plot.gallery --scale 1.25         at a given display scale
python -m tkkit.plot.gallery --page States        one page
```

Pages: Scatter, Line, Bar and box, Histogram and heatmap, States, More; 32 variants in all,
including the hard ones (24 series, 600 categories, 120 boxes with long names, 200,000 points,
texts far longer than the room). Look at the gallery at the smallest supported size and at 125 %
before changing a token: a change that helps one variant often costs another.

The walk-through report (`walkthrough-report.md`) captures the application's own charts in
place; the gallery is for the chart kit itself.

## 14. What it costs

Measured on an ordinary desktop, quiet, Python 3.8, a chart of 640 x 420:

| what | time |
|---|---|
| scatter of 200,000 points, first draw | 36 to 62 ms |
| scatter of 5,000 points | 11 to 32 ms |
| scatter of 200,000 points at 2000 x 1100, 125 %, draw and paint | about 90 ms |
| scatter of 600,000 / 1,100,000 points (400,000 drawn) | 15 to 18 / 27 to 31 ms sampling in `set_data`, then 95 to 125 ms |
| `histogram_bins`, 600,000 values (in a job) | 5 to 9 ms |
| `set_counts` | under 0.1 ms |
| `split_groups`, 200,000 points in 12 groups | 9 to 14 ms |
| hover over a raster of 200,000 points | 2 to 6 ms |
| a resize while dragging | one draw 40 ms after the last event |

The rows from 600,000 points down were measured with other programs running. These are the
numbers the kit's own tests hold (`tests/kit/test_plot_draw.py`, `test_plot_many.py`), judged by the
timing rule in `latency.md`. An application's chart that is slower than this is slow in what it
does before `set_data`.

Not in the kit: export of a chart to a picture file, logarithmic axes, date axes, stacked bars,
and a second y axis. Add them as chart types or hooks by the steps in section 12; do not draw
them onto a chart from outside.
