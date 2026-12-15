---
name: lessons-builder-plot-plot-code-map
description: Use when you need to know which module of semlab/plot or tests/plot holds a chart, a painter, a constant or a test helper, before you search for it.
---

# plot-code-map

semlab/plot has nine chart modules on one `Chart(tk.Canvas)` base, two painters (screen and PNG), a size-factor system with a fit search, and a three-page gallery. This map says where things are, so a run does not search the tree each time. A run that moves a feature says so under `## Discovered`.

## Do first

- Base, painters, factor, fit, text cuts: `semlab/plot/core.py`; colours `palette.py`; ticks `ticks.py`.
- Charts: `wafermap`, `diemap`, `line`, `scatter`, `box`, `bar`, `heatmap`, `histogram`, `imageview`; `_category.py` under box, bar, heat; renders and DieMap's items: rule 3.
- Gallery `gallery.py` (`--export`); tests: `test_fit`, `test_title_rule`, `test_timing`, `test_plotsize` and more below.

## Rules

### Look up the base chart, painters, the size factor and the fit search in core.py

- Painters: `_Painter`, `_CanvasPainter`, `_PilPainter` (`text` rotates about the anchor, as Tk does); each has `text_width(s, size, bold)`. `Chart._text_width` (the one Tk measure, cache `_tw_cache`) and `Chart._text_height` (line height, same cache); `Chart._font`; `export_png(path, scale)` draws at the factor its own fit search finds with Pillow widths.
- Points: `Transform`, `PointLayer` (`draw(..., shade=)`), `rasterize_points`, `density_shade`, `POINTS_VECTOR_MAX`, `RASTER_ABOVE`, `OUTLINE_MAX`, `STAMP_BUDGET`.
- Size factor (D-17): `REFERENCE_SIZE`, `SCALE_STEPS`, `AUTO_MAX`, `USER_MIN`/`USER_MAX`, `COMBINED_MAX = 2.5` and `combined_factor(user, auto)`, `round_factor`, `auto_factor`, `set_plot_scale`/`get_plot_scale`, `set_auto_scale`/`get_auto_scale`; `Chart.effective_scale()` (the wanted factor), `drawn_scale()` (the factor drawn), `shown_scale()` (the drawing as a user factor), `_k_wanted` (what `_scale_changed` and `_on_map` compare with), `set_scale`, `_display`.
- Fit search: `MIN_PLOT = 40` and `Chart._min_plot(p)` (`MIN_PLOT * k`), `_fit_scale(w, h, want, painter=None)`, the class flag `_fit_search` (False for ImageView), `_plot_view_rect`, `_plot_slack`, `_plot_fits`, `_layout_memo` (the last layout, reused by the render).
- One render: `Chart.batch()` (a context manager; `redraw` defers through `_hold` / `_held` until the outermost block ends).
- Layout and axes: `_layout_rect` (y tick labels measured twice), `_draw_axes(p, tr, xt, yt, w, h, full=None)`, `square_rect`, `title_shift`, `Chart.SQUARE_ALIGN`, `fit_equal_aspect`, `_numeric_ticks` (thins overlapping vertical ticks), `_whole_ticks`, `_category_ticks`.
- Text: `truncate_words` (the one cut for titles, axis titles and the colour bar title: whole, at a word, or left out), `truncate_text` (end cut, never inside a parenthesis, via `_outside_parens`), `annotation_fields`, `fit_annotation`, `ui_family`, `UI_FAMILIES`, `Chart._title_display`.
- Colour bar and legend: `_draw_colorbar(..., unit="", right=None)` (keeps every s-th tick when the gap is under a line height; the title takes at most `COLORBAR_TITLE_MAX = 120` k), `Chart._colorbar_shown`, `one_value`; `_draw_legend` takes `(name, colour)` or `(name, colour, dashed)`.
- Hover: `Chart._show_tip` repaints a far old tip first (`_far_from`, `_tip_at`); `_control_held`.

Why: nearly every change goes through the factor, the fit, the painters or the text cache; a second version of any of them breaks the PNG-equals-screen promise.

Example: a new mark's radius is `base * self._k`, capped by the neighbour gap; its text width comes from `p.text_width`; a title it adds goes through `truncate_words`.

### Look up each chart's own helpers here

- `diemap.py`: `DieMap`, `thin_labels`, `typical_spacing`, `_labelled_guides`, `_point_r`, `_gap_px`, `label_sides`, `group_series`, `boxes_overlap`.
- `wafermap.py`: `WaferMap`, `int_ticks`, `scale_limits`; `set_selected` repaints only the 'overlay' tag and does nothing for the die already selected.
- `line.py`: `LineChart`, `LineSeries` (`keep_in_legend`), `band_points(band, series)` (a band takes its series' x), `_legend_pick`, `_whole_axes`, `finite_runs`, `CROWD_VERTICES = 2000`.
- `scatter.py`: `ScatterChart`, `_explicit_colors` (decides shading), `_ticks_x`, `_ticks_y`, `least_squares`, `group_codes`.
- `bar.py`: `BarChart`, `MIN_BARS = 3` and `_min_plot` (min(n, 3) slots in view), `SHARE_W`, `BAR_MIN`, `BAR_TOO_SMALL`, `_pads`, `_labels_fit`, `_share_shown`; `box.py` `box_stats`.
- `_category.py`: `CategoryChart` (the scrolling window of box, bar and heat map), `_n_visible` (a 1e-6 tolerance, so 3 slots hold 3 bars), `_draw_scroll_hint`.
- `heatmap.py`: `HeatMap`, `truncate_middle` (the only middle cut: column names), `column_label_plan`, `column_label_extent`, `thinned`, `ROW_READ`, `ROW_DENSE`, `DENSE_ROWS`, `SMALL_CELL`, `COL_MAX`, `LABEL_CAP`, `HEAT_VECTOR_MAX`; its axis titles use `truncate_words`.
- `histogram.py`: `Histogram`, `histogram_bins`, `marker_label_side`; a marker label part wider than the plot is left out. `imageview.py`: `ImageView._title_display` through `truncate_words`.
- `ticks.py`: `all_whole`, `whole_ticks`, `WHOLE_EACH_MAX = 12`.

Why: the pure helpers have their own tests in tests/plot/test_pure.py; a change there is tested without a window.

Example: a label-overlap change in the die map belongs in `thin_labels` and is tested in test_pure, then seen on both gallery pages.

### Look up how a chart renders and how DieMap makes and keeps its canvas items here

- Every render is `Chart.redraw` (core.py): `_fit_scale`, then `delete("all")`, `_photos` emptied, the whole chart drawn again through `_CanvasPainter(self, "content")`, then `_paint_overlay` (tag "overlay") and `_paint_busy` (tag "busy"). No item survives a render and none is cached between renders. `DieMap.set_points`, `set_alignment` and `clear_alignment` each call `redraw` (one render for all of them inside `batch()`).
- A tab switch maps the canvas: `_on_map` re-renders only when a factor change came while it was hidden (`_scale_pending`) and `effective_scale()` differs from `_k_wanted`; a new size goes through `_on_configure` and `_resize_now` (debounced). Otherwise the items stay as they are, and the switch pays Tk's paint of each item, not Python.
- `DieMap._draw_plot`: `_pts.visible(tr, 6 * k)`; `_draw_guides` (one polyline per row and per column, dashed leaders to the labelled ones) under the points, or on top of them when more than `POINTS_VECTOR_MAX = 1000` are visible; points by `PointLayer.draw`; then the aligned TEM series: one polyline, an arrow, and per aligned point in view a ring oval and a point oval.
- `PointLayer.draw` up to `POINTS_VECTOR_MAX` visible points: `_CanvasPainter.ovals`, one Tcl `create oval` per point, white outline only up to `OUTLINE_MAX = 300` (so 600 points are 600 plain ovals). Above it: one image from `rasterize_points` (supersampled below `SUPERSAMPLE_BELOW`, disc area capped by `STAMP_BUDGET`) through `_CanvasPainter.raster` (`ImageTk.PhotoImage` kept in `_photos`, one `create_image`); `rastered` records which. `hit` searches the drawn pixel positions either way.
- `DieMap._draw_decor`: "Row n" and "Col n" texts from `_labelled_guides` (`thin_labels`), the colour bar when values are set, `_draw_alignment_labels` (a background rect and a bold text per label shown, the "TEM order" caption). A click: `_on_pick` sets `_picked`, then `_paint_overlay` redraws the "overlay" tag only (`_draw_overlay`, one ring). Hover: `_show_tip` in the "tip" tag.
- `export_png` renders the same `_render` with `_PilPainter`, whose `ovals` and `raster` draw into Pillow: a new item kind on screen keeps the PNG equal to it.
- Where it is used and tested: `semlab/ui/tabs/alignment.py` (`self.diagram = DieMap(self.pos_frame)`) and `semlab/ui/tabs/features.py` (builder-ui's); gallery widgets `diemap`, `diemap_grid`, `diemap_line`; `test_timing.py` `test_diemap_600_grid_and_line`, `test_scale.py` `test_diemap_grid_600`, `test_widgets.py` `DieMapTest`.

Why: a change to what a chart costs on a tab switch has to know whether the switch renders at all; with no render on a plain switch, only fewer or cheaper canvas items make it faster.

Example: E-229 measured the Alignment DieMap (600 points, about 780 items) at 7 to 15 ms of each Alignment switch. No render runs on that switch, so the cost is Tk's paint of 600 ovals plus guides and labels; the points as one `PointLayer` raster (the path above `POINTS_VECTOR_MAX`) would make them one image item, with `hit` unchanged.

### Look up the gallery and the tests here

- `gallery.py`: demo data (`demo_die_layout`, `demo_wafer_dies`, `demo_image`), `build`, `fill`, `export_all(widgets, folder, scale, prefix)`, scale page (`build_scale`, `fill_scale`, `SCALE_WIDGETS`), folds page (`build_folds`, `fill_folds`, `FOLD_WIDGETS`), `PAGES`; CLI `--export DIR --page --scale --size WxH --auto on|off --resolution N`.
- tests/plot: `_background.py` (`need`, `background(win, "WxH")`: the cloaked root, D-18); `test_fit.py` (`make_chart(kind, parent, w, h)`, `text_faults`, `ellipsis_faults`, `titles_of`, `bars_in_view`, `count_renders`; `BatchTest`, `FitScaleTest`, `SelectionFrameTest`); `test_title_rule.py` (`make_more(kind, ...)` for box, wafer, heat, histogram, image; `scan_source(name, src)`; `TitleRuleTest`, `TitleCodeScanTest`); `test_band_titles.py`; `test_ticks_labels.py`; `test_legend.py`; `test_timing.py` (`TimingTest`, `TimingLargeFactorTest`, `TimingLargeUserTest`); `test_plotsize.py` (`PureFactorTest`, `FactorTest`, `LayoutAtFactor2Test`, `FontFamilyTest`, `ColourBarTest`, `CaptionTest`); `test_pure.py` (`TipRepaintTest`); `test_scale.py`, `test_heatmap.py`, `test_widgets.py`.
- Facts: in Tk 8.6 `canvas.bbox` of rotated text is the rotated box (test slanted labels by spacing); a withdrawn Tk window keeps the size of its first content; Tk repaints one rectangle per idle, the union of all damage; Python 3.8's `nametofont` has no `root`; a Tk `font.measure` costs about 0.14 ms.

Why: the gallery is the role's evidence; reusing its builders and test helpers keeps PNGs and walks comparable from run to run.

Example: a new chart gets a widget on the right page in `gallery.py`, a kind in `make_chart` or `make_more`, a pure-helper test, a timing case and a PNG in the handoff.

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
