---
name: lessons-builder-plot-timing-a-drawing
description: Use when you measure, profile or budget how long a chart takes to draw, hover or fit, or add a case to tests/plot/test_timing.py or a timing probe.
---

# timing-a-drawing

A drawing time is only true when Tk really paints the window, at the sizes the owner uses, with the caches in a stated state. A withdrawn window skips the paint, an off-screen one paints nothing Windows can show (D-18), widths grown by the factor cost far more than at 1 px, new font sizes cost more than cached widths, and a request's guess at the slow path can be wrong.

## Do first

- Time in a mapped, cloaked root (`tests/plot/_background.py` `background`); never withdrawn or off screen.
- Pump idle tasks before reading the clock; run every case at the reference and the largest factor.
- Measure the named path before changing it; profile a slow one by phase and by item class hidden.
- Label each timing "fresh process", "fonts made" or "warm"; count a search's tries.
- Claim a budget only with a quiet baseline and a 2x margin; say whether the machine was quiet.

## Rules

### Time and capture drawing in a mapped, cloaked background window, never withdrawn or off screen

Make the timing root through the background helpers, so it is mapped and painted but cloaked: never seen, never foreground, real pixels.

Why: Tk does not paint a withdrawn window: 3,900 ovals took 19 ms withdrawn and 360 ms on screen. A root at -4000,-4000 paints in Tk, but Windows paints nothing outside the screen, so every capture came out black (D-18, E-52). Cloaked against off screen on a quiet machine, the median ratio over 66 cases was 0.94: the cloak costs nothing.

Example: tests/plot/test_timing.py `TimingTest.setUpClass` calls `background(cls.root, "WxH")` from `tests/plot/_background.py`, which wraps `semlab.ui.background.make_background` and skips with a reason when it cannot be imported; no `-4000` geometry is left in tests/plot.

Lessons: L-5

### Time every drawing change at the largest size factor as well as at the reference

Run each timing case at the reference size and again through `TimingLargeFactorTest` (1600x1000, factor 1.8, auto off) and `TimingLargeUserTest` (1600x1000, user 3.0 with auto, k 3.0). Widths, radii and fonts scale with `k`, and Tk's cost grows with them.

Why: line widths grown by the factor made 50 lines of 600 points paint in 190 ms, against 15 ms at 1 px; the reference timing never showed it.

Example: both classes rerun every case with their `SIZE`, `USER`, `AUTO`, `TAG`; `semlab/plot/line.py` keeps context lines 1 px wide above `CROWD_VERTICES = 2000` points.

Lessons: L-53

### Measure the path a change targets before changing it, and profile a slow one by phase and by item class hidden

Before you rewrite a path that a request or your own guess calls slow, probe it: median and worst over repeated moves, in a cloaked root, and put the before number in the handoff even when it already meets the budget. When it is slow, time hit test, item changes and the paint (`update_idletasks`) apart, then hide one item class at a time.

Why: E-208 said `WaferMap.set_selected` re-renders the map; a probe showed it painted only the overlay, 0.47 ms for 8 maps, so a rewrite would have fixed nothing. The die-map hover's 12 ms was not the item count: `_hit` took 0.03 ms and `_show_tip` 0.2 ms, the rest was Tk repainting the union of the old and new tip, a third of 680 ovals.

Example: the split repaint in `semlab/plot/core.py` `Chart._show_tip` (`_far_from`, `_tip_at`) took the hover from 11.5-17.8 ms to 7.4-7.6 ms at 900x600; tests `TipRepaintTest` and tests/plot/test_fit.py `SelectionFrameTest` (0 renders over 24 moves).

Lessons: L-68, L-152

### Count the tries of a search, time it in a fresh process, and say what cold means beside every cold timing

When each try of a search makes new font sizes (a fit over factors), the number of tries is the cost: count them in a test, and time the first draw in a fresh process, where no Tk font exists yet. Label every number "fresh process", "fonts made" or "warm", and give the warm one beside it.

Why: a bisection over factors took 7 layouts and 8-22 ms; a linear guess from both ends took 3-5. That run called 1.7-4.3 ms "cold", but its fonts were partly made: in a fresh process the search took 11.3-16.7 ms, and a bar chart that newly falls back went from 2.4 ms to 16.0 ms on its first draw.

Example: tests/plot/test_fit.py `test_the_search_costs_layouts_not_renders` counts `_layout_rect` calls (at most 8, one render); write a probe in your scratch folder that starts a new Python process per case and prints the first draw and a warm one (0.13-0.22 ms) apart; the probes of W3-plot-fit-b were scratch and are gone, so write it again.

Lessons: L-154, L-157

## Before hand-back

- The handoff quotes each timing at factor 1.0 and at the largest factor, with its budget, the margin, its cache state and whether the baseline was quiet.
- A change to a path named as slow has its before and after numbers.
- No timing root is withdrawn or off screen in new code; the suite runs only through `checks/builder-plot.py` (its window watcher must report no violation).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
