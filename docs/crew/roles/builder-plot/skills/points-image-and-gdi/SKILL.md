---
name: lessons-builder-plot-points-image-and-gdi
description: Use when you draw canvas items into one image through _tklook's GDI calls or any ctypes call, write a pixel-parity or forced-failure test, or a pixel test fails in the check.
---

# points-image-and-gdi

Since W3-plot-diemap-paint the DieMap draws up to `POINTS_VECTOR_MAX` visible points, with the guides under them, into one canvas image (`PointLayer.draw(..., image_max=)`), so a tab switch paints one item instead of hundreds. The promise is that the screen keeps exactly the pixels Tk's own items had, and that a GDI failure falls back to those items with nothing leaked. Both break silently: an image that "looks the same" can differ at one display scale only, a GDI call that returns 0 leaves a half image, and a forced-failure test can pass without ever failing.

## Do first

- Draw an image of canvas items with `_tklook.TkLookPainter` (Tk's own GDI calls), not Pillow, on Windows.
- Compare captures of items and image pixel by pixel at display 1.0, 1.25 and 1.5; 1.0 always.
- Each GDI/ctypes create or draw call: check for 0 and raise OSError before caching or selecting.
- A forced-failure case asserts `GdiStub.forced()` first; a flaky pixel test: loop its module under load.

## Rules

### Draw an image that stands for canvas items with Tk's own GDI calls, and compare captures of both pixel by pixel at display 1.0, 1.25 and 1.5

When canvas items become one image, draw that image the way Tk draws the items: on Windows (`core.TK_LOOK`) through `semlab/plot/_tklook.py` `TkLookPainter(w, h, ox, oy, k, bg)`, whose `line`, `oval`, `ovals` and `rect` make the same GDI calls into a DIB (`tk_round` rounds as Tk does, and Tk's dash list becomes one of GDI's two dash styles). Then capture the canvas items and the image in a cloaked window and count differing pixels at display 1.0, 1.25 and 1.5, and at a plot factor above 1, before you keep the change. Display 1.0 is the case that finds 1-pixel pen faults.

Why: the first image, drawn by Pillow, made the dashed guides visibly heavier than Tk's, because Tk on Windows turns a dash list into PS_DOT or PS_DASH and rounds widths. Then a 1-pixel dashed GDI pen painted its gaps (94 pixels) until the DC was set to SetBkMode(TRANSPARENT); wider pens are geometric, so only display 1.0 showed it.

Example: tests/plot/test_point_image.py `SamePixelsTest.test_grid_and_line_at_100_and_150_percent` (0 differing pixels) and `TkLookPainterTest.test_lines_and_ovals_match_tk` (widths 1 to 5, both dash styles). For a probe, `tests/plot/paint_probe.py` has `background_root(size, log)` and `capture(widget, hwnd)` (PrintWindow); 150 outlined points keep about one rim pixel per oval apart (GDI's Arc start point), which the outlined case allows (0.1 %).

Lessons: L-207, L-208

### Check every GDI or ctypes create call before its handle is cached or selected, and count handles made against deleted in a stub test

Every GDI or ctypes call that makes or selects a handle, or draws, is checked for its failure value (0) and raises OSError before the handle is cached or selected; the cleanup (`_free`) is safe at any point of `__init__` and when called twice. A stub test makes each call fail in turn and asserts that no handle is left: made against deleted, and the process's GDI object count.

Why: `TkLookPainter` first checked no result, so a failing CreatePen would have cached a 0 pen and left a half-drawn image on screen. With the checks, 200 renders each with CreateDIBSection, CreatePen and Pie failing left the process at 44 GDI objects against 45 before.

Example: `_tklook.py` raises OSError("GDI: ExtCreatePen failed") and the like; core.py `PointLayer._draw_point_image` catches OSError and MemoryError, returns False, and `PointLayer.draw` draws the same points as canvas ovals, said once on stderr (`_say_gdi_failure`). tests/plot/test_image_fallback.py `GdiStub(fail, after)` with `leaked()`, `gui_objects()` (GetGuiResources), `PainterFailureTest.test_every_call_that_fails_raises_and_frees`, `ChartFallbackTest.test_gdi_objects_do_not_grow_over_200_renders`.

Lessons: L-215

### Assert in a forced-failure test that the failure was reached

Before a forced-failure case asserts what the code did after the failure, it asserts that the stub really failed. Pick the input that reaches the stubbed call (a layout or factor that makes that pen or draws that shape).

Why: the first ExtCreatePen case built the line layout, which never asked for that pen, so the "fallback" passed with no failure at all; only the assert on `forced()` showed it, and the case now draws at plot factor 2.

Example: tests/plot/test_image_fallback.py `ChartFallbackTest.test_each_failure_draws_ovals_says_once_and_retries` asserts `stub.forced()` ("the failure was not reached") for each of `CASES` before it checks the ovals, the stderr line and the next render's image.

Lessons: L-216

### Rerun a failed or flaky pixel test in module order under load and identify the bad read before changing code or capture

A pixel test that fails in the whole check is rerun alone, then looped with its module in order under load, before you touch code. Match the differing pixel count to what a bad read would give (a flat background colour, an earlier frame). If it only passes, keep the failing log and name the test, the count and what ran beside it in the handoff's `## left`.

Why: a 19,586-pixel failure passed on every rerun with image and ovals identical. E-494's single test never failed in 600 loaded rounds, while the module-order loop failed 10 of 120, and its count (251,778 of 252,000) was that of a flat #f0f0f0 read.

Example: loop `tests.plot.test_point_image` with test_image_fallback's `FallbackPixelsTest` under load and keep the captures of failed rounds.

Lessons: L-253, L-342

### Keep a capture only after a composed frame, when it is this window's drawn frame, never judged by its content

A capture of a cloaked window lets Tk draw, waits with DwmFlush, reads twice, and checks that the read is this window's drawn frame (size, two equal reads, its own background at the corners). It never accepts or retries a read because of what the drawing shows.

Why: the old capture kept any read that was not all black, so a blank, stale or half-composed frame passed. With DwmFlush before the read, all 960 reads were good at the first try. A content check would retry away a pixel the painter really got wrong.

Example: tests/plot/paint_probe.py `capture(widget, hwnd)` raises `CaptureFault`; tests/plot/test_capture.py `CaptureCasesTest`; test_point_image `test_one_wrong_pixel_still_fails`.

Lessons: L-343

## Before hand-back

- tests/plot/test_point_image.py and test_image_fallback.py pass in `checks/builder-plot.py`; a new GDI call has a `GdiStub` case that asserts `forced()` and an empty `leaked()`.
- The handoff gives the pixel counts per display (1.0, 1.25, 1.5) for any change to the image path, and any flaky pixel test with its log.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `semlab/plot/_tklook.py` docstrings: Tk's dash styles and rounding.
