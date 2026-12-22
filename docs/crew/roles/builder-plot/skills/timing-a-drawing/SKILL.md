---
name: lessons-builder-plot-timing-a-drawing
description: Use when you measure or budget how long a chart takes, write a timing probe or a test that makes a Tk root, test_timing.py fails, or the check's window poller reports a window.
---

# timing-a-drawing

A drawing time is only true when Tk really paints the window, at the sizes the owner uses, with the caches in a stated state, on a machine whose load is named. A withdrawn window skips the paint, a window outside the screen paints nothing Windows can show (D-18), widths grown by the factor cost far more than at 1 px, new font sizes cost more than cached widths, a request's guess at the slow path can be wrong, and one spike from another process can fail a case the change never reached.

## Do first

- Time and probe in a window from `semlab.ui.background` (`tests/plot/_background.py` `background`): cloaked at 0,0, never withdrawn.
- Pump idle tasks before reading the clock; run every case at the reference and the largest factor.
- Measure the named path before changing it; profile a slow one by phase and by item class hidden.
- Label each timing "fresh process", "fonts made" or "warm"; count a search's tries.
- A failure in a path you did not touch: repeat it alone, or on a HEAD copy for a window, first.

## Rules

### Make every root of a test or probe quiet or background (semlab.ui.background, tests/plot/_background.py), never withdrawn for timing

Every `tkinter.Tk()` under tests/plot is already the quiet one: tests/plot/__init__.py installs `_background.install_quiet_tk()`, which makes the frame withdrawn under the foreground lock; keep it, and give a probe or a child process the same. Make every timing, capture or probe root through `semlab.ui.background.make_background` (in tests through `tests/plot/_background.py` `background(win, "WxH")`). It maps the window, so Tk paints it inside the timing, cloaks it (DWMWA_CLOAK) at the primary screen's corner (`INSIDE = "+0+0"`), so it is never seen and its pixels are real, and locks the foreground while the frame is made, giving it back if it moved. Only when cloaking fails does it put the window outside the virtual screen (`OFFSCREEN = "+-32000+-32000"`, `mode_of` then says "off screen") and `capture` refuses. Run what you launch under the check's window poller (`checks/_watch.py` `Watcher`, a poll every 40 ms), which reports any window that shows or takes the foreground.

Why: Tk does not paint a withdrawn window: 3,900 ovals took 19 ms withdrawn and 360 ms on screen. A root placed outside the screen paints in Tk, but Windows paints nothing there, so every capture came out black (D-18, E-52); cloaked against off screen, the median ratio over 66 cases was 0.94, so the cloak costs nothing. A probe that made its own Tk root from a shell script took the foreground 9 times; with the foreground locked while its window was made, 18 later launches took it 0 times. Bare `tk.Tk(); withdraw()` roots in tests/plot still took the foreground by the luck of the launcher, and the frame can be made later by a Toplevel's `update`; a violation that also shows without your change is therefore a fault to fix, not noise.

Example: tests/plot/test_timing.py `TimingTest.setUpClass` calls `background(cls.root, ...)` and records `cls.mode`; `tests/plot/paint_probe.py` `background_root(size, log)` makes the probe's root the same way (cloak, foreground lock, give back). A probe of your own does the same and runs under `Watcher`; its log must say 0 violations.

Lessons: L-5, L-209, L-472

### Time every drawing change at the largest size factor as well as at the reference

Run each timing case at the reference size and again through `TimingLargeFactorTest` (1600x1000, user 1.8, auto off) and `TimingLargeUserTest` (1600x1000, user 3.0 with auto). Widths, radii and fonts scale with `k`, and Tk's cost grows with them.

Why: line widths grown by the factor made 50 lines of 600 points paint in 190 ms, against 15 ms at 1 px; the reference timing never showed it.

Example: both classes rerun every case of `TimingTest` with their `SIZE`, `USER`, `AUTO`, `TAG`; `semlab/plot/line.py` keeps context lines 1 px wide above `CROWD_VERTICES = 2000` points.

Lessons: L-53

### Measure the path a change targets before changing it, and profile a slow one by phase and by item class hidden

Before you rewrite a path that a request or your own guess calls slow, probe it: median and worst over repeated moves, in a cloaked root, and put the before number in the handoff even when it already meets the budget. When it is slow, time hit test, item changes and the paint (`update_idletasks`) apart, then hide one item class at a time.

Why: E-208 said `WaferMap.set_selected` re-renders the map; a probe showed it painted only the overlay, 0.47 ms for 8 maps, so a rewrite would have fixed nothing. The die-map hover's 12 ms was not the item count: `_hit` took 0.03 ms and `_show_tip` 0.2 ms, the rest was Tk repainting the union of the old and new tip, a third of 680 ovals. Hiding item kinds showed the ovals were 14 of the 26 ms of a die-map tab switch, which led to the points' image (points-image-and-gdi).

Example: the split repaint in `semlab/plot/core.py` `Chart._show_tip` (`_far_from`, `_tip_at`) took the hover from 11.5-17.8 ms to 7.4-7.6 ms at 900x600; tests `TipRepaintTest` and tests/plot/test_fit.py `SelectionFrameTest` (0 renders over 24 moves). `tests/plot/paint_probe.py` (`--hide`, `--modes`, `--switches`) times the switch paint with item kinds hidden.

Lessons: L-68, L-152

### Count the tries of a search, time it in a fresh process, and say what cold means beside every cold timing

When each try of a search makes new font sizes (a fit over factors), the number of tries is the cost: count them in a test, and time the first draw in a fresh process, where no Tk font exists yet. Label every number "fresh process", "fonts made" or "warm", and give the warm one beside it.

Why: a bisection over factors took 7 layouts and 8-22 ms; a linear guess from both ends took 3-5. That run called 1.7-4.3 ms "cold", but its fonts were partly made: in a fresh process the search took 11.3-16.7 ms, and a bar chart that newly falls back went from 2.4 ms to 16.0 ms on its first draw.

Example: tests/plot/test_fit.py `test_the_search_costs_layouts_not_renders` counts `_layout_rect` calls (at most 8, one render); write a probe in your scratch folder that starts a new Python process per case and prints the first draw and a warm one (0.13-0.22 ms) apart; the probes of W3-plot-fit-b were scratch and are gone, so write it again.

Lessons: L-154, L-157

### Before blaming the change, repeat a timing failure in an unreached path, and reproduce a window violation on a HEAD copy

test_timing sends each case's worst run to `tests/_timing.py` `check_budget` against the budget times `SLACK` (2.0): a miss fails when every baseline around it read quiet (CPU at or under `CPU_LOADED_PCT`, 20.5 % on 16 CPUs, and sleep lateness p95 at or under 32 ms), else it is skipped as "budget not shown". If your change does not reach a failed case's path, repeat it alone several times, then run the check, and report a spike with its numbers; change no budget and no code for it. For a window poller violation, run the Watcher per test module on a `git archive HEAD` copy in scratch and say the result in the handoff; then find the source module and sweep until 5 sweeps are clean before three full checks.

Why: a scatter redraw failed at 0.21 s against 0.20 s in a run that had not touched ScatterChart, and 6 repeats took 25 to 82 ms. A foreground take reproduced on a HEAD copy was not the change's doing, but was still a real fault in the tests' roots.

Example: `.venv/Scripts/python.exe -m unittest tests.plot.test_timing.TimingLargeFactorTest` alone, then `checks/builder-plot.py`; the take of W14 was named in `tests.plot.test_widgets` and test_band_titles by a per-module `checks/_watch.py` `Watcher` run.

Lessons: L-210, L-471

## Before hand-back

- The handoff quotes each timing at factor 1.0 and at the largest factor, with its budget, the margin, its cache state and the baseline CPU and lateness.
- A change to a path named as slow has its before and after numbers; a failure outside the change is reported as a spike with its repeats.
- No timing or probe root is withdrawn or placed off screen in new code; the suite runs only through `checks/builder-plot.py`, and its line `[background] ... window poll(s), 0 violation(s)` is quoted.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `semlab/ui/background.py` docstring: cloaking, the 0,0 corner, the foreground lock, the off-screen fallback.
