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
