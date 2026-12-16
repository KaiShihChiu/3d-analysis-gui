---
name: lessons-builder-plot-plot-code-map
description: Use when you need to know which module of semlab/plot or tests/plot holds a chart, a painter, a constant or a test helper, before you search for it.
---

# plot-code-map

semlab/plot has nine chart modules on one `Chart(tk.Canvas)` base, three painters (screen, PNG, and on Windows Tk's own GDI for the points' image), a size-factor system with a fit search and give-way levels, kind tags on every canvas item (D-47: the plot area holds the data only), a `shown` query, and a three-page gallery. This map says where things are, so a run does not search the tree each time. A run that moves a feature says so under `## Discovered`.

## Do first

- Base, painters, factor, fit and give-way, kinds, `Shown`, legend and caption, text cuts: `semlab/plot/core.py`.
- Charts: `wafermap`, `diemap`, `line`, `scatter`, `box`, `bar`, `heatmap`, `histogram`, `imageview`, `_category`; GDI image `_tklook.py`.
- Gallery `gallery.py` (`--export`); tests: `test_outside`, `test_shown`, `test_fit`, `test_title_rule`, `test_timing`, `test_point_image` and more below.

## Rules

### Look up the base chart, painters, the size factor, the fit search and what a render showed in core.py

- Painters: `_Painter`, `_CanvasPainter(canvas, tag="content", kind=KIND_DATA)`, `_PilPainter` (`text` rotates about the anchor, as Tk does); each has `text_width(s, size, bold)` and `set_kind`. `Chart._text_width` (the one Tk measure, cache `_tw_cache`) and `Chart._text_height` (line height, same cache); `Chart._font`; `export_png(path, scale)` draws at the factor its own fit search finds with Pillow widths. `_ShiftedPainter` draws a painter's coordinates shifted into an image. On Windows (`TK_LOOK`, True on win32) a point image is drawn by `semlab/plot/_tklook.py` `TkLookPainter(w, h, ox, oy, k, bg)`: `line`, `oval`, `ovals`, `rect` with Tk's own GDI calls into a DIB, then `image()`; `tk_round` and Tk's two dash styles live there; every create and draw call checks its result and raises OSError, and `_free` is safe in any state.
- Kinds (D-47): every canvas item has one tag `kind:<name>`; `KIND_DATA`, `KIND_GRID`, `KIND_AXIS`, `KIND_RESULT`, `KIND_SELECT`, `KIND_VALUE` make `PLOT_KINDS` (allowed inside the plot rectangle); outside it `KIND_MASK`, `KIND_TITLE`, `KIND_LEGEND`, `KIND_CAPTION`, `KIND_COLORBAR`, `KIND_LABEL`, `KIND_NOTE`, `KIND_MESSAGE`, `KIND_BUSY`, `KIND_TIP`, `KIND_DECOR`. Set them with the context manager `drawing(p, kind)` or `_Painter.set_kind`.
- Points: `Transform`, `PointLayer` (`draw(..., shade=, underlay=, image_max=, underlay_box=)`, `imaged`, `rastered`), `rasterize_points`, `density_shade`, `POINTS_VECTOR_MAX`, `RASTER_ABOVE`, `OUTLINE_MAX`, `SUPERSAMPLE_BELOW`, `STAMP_BUDGET`.
- What a render showed: `Shown` (named tuple `what text title size k pending outside left_out`), the `SHOWN_*` and `TITLE_*` constants, `OUT_*` names (`OUT_LEGEND`, `OUT_LEGEND_ENTRIES`, `OUT_CAPTION`, `OUT_COLORBAR`, `OUT_LABELS`, `OUT_MARKER`, `OUT_NOTE`) and `TOO_SMALL_TEXT` (module level); `Chart.shown` (read-only property beside `shown_scale`; the render stores `Chart._shown` for a canvas painter only, so an export leaves it; `pending` is True while a render is asked for and not run), `Chart._said_too_small`, `_said_outside(p, what)`, `_said_left_out(p, what)`. A chart overrides `Chart._title_full()` for its whole title, and `_title_display` cuts it.
- Size factor (D-17): `REFERENCE_SIZE`, `SCALE_STEPS`, `AUTO_MAX`, `USER_MIN`/`USER_MAX`, `COMBINED_MAX = 2.5` and `combined_factor(user, auto)`, `round_factor`, `auto_factor`, `set_plot_scale`/`get_plot_scale`, `set_auto_scale`/`get_auto_scale`; `Chart.effective_scale()` (the wanted factor), `drawn_scale()` (the factor drawn), `shown_scale()` (the drawing as a user factor), `_k_wanted` (what `_scale_changed` and `_on_map` compare with), `set_scale`, `_display`.
- Fit search and give-way: `MIN_PLOT = 40` and `Chart._min_plot(p)` (`MIN_PLOT * k`), `_fit_scale(w, h, want, painter=None)` runs `_fit_at` once per give-way level, `_room` (how many of `_give_way()` gave way), `_give_way()` (legend entries, legend, caption, then `_give_way_own()` of the widget), `_gave(what)`, the class flag `_fit_search` (False for ImageView), `_plot_view_rect`, `_plot_slack`, `_plot_fits`, `_layout_memo` (the last layout, keyed by factor and `_room`, reused by the render).
- One render: `Chart.batch()` (a context manager; `redraw` defers through `_hold` / `_held` until the outermost block ends).
- Layout and axes: `_layout_rect` (y tick labels measured twice), `_draw_axes(p, tr, xt, yt, w, h, full=None)`, `square_rect`, `title_shift`, `Chart.SQUARE_ALIGN`, `fit_equal_aspect`, `_numeric_ticks` (thins overlapping vertical ticks), `_whole_ticks`, `_category_ticks`.
- Text: `truncate_words` (the one cut for titles, axis titles and the colour bar title: whole, at a word, or left out), `truncate_text` (end cut, never inside a parenthesis, via `_outside_parens`; legend names), `annotation_fields`, `fit_annotation` (whole fields only; the caption's lines), `ui_family`, `UI_FAMILIES`, `Chart._title_display`.
- Outside the plot (W5-plot-outside): `_draw_outside(p, tr, w, h, full=None)` draws the shared legend and the caption; the legend comes from the widget's `_legend_all()` (entries `(name, colour)` or `(name, colour, dashed)`) with `_legend_kind` ("dot" or "line"), `MAX_LEGEND = 12`, `_legend_x0`, `_legend_plan` (right of the plot from `LEGEND_RIGHT_MIN = 360` k px of canvas width, else rows under it), `_draw_legend`, `_draw_legend_under`, `_draw_swatch`, `_legend_fit`; the caption from `_caption_text()` through `_caption_lines`, its room `_under_height`.
- Colour bar: `_draw_colorbar(..., unit="", right=None)` (keeps every s-th tick when the gap is under a line height; the title takes at most `COLORBAR_TITLE_MAX = 120` k), `Chart._colorbar_shown`, `_one_value`.
- Busy and hover: `_paint_busy` (tag "busy", `KIND_BUSY`) draws the amber `BUSY_LINE` just above the plot, the text only in the title row where it fits; `Chart._show_tip` repaints a far old tip first (`_far_from`, `_tip_at`); `_control_held`.

Why: nearly every change goes through the factor, the fit, the painters, the kinds or the text cache; a second version of any of them breaks the PNG-equals-screen promise or puts an untagged item where test_outside fails it.

Example: a new mark's radius is `base * self._k`, capped by the neighbour gap; it is drawn in `drawing(p, KIND_DATA)`; its text width comes from `p.text_width`; a title it adds goes through `truncate_words`; a note it adds outside the plot gets an `OUT_*` name and a place in `_give_way_own`.

### Look up each chart's own helpers here

- `diemap.py`: `DieMap`, `POINTS_IMAGE_MAX` (= `POINTS_VECTOR_MAX`), `thin_labels`, `typical_spacing`, `_labelled_guides`, `_draw_guides` / `_draw_guide_lines` (grid kind), `_point_r`, `_gap_px`, `label_sides`, `group_series`, `boxes_overlap`; the structure names' band: `_al_across` (a row-wise series: band on top; column-wise: at the right), `_band`, `_band_sizes`, `BAND_NAME_MAX = 120`, `_give_way_own` (`OUT_LABELS`).
- `wafermap.py`: `WaferMap`, `int_ticks`, `scale_limits`; `set_selected` repaints only the 'overlay' tag and does nothing for the die already selected.
- `line.py`: `LineChart`, `LineSeries` (`keep_in_legend`), `band_points(band, series)` (a band takes its series' x), `_legend_pick`, `_whole_axes`, `finite_runs`, `CROWD_VERTICES = 2000`; its legend through core's `_legend_all`.
- `scatter.py`: `ScatterChart`, `_explicit_colors` (decides shading), `_ticks_x`, `_ticks_y`, `least_squares`, `group_codes`; `_legend_all` and `_caption_text` (the `annotation`, R2 / RMSE / n, drawn as the caption under the x title).
- `bar.py`: `BarChart`, `MIN_BARS = 3` and `_min_plot` (min(n, 3) slots in view), `SHARE_W`, `BAR_MIN`, `BAR_TOO_SMALL`, `_pads`, `_labels_fit`, `_share_shown`, `_draw_values` (value kind, on the bar), `_draw_share` (note kind); `box.py` `box_stats`.
- `_category.py`: `CategoryChart` (the scrolling window of box, bar and heat map), `_n_visible` (a 1e-6 tolerance, so 3 slots hold 3 bars), `_draw_scroll_hint` and `_draw_scroll_items` (the hint above the plot, no wider than the plot: whole, the range alone, or none).
- `heatmap.py`: `HeatMap`, `truncate_middle` (the only middle cut: column names), `column_label_plan`, `column_label_extent`, `thinned`, `ROW_READ`, `ROW_DENSE`, `DENSE_ROWS`, `SMALL_CELL`, `COL_MAX`, `LABEL_CAP`, `HEAT_VECTOR_MAX`, `_draw_values` (each cell's value, value kind); its axis titles use `truncate_words`.
- `histogram.py`: `Histogram`, `histogram_bins`, `_marker_lines` (the marker's label above the frame, one part per line when it does not fit, a part wider than the canvas left out), `_give_way_own` (`OUT_MARKER`); the marker line reaches 3 k past the frame to its label. `marker_label_side` is a pure helper tested in tests/plot/test_heatmap.py.
- `imageview.py`: `ImageView._title_full` (the title and the zoom, "W01   150%"), cut by the base `_title_display`; `_zoom_row` (an untitled image's zoom in a row of its own above it), `_give_way_own` (`OUT_NOTE`).
- `ticks.py`: `all_whole`, `whole_ticks`, `WHOLE_EACH_MAX = 12`.

Why: the pure helpers have their own tests in tests/plot/test_pure.py; a change there is tested without a window.

Example: a label-overlap change in the die map belongs in `thin_labels` and is tested in test_pure, then seen on both gallery pages.

### Look up how a chart renders and how DieMap makes and keeps its canvas items here

- Every render is `Chart.redraw` (core.py): `_fit_scale`, then `delete("all")`, `_photos` emptied, the whole chart drawn again through `_CanvasPainter(self, "content")` (`_render`), then `_paint_overlay` (tag "overlay", `KIND_SELECT`) and `_paint_busy` (tag "busy"). No item survives a render and none is cached between renders. `DieMap.set_points`, `set_alignment` and `clear_alignment` each call `redraw` (one render for all of them inside `batch()`).
- A tab switch maps the canvas: `_on_map` re-renders only when a factor change came while it was hidden (`_scale_pending`) and `effective_scale()` differs from `_k_wanted`; a new size goes through `_on_configure` and `_resize_now` (debounced). Otherwise the items stay as they are, and the switch pays Tk's paint of each item, not Python.
- `DieMap._draw_plot`: `_pts.visible(tr, 6 * k)`; the guides go to `PointLayer.draw` as `underlay`, with `underlay_box` from the points to the right and top edges (the leaders), and `image_max=DieMap.POINTS_IMAGE_MAX`; when more than `POINTS_VECTOR_MAX` points are visible the guides are drawn on top instead. Then the aligned TEM series: one polyline, an arrow, and per aligned point in view a ring oval and a point oval.
- `PointLayer.draw(..., underlay=, image_max=, underlay_box=)`: on the canvas, up to `min(image_max, POINTS_VECTOR_MAX)` visible points go into one opaque image by `_draw_point_image(p, tr, xs, ys, r, fills, outline, underlay, box)` (the grid, the underlay, then the ovals, one pixel per canvas pixel; `imaged` records it). It returns False when GDI fails (OSError, MemoryError): the failure is said once on stderr (`_say_gdi_failure`, `_GDI_FAILURE_SAID`) and the points and underlay are drawn as canvas items instead. Without an image: `_CanvasPainter.ovals` up to `POINTS_VECTOR_MAX` (white outline only up to `OUTLINE_MAX = 300`), above it one raster from `rasterize_points` (supersampled below `SUPERSAMPLE_BELOW`, disc area capped by `STAMP_BUDGET`) through `_CanvasPainter.raster`; `rastered` records which. `hit` searches the drawn pixel positions either way; an export draws ovals.
- `DieMap._draw_decor` draws outside the frame only (D-47): the frame's top and right edges (axis kind), "Row n" right of the band and "Col n" above it from `_labelled_guides` (`thin_labels`; "Col n" never left of the frame), the colour bar when values are set, then `_draw_alignment_labels(p, tr, w, boxes)`: per structure shown (thinned) a tick on the frame (axis kind) and its bold name in the band (label kind, cut by `truncate_text` to `BAND_NAME_MAX` k), and "TEM order" (or "TEM") where it overlaps nothing. A click: `_on_pick` sets `_picked`, then `_paint_overlay` redraws the "overlay" tag only (`_draw_overlay`, one ring). Hover: `_show_tip` in the "tip" tag.
- `export_png` renders the same `_render` with `_PilPainter`, whose `ovals` and `raster` draw into Pillow: a new item kind on screen keeps the PNG equal to it.
- Where it is used and tested: `semlab/ui/tabs/alignment.py` (`self.diagram = DieMap(self.pos_frame)`) and `semlab/ui/tabs/features.py` (builder-ui's); gallery widgets `diemap`, `diemap_grid`, `diemap_line`; `test_timing.py` `test_diemap_600_grid_and_line` and `test_diemap_tab_switch`, `test_scale.py` `test_diemap_grid_600`, `test_widgets.py` `DieMapTest`, `test_point_image.py`.

Why: a change to what a chart costs on a tab switch has to know whether the switch renders at all; with no render on a plain switch, only fewer or cheaper canvas items make it faster.

Example: E-229 measured the Alignment DieMap (600 points, about 780 items) at 7 to 15 ms of each switch, with no render on it. Since W3-plot-diemap-paint the points and guides are one image (`image_max`): at 900 by 600, 600 ovals took about 25 ms of paint, their image 11.5 ms; `tests/plot/test_timing.py` `test_diemap_tab_switch` holds the median of 20 switches to `BUDGET_SWITCH = 25.0` ms.

### Look up the gallery and the tests here

- `gallery.py`: demo data (`demo_die_layout`, `demo_wafer_dies`, `demo_image`), `build`, `fill`, `export_all(widgets, folder, scale, prefix)`, scale page (`build_scale`, `fill_scale`, `SCALE_WIDGETS`), folds page (`build_folds`, `fill_folds`, `FOLD_WIDGETS`), `PAGES`; CLI `--export DIR --page --scale --size WxH --auto on|off --resolution N` (an export runs a withdrawn root and shows no window).
- tests/plot: `_background.py` (`need`, `background(win, "WxH")`: a root from `semlab.ui.background`, cloaked at the screen's 0,0 corner, D-18; it returns the mode, "off screen" only where cloaking failed); `test_outside.py` (`real_shaped`, `every_chart`, `kind_of`, `inside_faults`, `moved_text_faults`, `tolerance(k)` = 2 + 1.5 k, `_RecordingPil`; `GalleryOutsideTest`, `ShownOutsideTest`, `ExportOutsideTest`); `test_shown.py` (`agree(test, c, where)` checks `shown` against the canvas; `ShownTest.settle(c)` runs Tk until `not c.shown.pending`); `test_fit.py` (`make_chart(kind, parent, w, h)`, `text_faults`, `ellipsis_faults`, `titles_of`, `bars_in_view`, `count_renders`; `BatchTest`, `FitScaleTest`, `SelectionFrameTest`); `test_title_rule.py` (`make_more(kind, ...)` for box, wafer, heat, histogram, image; `scan_source(name, src)`; `TitleRuleTest`, `TitleCodeScanTest`); `test_point_image.py` (`SamePixelsTest`, `TkLookPainterTest`); `test_image_fallback.py` (`GdiStub(fail, after)` with `forced()` and `leaked()`, `gui_objects()` by GetGuiResources, `failing(case)`, `CASES`; `PainterFailureTest`, `ChartFallbackTest`, `FallbackPixelsTest`); `test_band_titles.py`; `test_ticks_labels.py`; `test_legend.py`; `test_timing.py` (`TimingTest`, `TimingLargeFactorTest`, `TimingLargeUserTest`, `test_diemap_tab_switch`, `BUDGET_SWITCH`; budgets through `tests/_timing.py` `check_budget`); `test_plotsize.py` (`PureFactorTest`, `FactorTest`, `LayoutAtFactor2Test`, `FontFamilyTest`, `ColourBarTest`, `CaptionTest`); `test_pure.py` (`TipRepaintTest`); `test_scale.py`, `test_heatmap.py`, `test_widgets.py`.
- `tests/plot/paint_probe.py` is a probe, not a test: `background_root(size, log)` (cloak, foreground lock, give back), `capture(widget, hwnd)` (PrintWindow), and a switch-paint command line (`--size --scale --display --dpi --layout --points --zoom --switches --rounds --modes --hide --capture --log`). Run it under the check's window poller (`checks/_watch.py` `Watcher`).
- Facts: in Tk 8.6 `canvas.bbox` of rotated text is the rotated box (test slanted labels by spacing); a withdrawn Tk window keeps the size of its first content; Tk repaints one rectangle per idle, the union of all damage; Python 3.8's `nametofont` has no `root`; a Tk `font.measure` costs about 0.14 ms.
- Scratch tools of earlier runs (an audit of items inside the plot by kind, a room probe of the Alignment tab at 1280x775, capture and contact-sheet scripts) were in those runs' scratch folders and are gone: write them again from what their handoffs say they did.

Why: the gallery is the role's evidence; reusing its builders and test helpers keeps PNGs and walks comparable from run to run.

Example: a new chart gets a widget on the right page in `gallery.py`, a kind in `make_chart` or `make_more`, a place in `every_chart` of test_outside, a pure-helper test, a timing case and a PNG in the handoff.

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
