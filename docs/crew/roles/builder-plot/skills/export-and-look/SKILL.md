---
name: lessons-builder-plot-export-and-look
description: "Use when you change anything that draws, which is nearly every run: export the gallery at both pages and sizes and look at the pixels before hand-back."
---

# export-and-look

Tests of a chart check numbers: tick lists, item counts, extents. One-tick axes, hidden bands, colliding labels, olive value colours, rings chained into a band, misplaced rotated text and a serif fallback font all passed them and showed only in a picture.

## Do first

- `python -m semlab.plot --export <scratch>/png`, again with `--scale 2.0 --size 1440x960`; never without `--export` (D-18).
- Read every PNG, small page included; the handoff says what each showed.
- New painter path: compare PNG and canvas positions; fonts, colours, layout: ask for real-app captures.

## Rules

### Export the gallery after any drawing change and look at every PNG

Export all pages with `.venv/Scripts/python.exe -m semlab.plot --export <scratch>/<run>/png` (withdrawn root, Pillow export; no window shows) and open each PNG with Read before hand-back; a picture you did not open counts as not looked at. Never run `python -m semlab.plot` without `--export`: that opens the interactive gallery on the owner's screen (D-18). Never clear the folder: new runs write beside old ones. Contact sheets of the PNGs are fine, as long as each chart in them is read.

Why: the first gallery showed one-tick axes, a hidden band and overlapping labels while every test passed; later the olive value colours (L-23) and the chained rings (L-54) were also found only in PNGs.

Example: `semlab/plot/gallery.py` `main` with `--export DIR` calls `export_all(widgets, folder, scale, prefix)` per page (`PAGES = ("basic", "scale", "folds")`, prefixes `scale_`, `folds_`); the W2e handoff lists what each of its 24 PNGs showed.

Lessons: L-6

### Look at the small page too after tuning for scale, and at the largest factor too after tuning the reference

A rule tuned for 600 guides or 30,000 points also runs on the 8-column die map; a layout tuned at 480x320 also runs at factor 2.0. Export and look at both ends every time.

Why: thinning labels for 600 guides also thinned the 8 column labels of the small die map, and it was the page the owner reads.

Example: `export_all` of the `basic` page (small die map) beside `build_scale` (`scale_grid_layout`, `scale_line_layout`); `--scale 2.0 --size 1440x960` for the largest factor; tests/plot/test_plotsize.py checks text overlap at 2.0, and tests/plot keep one small-layout case per scale rule.

Lessons: L-24

### When a painter feature is first used for real, compare the PNG geometry with the canvas

The screen painter (Tk canvas) and the export painter (`_PilPainter`) are two implementations; a feature first exercised by a new chart may differ between them while each looks plausible alone. Compare positions, not only looks.

Why: the PNG placed 45-degree heat-map labels by their rotated bounding box while Tk rotates about the anchor, so the export and the screen disagreed.

Example: `semlab/plot/core.py` `_PilPainter.text` now rotates about the anchor point. In Tk 8.6 `canvas.bbox` of rotated text is the rotated box, so overlap tests of slanted labels by bbox report false overlaps; test their spacing.

Lessons: L-36

### Read a faint or thin mark's pixels before calling it gone or changing its width

When a mark seems missing, too thin or too light in a picture, read the saved image at that place (colour and pixel width), or count the canvas items of its kind, before you report it or edit a width rule.

Why: the parity was reported to have lost its grid while the capture held 3 lines at (235,235,235), invisible when scaled down. A "hairline" export line was suspected of rounding, but the width was right: a non-emphasised series is drawn blended 55 % toward the background.

Example: tests/plot/test_grid.py `canvas_grid(c)` counts grid lines; a context line that must keep its exact colour is `LineSeries(plain=True)` in semlab/plot/line.py.

Lessons: L-283, L-470

### Look at the charts inside the real application on sample_data, not only the gallery

The gallery uses demo data and the export painter. The real application uses the screen painter, the App's fonts and `sample_data/`. Ask the main (or builder-ui's walk, which captures windows cloaked at the screen's 0,0 corner with real pixels under D-18, watched by the check's window poller) for captures of the tabs your change reaches, and read them.

Why: chart text in the real application fell back to a serif face (L-52) and a one-value map drew a colour bar with the single tick "1"; neither was visible in the gallery PNGs, whose Pillow painter loads Segoe UI itself. The main found both only by looking at the application.

Example: builder-ui's walk on `sample_data/` at 1280x775 and at the owner's 2048x1152 (125 %) captures the Features and Alignment tabs; check the font, the colour bars, the labels at the frame and the legends and captions outside the plot (D-47) in those captures.

## Before hand-back

- The handoff names every PNG looked at (gallery pages at factor 1.0 and 2.0) and what was seen in each.
- `python -I docs/crew/roles/builder-plot/skills/chart-text-and-labels/scripts/text_scan.py --repo .` prints OK.
- Nothing opened a visible window: the gallery export runs withdrawn; captures of the application come from cloaked windows.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
