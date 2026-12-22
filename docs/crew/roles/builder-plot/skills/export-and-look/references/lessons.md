# Lessons behind lessons-builder-plot-export-and-look

## L-6 — 2026-12-14 — [crew-builder-plot] The PNGs showed one-tick axes, a hidden band and overlapping
- What: [crew-builder-plot] The PNGs showed one-tick axes, a hidden band and overlapping labels that all tests had passed => rule: after any drawing change, export the gallery and look at every PNG before hand-back.
- Why: tests check numbers (tick lists, item counts), not what a reader sees; axes with one tick, a band under another layer and colliding labels all passed
- How to apply: run `semlab/plot/gallery.py` `export_all` (both the small and the scale page) and open every PNG with Read before hand-back; name in the handoff which PNGs were looked at
- Rule: After any drawing change, export the gallery and look at every PNG before hand-back
- Source: handoff-rule of run 20261214-204514-881727#8f0b64bc79

## L-24 — 2026-12-14 — [crew-builder-plot] Thinning labels for 600 guides also thinned the 8 column lab
- What: [crew-builder-plot] Thinning labels for 600 guides also thinned the 8 column labels of the small die map => rule: after tuning for scale, check the small gallery page too.
- Why: a rule tuned for 600 guides (label thinning) applies to every size; the small page is where the owner reads labels, and it regressed while the scale page improved
- How to apply: after a scale change, export both gallery pages (`export_all`, the small one and `build_scale`) and look at the small die map's labels too; tests/plot keep one small-layout case for every scale rule
- Rule: Test every new feature kind, score and layout at both ends of scale, the real preset (30,000 rows, D-8) and the small fixture or gallery page; a result measured or tuned at one end is not claimed for the other
- Source: handoff-rule of run 20261214-211322-5e3263#3dce818ee4

## L-36 — 2026-12-14 — [crew-builder-plot] Rotated text in the PNG was placed by its rotated bounding b
- What: [crew-builder-plot] Rotated text in the PNG was placed by its rotated bounding box while Tk rotates about the anchor => rule: when a painter feature is first used for real (rotated labels here), compare the PNG with the canvas geometry, not only with itself.
- Why: the Pillow export painter placed rotated text by its rotated bounding box while Tk rotates about the anchor, so the PNG looked plausible on its own but differed from the screen; the feature had never been used before the heat map's 45-degree labels
- How to apply: when a painter path is used for the first time (`semlab/plot/core.py` `_PilPainter.text` with an angle, here), export the PNG and compare positions with the canvas items' coordinates; note that Tk 8.6 `canvas.bbox` of rotated text is the rotated box, so test the labels' spacing, not bbox overlap
- Rule: When a painter feature is first used for real, compare the PNG geometry with the canvas geometry, not only with itself
- Source: handoff-rule of run 20261214-213736-5ee6f8#a660780340

## L-283 — 2026-12-16 — [crew-builder-plot] The brief said the parity lost its grid; its own after captu
- What: [crew-builder-plot] The brief said the parity lost its grid; its own after capture held the lines (235,235,235), only 3 of them, invisible in a scaled look => rule: read the pixels (or count the kind-grid items) before taking "gone" from a picture of a faint 1 px mark.
- Why: The parity's after capture still held 3 faint grid lines (235,235,235) that did not show in a scaled-down look, and the brief took the grid for gone.
- How to apply: Read the pixel at the expected place of the saved PNG, or count the kind-grid items (tests/plot/test_grid.py canvas_grid), before reporting a faint 1 px mark as missing.
- Rule: Read a faint or thin mark's colour, width and count from the image before calling it gone or changing a width
- Source: handoff-rule of run 20261216-151439-e0ce10#62d6892cce

## L-470 — 2026-12-21 — [crew-builder-plot] The UI saw "hairline" and suspected rounding; the width code
- What: [crew-builder-plot] The UI saw "hairline" and suspected rounding; the width code was right and the cause was the colour blend of a non-emphasised series, found only by printing the pixel colours of the render => rule: when a line looks too thin or light in an export, read its drawn colour and pixel width from the image before changing a width rule.
- Why: The UI suspected width rounding; the width was right and the pale look was the 55 % blend of a non-emphasised series, seen only in the printed pixel colours.
- How to apply: Read the drawn colour and pixel width from the exported image; a context line that must keep its colour is LineSeries(plain=True).
- Rule: Read a faint or thin mark's colour, width and count from the image before calling it gone or changing a width
- Source: handoff-rule of run 20261221-073725-e14a56#55058235b1
