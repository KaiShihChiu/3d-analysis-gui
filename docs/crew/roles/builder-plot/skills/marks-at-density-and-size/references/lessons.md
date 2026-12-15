# Lessons behind lessons-builder-plot-marks-at-density-and-size

## L-4 — 2026-12-14 — [crew-builder-plot] A sparse RGBA PhotoImage took 1.2 s to create in Tk while th
- What: [crew-builder-plot] A sparse RGBA PhotoImage took 1.2 s to create in Tk while the opaque RGB one took 1.3 ms => rule: rasters shown on a canvas are opaque RGB with the background painted in.
- Why: Tk's PhotoImage handles transparency per pixel on Windows, which is three orders of magnitude slower than an opaque put
- How to apply: in `semlab/plot/core.py` `rasterize_points` and any new raster, paint the chart background into the array and hand Tk an RGB image
- Rule: Rasters shown on a Tk canvas are opaque RGB with the background painted in, never sparse RGBA
- Source: handoff-rule of run 20261214-204514-881727#6dfabf32e9

## L-23 — 2026-12-14 — [crew-builder-plot] Density shading made value-coded wafer points olive instead
- What: [crew-builder-plot] Density shading made value-coded wafer points olive instead of yellow, so they no longer matched the colour bar, and only the PNG showed it => rule: never change a colour that encodes a value; shading or blending only for categorical colours.
- Why: a value-coded colour is read against the colour bar; blending yellow with dark density shading gives olive, which reads as a different value
- How to apply: `semlab/plot/scatter.py` `_explicit_colors` decides whether a raster may be shaded (`shade=not self._explicit_colors`), so value-coded points are never shaded; check the wafer map PNG against its colour bar
- Rule: Never change a colour that encodes a value; shading or blending only for categorical colours
- Source: handoff-rule of run 20261214-211322-5e3263#d2eca60438

## L-35 — 2026-12-14 — [crew-builder-plot] A 600-row heat map at readable row height showed 12 of 600 r
- What: [crew-builder-plot] A 600-row heat map at readable row height showed 12 of 600 rows => rule: above the size where reading each row is no longer the point, draw an overview and let hover name the row.
- Why: at a readable 18 px a row, 600 rows show 12 at a time behind a tiny scroll thumb, so the patterns across rows, the reason to draw the map, are never seen
- How to apply: `semlab/plot/heatmap.py` keeps rows at `ROW_READ` (18 px) up to `DENSE_ROWS` (120), and above that draws an overview at about 3 px a row (raster) with thinned labels; hover and the tip name the row
- Rule: Above the size where each row can no longer be read, draw an overview and let hover name the row
- Source: handoff-rule of run 20261214-213736-5ee6f8#b3cc48f8a6

## L-54 — 2026-12-14 — [crew-builder-plot] Rings grown by the factor chained into a band at user 2.0, s
- What: [crew-builder-plot] Rings grown by the factor chained into a band at user 2.0, seen only in a PNG => rule: cap any mark that grows with the factor at half the neighbour gap.
- Why: alignment rings scaled with the size factor touched their neighbours at user 2.0 and chained into a solid band, hiding which positions were marked; only the exported PNG showed it
- How to apply: radius = min(base * k, typical neighbour spacing / 2) for points, rings and their stroke (`semlab/plot/diemap.py` `typical_spacing`, `_point_r`); export the gallery at `--scale 2.0` and look at the die maps
- Rule: Cap any mark that grows with the size factor at half the neighbour gap
- Source: handoff-rule of run 20261214-220033-127160#4253e8cd34
