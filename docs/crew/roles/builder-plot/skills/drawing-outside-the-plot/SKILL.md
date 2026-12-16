---
name: lessons-builder-plot-drawing-outside-the-plot
description: "Use when you add or move anything a chart draws besides its data (legend, caption, labels, a note, colour bar, busy mark) or give canvas items their kind: the plot area holds the data only (D-47)."
---

# drawing-outside-the-plot

Since W5-plot-outside (D-47, contracts 3.1 "The plot area holds the data only") nothing but the data's own kinds may lie inside a chart's plot rectangle: legends, the statistics caption, row, column and structure names, notes, colour bars and the busy mark stand outside it, and what does not fit gives way instead of moving back in. An item drawn without its kind, or a new text placed "where there is room" inside the plot, breaks the contract quietly: the screen still looks plausible, and only `tests/plot/test_outside.py` or the owner's eye finds it.

## Do first

- Draw each item inside `with drawing(p, KIND_...)` with the kind it is; inside the plot only `PLOT_KINDS`.
- A new outside thing: an OUT_* name, `_said_outside`, and a place in `_give_way()` / `_give_way_own()`.
- Run tests/plot/test_outside.py (display 1.0 and 1.25) and read `chart.shown.outside` / `left_out`.

## Rules

### Draw inside the plot rectangle only the kinds in PLOT_KINDS, give every item crossing the frame its kind on purpose, and test it with test_outside's tolerance

Every canvas item carries one tag `kind:<name>`, set by the painter (`_Painter.set_kind`, or a block `with drawing(p, KIND_AXIS):`). Inside the plot rectangle only `PLOT_KINDS` may lie: data, grid, axis, result, select, value. An item that only touches or crosses the frame gets the kind it really is: a tick at the frame is `KIND_AXIS`, a marker line that runs past the frame to its label is `KIND_RESULT`. A value written on its own mark (bar values, die values, heat cells) is `KIND_VALUE` and stays on the mark.

Why: the first W5 audit counted the histogram's marker line and the die map's band ticks as "inside the plot" because their bboxes touched the frame; Tk's bbox of a line or a filled rectangle reaches a pixel or two past its edge (and half a stroke), so an exact comparison reports items that are not inside.

Example: `semlab/plot/diemap.py` `_draw_alignment_labels` draws each structure name in `drawing(p, KIND_LABEL)` and its tick on the frame in a nested `drawing(p, KIND_AXIS)`. tests/plot/test_outside.py `inside_faults(c)` flags an item with no single kind, or of a kind outside `PLOT_KINDS` whose bbox reaches more than `tolerance(k)` = 2 + 1.5 k px into `c._tr.rect`; `GalleryOutsideTest` walks 30 charts at 320x260 to 1000x600 and 100/150/250 %, at display 1.0 and (`test_at_the_owners_display`) 1.25.

Lessons: L-252

### Let what does not fit outside give way in the _give_way order and name it in shown.left_out; never move it back inside

When the plot would not fit with all that stands outside it, `_fit_scale` first lowers the factor to the display's floor, then lets `_give_way()` give way one level at a time (`_room`): legend entries (`OUT_LEGEND_ENTRIES`: "+N more", a narrower legend or one row), the legend, the caption, then the widget's own (`_give_way_own`: the die map's `OUT_LABELS`, the histogram's `OUT_MARKER`, an untitled image's `OUT_NOTE`). A new thing drawn outside gets an `OUT_*` name, calls `_said_outside(p, OUT_...)` where it is drawn and checks `self._gave(OUT_...)` before it takes room; it never falls back to a place inside the plot. The export follows the same layout.

Why: the owner asked (D-47) that nothing cover the plot; "move it in when there is no room" brings back exactly what was removed, and a chart that says "Too small" because its legend moved out is worse than one with no legend. `shown.left_out` is how builder-ui and qa read what was dropped without pictures.

Example: core.py `_legend_plan` puts the legend right of the plot from `LEGEND_RIGHT_MIN` = 360 k px of canvas width, else in rows under the plot; `_caption_lines` returns `[]` once `OUT_CAPTION` gave way; the scatter's `annotation` is its `_caption_text`. tests/plot/test_outside.py `ShownOutsideTest.test_a_low_canvas_lets_the_legend_and_labels_give_way` and `test_histogram_marker_label_gives_way`.

### Show a busy chart as the amber line at the frame, with its text only where the title row has room

`set_busy` draws no text over the data: `Chart._paint_busy` draws a 3 px `BUSY_LINE` (amber) bar just above the plot's top edge, and the busy text only in the title row right of the title when it fits there; without a plot (empty, a message, "Too small") the text stands at the top right. The hover tip and a drag band are the only things drawn over the plot, and they are not part of a render.

Why: before W5 the "Updating..." box covered the plot of an untitled chart; D-47 says the window puts no note, toast or busy text over a chart. builder-ui was asked to show the busy state itself where a chart has no title, since the line alone says less.

Example: core.py `_paint_busy` (tag "busy", `KIND_BUSY`) returns after the line when `y0 + th + 8 k > tr.y0 - 5 k` or the text would reach the title (`_title_w`).

## Before hand-back

- `tests/plot/test_outside.py` passes in `checks/builder-plot.py`; a new chart or outside item is in `every_chart` or `real_shaped`.
- The handoff lists, per chart the change reaches, `shown.outside` and `shown.left_out` at the smallest size tried, and the gallery PNGs looked at (export-and-look).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- docs/spec/contracts.md section 3.1, "The plot area holds the data only": what stands where, and the give-way order as accepted.
