---
name: lessons-builder-plot-marks-at-density-and-size
description: "Use when you draw many points, rows or a raster, or a mark that grows with the size factor: open it before the edit, since shaded value colours, merged rings and scrolled rows pass every test and show only in a PNG."
---

# marks-at-density-and-size

At 600 positions, 30,000 points or a size factor of 2, marks stop being independent: they blend, merge or scroll out of view. The fixes that keep a chart fast (rasters, shading, thinning) can also falsify what a mark says.

## Do first

- A colour that encodes a value is never shaded, blended or dimmed; density shading only for categorical colours.
- Rasters for Tk are opaque RGB with the background painted in.
- Every mark that grows with the factor (points, rings, strokes) is capped at half the neighbour gap.
- Above about 120 rows, draw an overview and let hover name the row instead of scrolling readable rows.
- A "no value" mark stays quieter than the values (light outline, no colour of the scale).
- Look at the result at factor 1.0 and 2.0 in the PNGs (export-and-look).

## Rules

### Never change a colour that encodes a value

Shading by density darkens or blends colours; on a value scale that changes the value the reader sees against the colour bar. Shade only colours that name a group.

Why: density shading made yellow value-coded wafer points olive, which read as a different value; only the PNG showed it.

Example: `semlab/plot/scatter.py` sets `self._explicit_colors = True` when the caller passes colours ("they may encode a value: no density shading") and draws with `shade=not self._explicit_colors`; `core.density_shade` serves group colours only.

Lessons: L-23

### Rasters on a canvas are opaque RGB with the background painted in

Paint the chart background into the array and hand Tk an RGB image; never a sparse RGBA.

Why: a sparse RGBA PhotoImage took 1.2 s to create in Tk, the opaque RGB one 1.3 ms.

Example: `semlab/plot/core.py` `rasterize_points(w, h, px, py, rgb, r, bg=BG, ...)`; `PointLayer.draw` draws up to `POINTS_VECTOR_MAX = 1000` visible points as ovals (the DieMap's as one opaque GDI image, see points-image-and-gdi) and one raster above; other widgets switch to a raster above `RASTER_ABOVE = 4000` marks, heat-map cells above `HEAT_VECTOR_MAX = 1500`; the stamped disc area is capped by `STAMP_BUDGET`.

Lessons: L-4

### Cap any mark that grows with the factor at half the neighbour gap

A radius, ring or stroke multiplied by the size factor `k` is limited by the on-screen spacing of its neighbours, so a larger factor never merges marks.

Why: alignment rings grown by the factor chained into a solid band at user factor 2.0, hiding which positions were marked; seen only in a PNG.

Example: `semlab/plot/diemap.py` `_point_r` returns `min(4.5 * k, max(1.6 * k, 0.36 * gap), max(1.0, 0.5 * gap))`, and the ring is `min(ring, max(r + 2.0, 0.5 * gap))` with `gap` from `_gap_px` / `typical_spacing`.

Lessons: L-54

### Above the size where each row can be read, draw an overview and let hover name the row

When reading each row is no longer the point, show all rows at a few pixels each so patterns across rows show, thin the labels, and name the row on hover.

Why: a 600-row heat map at a readable 18 px a row showed 12 of 600 rows behind a tiny scroll thumb, so its column patterns were never seen.

Example: `semlab/plot/heatmap.py` keeps `ROW_READ = 18.0` px up to `DENSE_ROWS = 120` rows, then draws an overview at about 3 px a row (raster) with thinned labels; NaN cells get a lighter outline below 16 px, so "no value" stays quieter than the values.

Lessons: L-35

## Before hand-back

- PNGs at factor 1.0 and 2.0 of every chart the change reaches were looked at: value colours match the colour bar, neighbouring marks do not touch, a dense map shows its overview.
- New marks have a test at factor 2.0 (tests/plot/test_plotsize.py pattern) that neighbouring marks keep a gap.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
