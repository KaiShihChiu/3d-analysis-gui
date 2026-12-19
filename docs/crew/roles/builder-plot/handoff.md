## as of
- run 20261219-110747-59499a (written by the hook at the hand-back)
- 2026-12-19
## did
- W13-plot-render-image (E-632), one part, done. Nothing is committed.
- `Chart.render_image(scale=2)` (semlab/plot/core.py) returns the Pillow RGB image; `export_png` now calls it and saves. Docstring: call on the Tk thread (reads widget size, view, data); the returned image is separate, so `image.save(path)` may run in any thread. Pinned in tests/plot/test_widgets.py (ContractTest signature; ExportTest `test_render_image_is_what_export_png_writes`: pixel-equal to the saved PNG at scale 1 and 2, saved from another thread).
- Marker kinds on `LineSeries` (semlab/plot/line.py), new fields: `marker` (None | "circle" | "square" | "cross" | "diamond", else ValueError), `marker_size=3.5` (half extent, reference px, times k), `filled=True` (False: outline only; a cross is always strokes), `line=True` (False: symbols only, a marker layer). A series with a marker counts as emphasised (drawn on top, listed in the legend). Symbols are drawn by new `_Painter.marks` (canvas and Pillow), at every finite point, and are hoverable (the hover tip names the series and the point). Legend swatch: a line piece with the symbol on it (symbol alone when `line=False`); entry is `(name, colour, dashed, "mark", (shape, size, filled, has_line))`, plain lines keep the 3-tuple.
- Timing, render_image alone, 2400 x 800 chart, 2000 points + 230 cross markers, scale 2 (4800 x 1600), cloaked window, warm, median of 5: 21.6 ms (runs 20.8 to 22.8). Same chart without the markers: 22.5 ms, so the 230 markers cost nothing measurable. Encoding that image with `save` took 199 ms. So the render does not fit "about 10 ms" but sits well under 50 ms. I did not profile it; the likely cost is Pillow drawing the 2000-point 2 px line at 2x and text, so `scale=1` would be the lever (about a quarter of the pixels), not measured.
- Looked at exported PNGs (Read): at scale 4, a small filled orange dot (size 3) inside a larger hollow blue ring (size 5.5) at the same place reads clearly as two marks; the dot is not hidden by the ring and the ring is not hidden by the dot. Squares, hollow diamonds with a line, and the legend swatches (line piece, filled dot, ring, square, line plus diamond) show the same symbols as the plot. The 2400 x 800 export with 230 crosses on a 2000-point curve is legible, crosses stand out on the blue line. (My look used about 0.4 px offset; the test pins the 0.7 px case by colour pixel counts at scale 1 and 2.)
- Calls for builder-ui: `Chart.render_image(scale: int = 2) -> PIL.Image.Image` (Tk thread); `LineSeries(name, y, x=None, color=None, width=1.0, emphasis=False, dashed=False, axis="left", keep_in_legend=False, marker=None, marker_size=3.5, filled=True, line=True)`. Example:
  - `img = chart.render_image(2)   # on the Tk thread; then hand img to the job thread: img.save(path, "PNG")`
  - `curve = LineSeries("profile", y, x=pos, emphasis=True, color="#0072b2")`
  - `a = LineSeries("peak top", y[i], x=pos[i], marker="circle", marker_size=3.0, line=False, color="#d55e00")`
  - `b = LineSeries("fit centre", y[i], x=pos[i] + dx, marker="circle", marker_size=5.5, filled=False, line=False, color="#009e73")`
  - `chart.set_series([curve, a, b])   # a small filled dot inside a larger ring stay both visible at 0.7 px apart`
## checks
- `.venv/Scripts/python.exe checks/builder-plot.py`: exit 0, `Ran 271 tests in 149.126s`, `OK`, `[background] 2395 window poll(s), 0 violation(s)`, `OK (builder-plot)`, text scan OK. New: tests/plot/test_markers.py (5 tests) and the two in test_widgets.py.
## left
- Marker hit-test and tip use the existing line-chart hover (nearest point within 8 px); no marker-specific tip text.
- Not looked at: the markers on the real app's chart (only the gallery-free probe charts); the legend under the plot on a narrow canvas with a marker entry is not specifically tested. The gallery has no marker example. contracts.md 3.x needs `render_image` and the new LineSeries fields (the main's).
## Discovered
- semlab/plot/core.py: `Chart.render_image`, `_Painter.marks`, `SYMBOLS`, `_draw_swatch` kind "mark" (entry field 5 = spec).
- semlab/plot/line.py: `LineSeries.marker/marker_size/filled/line`, `LineChart._entry`, series dict keys "marker", "msize", "filled", "line"; `_draw_plot` draws marks through `p.marks`.
- tests/plot/test_markers.py `MarkerTest` (`count(img, hex, box)` counts exact-colour pixels).
## Requests
- none
## Lessons
- none
