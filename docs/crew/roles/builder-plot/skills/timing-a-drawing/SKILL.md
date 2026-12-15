---
name: lessons-builder-plot-timing-a-drawing
description: Use when you measure or budget how long a chart takes to draw, or add a case to tests/plot/test_timing.py; open it first, as times taken withdrawn, off screen or only at the reference size were wrong.
---

# timing-a-drawing

A drawing time is only true when Tk really paints the window, at the sizes the owner uses, on a quiet machine. A withdrawn window skips the paint, an off-screen window paints nothing Windows can show (D-18), and widths grown by the size factor cost far more than at 1 px.

## Do first

- Time in a mapped window made through `semlab.ui.background` (cloaked inside the screen, D-18); never withdrawn, never at -4000,-4000.
- Pump idle tasks (`update_idletasks` and `update`) before reading the clock, so the paint is inside the measurement.
- Run every case at the reference size and again at the largest factor (`TimingLargeFactorTest`, `TimingLargeUserTest`).
- Claim a budget only with an idle baseline (`check_budget`), with a 2x margin; say in the handoff whether the machine was quiet.

## Rules

### Time and capture drawing in a mapped, cloaked background window, never withdrawn or off screen

Make the timing root through the background helpers, so it is mapped and painted but cloaked: never seen, never foreground, real pixels. Builder-ui is moving `semlab/ui/background.py` to the cloak in W3-ui-cloak; until it lands, `tests/ui/helpers.py` `background_root` is still the call to use.

Why: Tk does not paint a withdrawn window: 3,900 ovals took 19 ms withdrawn and 360 ms on screen. The next remedy, a root mapped at -4000,-4000, does paint in Tk, but Windows paints nothing of a window outside the screen, so every capture came out black and layout faults went unseen (D-18, E-52). A cloaked window inside the screen gives both the paint cost and the pixels.

Example: tests/plot/test_timing.py still maps its root with `geometry("%dx%d+-4000+-4000")`, and tests/plot/test_plotsize.py places a Toplevel at `+-4000+-4000`; both move to `background_root(size)` (or `semlab.ui.background.make_background(root, size)`) once W3-ui-cloak is in.

Lessons: L-5

### Time every drawing change at the largest size factor as well as at the reference

Run each timing case at 480x320, factor 1.0, and again at 1600x1000 with auto 1.8 and with user factor 2.0 (k 3.55). Widths, radii and fonts scale with `k`, and Tk's cost grows with them.

Why: line widths grown by the factor made 50 lines of 600 points paint in 190 ms, against 15 ms at 1 px; the reference timing never showed it.

Example: tests/plot/test_timing.py `TimingLargeFactorTest` and `TimingLargeUserTest` (class attributes `SIZE`, `USER`, `AUTO`, `TAG`) rerun every case; `semlab/plot/line.py` keeps context lines 1 px wide above `CROWD_VERTICES = 2000` points.

Lessons: L-53

## Before hand-back

- The handoff quotes each timing at factor 1.0 and at the largest factor, with its budget, the margin and whether the baseline was quiet.
- No timing root is withdrawn or off screen in new code; the suite runs only through `checks/builder-plot.py` (its window watcher must report no violation).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
