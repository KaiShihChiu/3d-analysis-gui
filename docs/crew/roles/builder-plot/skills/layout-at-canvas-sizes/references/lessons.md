# Lessons behind lessons-builder-plot-layout-at-canvas-sizes

## L-67 — 2026-12-14 — [crew-builder-plot] A new cap test packed a 1440x960 chart into the class's with
- What: [crew-builder-plot] A new cap test packed a 1440x960 chart into the class's withdrawn root and got k 1.0, because the root had kept the 480x320 size of an earlier test's content => rule: give each sized chart in a test its own fresh withdrawn Toplevel, and assert `_size()` before measuring.
- Why: a withdrawn Tk window keeps the size of its first content, so `winfo_width` of a 1440x960 chart packed later into a root that once held a 480x320 one reported 480x320, and the cap test measured k 1.0 instead of 1.75 (run 20261214-230956-f5819f)
- How to apply: in tests/plot, build each sized chart in its own new Toplevel (or `tests/plot/_background.py` `background(win, "WxH")`), assert `chart._size()` equals the size asked for, then measure; destroy the Toplevel after the test
- Rule: Give each sized chart in a test its own fresh Toplevel and assert its _size() before measuring
- Source: handoff-rule of run 20261214-230956-f5819f#651c570643

## L-90 — 2026-12-15 — [crew-builder-plot] The x axis title was anchored to the canvas bottom (`h - 6k`
- What: [crew-builder-plot] The x axis title was anchored to the canvas bottom (`h - 6k`) and every test used a chart whose plot filled the canvas, so a square plot left it 250 px under its axis and only the walk's screenshot showed it => rule: place a text relative to the rectangle it labels, and test the placement at a tall and a wide canvas as well as the reference size.
- Why: a square plot leaves free space in a tall canvas; the parity x title stood 248 px under its axis at 640x760 and 404 px at 300x700. The wafer and die map widen their view (`fit_equal_aspect`), so their plot fills the canvas and every test passed there (run 20261215-011141-2c090d)
- How to apply: place axis titles from the plot rectangle (`semlab/plot/core.py` `square_rect`, `title_shift`, `_draw_axes(..., full=)`), not from `w` or `h`; tests/plot/test_band_titles.py checks the title's distance to its axis at five canvas sizes, tall and wide included
- Rule: Place a text from the rectangle it labels and the labels actually drawn there, and test it at a tall and a wide canvas as well as the reference
- Source: handoff-rule of run 20261215-011141-2c090d#4ef85c35e9

## L-91 — 2026-12-15 — [crew-builder-plot] The band took positions 0..n-1 while its series had x = 1..4
- What: [crew-builder-plot] The band took positions 0..n-1 while its series had x = 1..4; the gallery only used category positions, where both agree => rule: when a mark is drawn by index, test it with series that carry x not starting at 0.
- Why: the "Wafers needed" band was drawn at positions 0..3 under a line at x 1..4, so the band polygon began at 48 px instead of 159 px; the gallery's category charts have x = 0..n-1, where index and x agree, so nothing showed it (run 20261215-011141-2c090d)
- How to apply: take a mark's x from its series (`semlab/plot/line.py` `band_points(band, series)`), and give every test of an index-placed mark series with x = 1..n or uneven x, plus a NaN in x (tests/plot/test_band_titles.py)
- Rule: Test a mark drawn by index with series whose x does not start at 0
- Source: handoff-rule of run 20261215-011141-2c090d#62aba9b5fe

## L-117 — 2026-12-15 — [crew-builder-plot] The y title was placed from the first-guess tick labels, and
- What: [crew-builder-plot] The y title was placed from the first-guess tick labels, and the square plot then got wider labels ("20.0" against "20") => rule: measure labels on the rectangle they will be drawn beside, and place a title from the labels actually drawn.
- Why: the first layout guessed tick labels on the full rectangle; the square plot then drew other ticks ("20.0" against "20"), and the y title "Predicted" stood 5 px over its labels at 300x700 (run 20261215-023534-aa765d)
- How to apply: `semlab/plot/core.py` `_layout_rect` measures the y tick labels a second time on the rectangle they stand beside, and `_draw_axes` puts the y title 4 k left of the widest label drawn
- Rule: Place a text from the rectangle it labels and the labels actually drawn there, and test it at a tall and a wide canvas as well as the reference
- Source: handoff-rule of run 20261215-023534-aa765d#eb44c3ac7d

## L-227 — 2026-12-15 — [crew-builder-plot] My first left-out-title case used one long word at 640 px, w
- What: [crew-builder-plot] My first left-out-title case used one long word at 640 px, where it fitted, so `title` said "whole"; the cross-check against the canvas showed it at once => rule: a test of a fallback state builds the size where the fallback happens and asserts the state, not only that the query agrees with the canvas.
- Why: in W3-plot-drew (run 20261215-153858-af9018) the left-out-title case used one long word at 640 px, where it fitted, so `shown.title` said "whole" and the case tested nothing it was named for; the cross-check with the canvas caught it, and the case now resizes to 240 px first
- How to apply: in tests/plot/test_shown.py and any test of "Too small", a cut or left-out title, or what gives way, first build the size where the fallback happens, then assert the state itself (`c.shown.title == TITLE_LEFT_OUT`, `c.shown.what == SHOWN_TOO_SMALL`) as well as `agree(test, c, where)`
- Rule: A test of a fallback state builds the size where the fallback happens and asserts the state, not only that the query agrees with the canvas
- Source: handoff-rule of run 20261215-153858-af9018#f1245b4f65
