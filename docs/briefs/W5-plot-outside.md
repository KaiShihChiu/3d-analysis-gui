# W5-plot-outside: the plot area holds the data only

For builder-plot. Plan item `W5-plot-outside`. Owner, 2026-12-15 (requirements.md section 2, the
last bullet): "Also mind that some legends, or other things, cover the plot: move all of those
outside, they must not affect the plot." Decision D-47. The rule is in contracts.md 3.1, the
bullet "The plot area holds the data only"; acceptance D15.

## 1. Find them first: an audit with pictures

The owner did not say which chart. So before any change, for every widget of semlab.plot (die
map, wafer map, line, scatter and parity, box and distribution, bar, heat map, image view, the
position diagram, and any other the gallery shows), with real-shaped data (long series names, 12
and 30 groups, 16 structures, a fit with its statistics, a colour scale) at 320x260, 480x360,
640x480 and 1000x600 and at 100, 150 and 250 %:

- list every item the chart draws inside its plot rectangle that is not a data mark, a grid
  line, an axis, a result line or the selection: legend boxes, statistics text, "n =" labels,
  row / column / structure names, "+N more", colour bars, notes, the busy text;
- a table in the hand-back: widget, item, where it is drawn now, where it goes, and one capture
  before and after for each kind. Main reads the captures.

Seen by main in the window's captures already: in the Alignment tab's position diagram, "Row 29",
"Row 0" and the structure names "T1 ... T16" are written on the plot beside and over the points;
the fit charts and parity plots are to be checked for statistics inside the frame.

## 2. Move them

- Contract 3.1 says where each kind goes (right margin or under the plot; a caption line; at the
  frame on the outside at its tick) and that what does not fit outside is cut or left out by the
  title rule's order, never moved back in. A narrow canvas puts the legend under the plot.
- Names that point at a place (a row, a column, a structure) stay readable: on the outside of
  the frame at their tick, with a leader only if two would collide; say what you built.
- `set_busy`: no text over the data (a line at the frame or in the title row).
- The plot may get smaller for it. The rule of "Too small" and `drawn_scale()` hold: at 1280 by
  775 no chart of the window may fall to "Too small" because its legend moved out; if one would,
  the legend is what gives way (fewer entries, then left out), and `chart.shown` says so.
- The hover tip and a drag band are the only things over the plot.

## 3. Ask-able and tested

- `chart.shown` gains what was drawn outside and what was left out for lack of room (say the
  fields; keep the six there are).
- One test over every widget of the gallery: no canvas item other than the allowed kinds lies
  inside the plot rectangle, at the sizes and factors above. Tag the items so that the test asks
  the tags, not the pixels.
- Paint budgets hold (quote the die map switch paint and a 5,000-point scatter before and after).
- `export_png` follows the same rule.

## For builder-ui and qa (say it in Requests, do not edit their files)

What the window itself lays over a chart (notes, the busy overlay, a status text) and which of
your calls it should use instead; what a walk can assert through `chart.shown`.

## Standing

Python 3.8, tkinter Canvas and Pillow only; no window of a test or a probe may be seen or take
the foreground (the foreground lock is in your probe); captures in your scratch, named in the
hand-back with what each must show; numbers with their CPU baseline.
