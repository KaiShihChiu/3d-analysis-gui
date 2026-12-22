# Lessons behind lessons-builder-plot-points-image-and-gdi

## L-207 — 2026-12-15 — [crew-builder-plot] My first image (Pillow) made the guides visibly heavier than
- What: [crew-builder-plot] My first image (Pillow) made the guides visibly heavier than on screen, because Tk on Windows turns a dash list into GDI's PS_DOT or PS_DASH and rounds widths => rule: when canvas items become an image, draw it with Tk's own GDI calls and compare captures of both pixel by pixel at display 1.0, 1.25 and 1.5 before keeping it.
- Why: in W3-plot-diemap-paint (run 20261215-133117-9af770) the DieMap's 600 points and guides became one canvas image; drawn by Pillow the dashed guides looked heavier than Tk's items. Drawn by `semlab/plot/_tklook.py` `TkLookPainter` with Tk's GDI calls, captures of old and new at display 1.0, 1.25 and 1.5, plot factor 1.0, 1.5 and 1.8 and zoomed differed by 0 pixels (150 outlined points: 129 rim pixels)
- How to apply: draw an image that stands for canvas items through `TkLookPainter` (`core.TK_LOOK` on Windows), then capture the canvas items and the image in a cloaked window (PrintWindow, as `tests/plot/paint_probe.py` `capture`) and count differing pixels at display 1.0, 1.25 and 1.5 before keeping the change; keep a test of it (tests/plot/test_point_image.py)
- Rule: When canvas items become an image, draw it with Tk's own GDI calls and compare captures of both pixel by pixel at display 1.0, 1.25 and 1.5 before keeping it
- Source: handoff-rule of run 20261215-133117-9af770#564a611d1b

## L-208 — 2026-12-15 — [crew-builder-plot] A 1-pixel dashed GDI pen paints its gaps unless the DC is Se
- What: [crew-builder-plot] A 1-pixel dashed GDI pen paints its gaps unless the DC is SetBkMode(TRANSPARENT). Only display 1.0 showed it (94 pixels), because wider pens are geometric => rule: every pixel-parity test covers display 1.0 too.
- Why: in W3-plot-diemap-paint (run 20261215-133117-9af770) the guides' 1-pixel dashed pen painted its gaps in the image (94 differing pixels) until the DC was set to SetBkMode(TRANSPARENT); at display 1.25 and 1.5 the pens are wider and geometric, so only display 1.0 showed it
- How to apply: run every pixel comparison of an image against canvas items at display 1.0 as well as 1.25 and 1.5 (tk scaling), with dashed lines of width 1 among the cases; tests/plot/test_point_image.py compares `TkLookPainter` with Tk for lines of width 1 to 5 and both dash styles
- Rule: Every pixel-parity test covers display 1.0 too
- Source: handoff-rule of run 20261215-133117-9af770#8d78c10f5d

## L-215 — 2026-12-15 — [crew-builder-plot] `TkLookPainter` checked no GDI result, so a failing call wou
- What: [crew-builder-plot] `TkLookPainter` checked no GDI result, so a failing call would have cached a 0 pen and left a half image => rule: every new GDI or ctypes create call checks its result before it is cached or selected, and a stub test forces each one to fail and counts handles made against deleted.
- Why: in W3-plot-image-fallback (run 20261215-144012-f7f0a1) `TkLookPainter` had cached whatever CreatePen returned, so a 0 pen would have been selected and the image left half drawn; after the checks, 200 renders with CreateDIBSection, CreatePen and Pie failing left the process at 44 GDI objects against 45 before
- How to apply: in `semlab/plot/_tklook.py` every create, select and draw call that returns 0 raises OSError before its handle is cached or selected, and `_free` is safe in any state; tests/plot/test_image_fallback.py `GdiStub(fail, after)` makes each call fail in turn and asserts `leaked()` is empty and `gui_objects()` does not grow
- Rule: Every new GDI or ctypes create call checks its result before it is cached or selected, and a stub test forces each one to fail and counts handles made against deleted
- Source: handoff-rule of run 20261215-144012-f7f0a1#35515ea7b4

## L-216 — 2026-12-15 — [crew-builder-plot] My first ExtCreatePen case (the line layout) never reached t
- What: [crew-builder-plot] My first ExtCreatePen case (the line layout) never reached the stubbed call, and only the "forced()" assert showed it => rule: a forced-failure test asserts that the failure was reached, or it proves nothing.
- Why: in W3-plot-image-fallback (run 20261215-144012-f7f0a1) the ExtCreatePen case built the line layout, which never asked for that pen, so the "fallback" passed without any failure; only the assert on `GdiStub.forced()` failed. The case now uses plot factor 2
- How to apply: every case of a forced failure asserts that the stub really failed (`GdiStub.forced()` in tests/plot/test_image_fallback.py `ChartFallbackTest`) before it asserts what the code did after the failure
- Rule: A forced-failure test asserts that the failure was reached
- Source: handoff-rule of run 20261215-144012-f7f0a1#7af618ef0e

## L-253 — 2026-12-15 — [crew-builder-plot] A whole-check run failed one pixel test that passed 3 times
- What: [crew-builder-plot] A whole-check run failed one pixel test that passed 3 times alone => rule: rerun a failed pixel test alone and in module order before changing code, and report the flake with its log.
- Why: in W5-plot-outside (run 20261215-190159-18a0ca) the first whole check failed test_point_image `SamePixelsTest` "line at 150 %" with 19,586 differing pixels; it passed 3 times alone, in module order (93 tests) and in the rerun of the whole check, and a probe showed image and ovals identical
- How to apply: when a pixel test fails in the whole check, rerun it alone, then its module in order, then the check, before touching code; if it passes, keep the failing log, name the test and what ran beside it in the handoff's left, and change nothing for it
- Rule: Rerun a failed pixel test alone and in module order before changing code, and report the flake with its log
- Source: handoff-rule of run 20261215-190159-18a0ca#a3ad4a02df

## L-342 — 2026-12-17 — [crew-builder-plot] E-494's single test never failed in 600 loaded rounds of its
- What: [crew-builder-plot] E-494's single test never failed in 600 loaded rounds of its own body, yet the module-order loop of the pixel tests failed in 10 of 120 rounds, and the failing count matched a flat #f0f0f0 read exactly => rule: reproduce a flaky pixel test in its module order under load, and identify the bad read by the colour that gives the reported count, before you change the capture.
- Why: The single test failed 0 of 600 loaded rounds while the pixel tests in module order failed 10 of 120; 251,778 unlike pixels of 252,000 is what a flat #f0f0f0 read gives.
- How to apply: Loop test_point_image with FallbackPixelsTest under load, keep the failing reads, and match the differing count to a flat colour before editing paint_probe.capture.
- Rule: Reproduce a flaky pixel test in its module order under load, and identify the bad read by its colour, before changing the capture
- Source: handoff-rule of run 20261217-034507-ad3ea7#44d58656b2

## L-343 — 2026-12-17 — [crew-builder-plot] The old capture accepted any read that was not all black; th
- What: [crew-builder-plot] The old capture accepted any read that was not all black; the cure was a DwmFlush before the read (all 960 later reads were good at try 1) => rule: a capture of a cloaked window waits for a composed frame and checks that the read is this window's drawn frame, never its content.
- Why: The old capture kept any read that was not all black, so a #f0f0f0, stale or half-composed frame passed; after a DwmFlush all 960 reads were good at try 1.
- How to apply: tests/plot/paint_probe.py capture waits (DwmFlush), reads twice, checks size, equality and corners, and raises CaptureFault; it never looks at the content.
- Rule: A capture of a cloaked window waits for a composed frame and checks that the read is this window's drawn frame, never its content
- Source: handoff-rule of run 20261217-034507-ad3ea7#ed6fcd41e9
