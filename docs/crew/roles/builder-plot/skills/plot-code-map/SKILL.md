---
name: lessons-builder-plot-plot-code-map
description: Where each chart, painter and constant lives in semlab/plot and tests/plot, from the role's own Discovered notes. Use when you need to know which module holds it, before you search for it.
---

# plot-code-map

semlab/plot has eleven chart modules on one `Chart(tk.Canvas)` base, two painters (screen and PNG), a size-factor system and a three-page gallery. This map says where things are, so a run does not search the tree each time. A run that moves a feature says so under `## Discovered`.

## Do first

- Base, painters, factor, fonts, points: `semlab/plot/core.py` (`Chart`, `_CanvasPainter`, `_PilPainter`, `Transform`, `PointLayer`).
- Charts: `wafermap.py`, `diemap.py`, `line.py`, `scatter.py`, `box.py`, `bar.py`, `heatmap.py`, `histogram.py`, `imageview.py`; `_category.py` `CategoryChart` under box, bar and heat map.
- Colours: `palette.py`; ticks: `ticks.py`.
- Gallery: `gallery.py` (pages `basic`, `scale`, `folds`; `export_all`); run `python -m semlab.plot --export <dir>`.
- Tests: `test_pure.py`, `test_widgets.py`, `test_scale.py`, `test_heatmap.py`, `test_plotsize.py`, `test_timing.py`.

## Rules

### Look up the base chart, painters and the size factor in core.py

- Painters: `_Painter`, `_CanvasPainter`, `_PilPainter` (`text` rotates about the anchor, as Tk does); `Chart._text_width` (the one text-width cache, `_tw_cache`), `Chart._font`, `export_png(path, scale)` (renders at the chart's effective factor).
- Points: `Transform`, `PointLayer` (`draw(..., shade=)`), `rasterize_points`, `density_shade`, `POINTS_VECTOR_MAX = 1000`, `RASTER_ABOVE = 4000`, `OUTLINE_MAX = 300`, `STAMP_BUDGET`.
- Size factor (D-17): `REFERENCE_SIZE`, `SCALE_STEPS`, `AUTO_MAX`, `USER_MIN/MAX`, `round_factor`, `auto_factor`, `set/get_plot_scale`, `set/get_auto_scale`, `_notify_charts`; `Chart.set_scale`, `effective_scale`, `_scale_changed`, `_on_map`, `_display`; painters carry `k` (`p.k`, `self._k`).
- Fonts and helpers: `ui_family`, `UI_FAMILIES`, `one_value`, `Chart._colorbar_shown`, `_control_held`, `_category_ticks` thinning.

Why: nearly every change goes through the factor, the painters or the text cache; a second version of any of them breaks the PNG-equals-screen promise.

Example: a new mark's radius is `base * self._k`, capped by the neighbour gap; its text width comes from `p.text_width`.

### Look up each chart's own helpers here

- `diemap.py`: `DieMap`, `thin_labels`, `typical_spacing`, `_labelled_guides`, `_point_r`, `_gap_px`, `label_sides`, `group_series`, `boxes_overlap`.
- `wafermap.py`: `WaferMap`, `int_ticks`, `scale_limits`.
- `line.py`: `LineChart`, `LineSeries`, `finite_runs`, `CROWD_VERTICES = 2000`.
- `scatter.py`: `ScatterChart`, `_explicit_colors` (decides shading), `least_squares`, `group_codes`.
- `box.py` `box_stats`; `bar.py` `BarChart`; `_category.py` `CategoryChart` (the scrolling window shared by box, bar and heat map).
- `heatmap.py`: `HeatMap`, `column_label_plan`, `column_label_extent`, `thinned`, `truncate_middle`, `ROW_READ`, `ROW_DENSE`, `DENSE_ROWS`, `SMALL_CELL`, `COL_MAX`, `LABEL_CAP`, `HEAT_VECTOR_MAX = 1500`.
- `histogram.py`: `Histogram`, `histogram_bins`, `marker_label_side`.

Why: the pure helpers have their own tests in tests/plot/test_pure.py; a change there is tested without a window.

Example: a label-overlap change in the die map belongs in `thin_labels` and is tested in test_pure, then seen on both gallery pages.

### Look up the gallery and the tests here

- `gallery.py`: demo data (`demo_die_layout`, `demo_wafer_dies`, `demo_image`), `build`, `fill`, `export_all(widgets, folder, scale, prefix)`, scale page (`scale_grid_layout`, `scale_line_layout`, `scale_profiles`, `scale_wafer_dies`, `SCALE_WIDGETS`, `build_scale`, `fill_scale`), folds page (`fold_feature_names`, `fold_coefficients`, `permutation_r2`, `FOLD_WIDGETS`, `build_folds`, `fill_folds`), `PAGES`, `parse_size`, `step_scale`; CLI `--export DIR --page --scale --size WxH --auto on|off --resolution N`.
- tests/plot: `test_scale.py` (scale widgets), `test_timing.py` (D-8 timing; `TimingLargeFactorTest`, `TimingLargeUserTest` with `SIZE`, `USER`, `AUTO`, `TAG`), `test_plotsize.py` (factor, layout at 2.0, `FontFamilyTest`, `ColourBarTest`, `CaptionTest`), `test_heatmap.py`.
- Facts: in Tk 8.6 `canvas.bbox` of rotated text is the rotated box (test slanted labels by spacing); Python 3.8's `nametofont` has no `root` (use `tkfont.Font(root=w, name="TkDefaultFont", exists=True)`); a Tk `font.measure` costs about 0.14 ms.

Why: the gallery is the role's evidence; reusing its builders keeps the PNGs comparable from run to run.

Example: a new chart gets a widget on the right page in `gallery.py`, a pure-helper test, a timing case and a PNG in the handoff.

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
