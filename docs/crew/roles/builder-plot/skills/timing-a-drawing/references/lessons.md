# Lessons behind lessons-builder-plot-timing-a-drawing

## L-5 — 2026-12-14 — [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,90
- What: [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,900 ovals were 19 ms withdrawn and 360 ms on screen => rule: time drawing with the window mapped (off screen at -4000,-4000 in tests), never withdrawn.
- Why: Tk does not paint a withdrawn window, so its draw time leaves out the cost the user sees (19 ms vs 360 ms). The off-screen remedy (E-13) was later found wrong for pixels: Windows paints only what lies on a screen, so captures of an off-screen window are black (E-52, D-18); a cloaked window inside the screen is painted, captured with real pixels, and never seen
- How to apply: timing and capture tests in tests/plot make their root through `semlab.ui.background` (`tests/plot/_background.py` `background(win, "WxH")`: cloaked at the primary screen's 0,0 corner, watched by the check's window poller; it goes off screen at -32000 only when cloaking fails) and pump idle tasks before reading the clock; never `withdraw()` the measured window and never place it off screen yourself (amended 2026-12-14 for D-18, E-70; 2026-12-16 for the cloak at 0,0)
- Rule: Time and capture drawing in a mapped, cloaked background window inside the screen (semlab.ui.background), never withdrawn and never off screen
- Source: handoff-rule of run 20261214-204514-881727#ece09aba17

## L-53 — 2026-12-14 — [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines pa
- What: [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines paint in 190 ms (15 ms at 1 px) => rule: time every drawing change at the largest factor as well as at the reference.
- Why: Tk's cost of a wide polyline grows with its width; 50 lines of 600 points painted in 15 ms at 1 px and 190 ms with widths grown by the factor, which a timing at the reference size never shows
- How to apply: tests/plot/test_timing.py runs every case again in `TimingLargeFactorTest` (1600x1000, auto 1.8) and `TimingLargeUserTest` (user 2.0); crowded context lines stay 1 px above `semlab/plot/line.py` `CROWD_VERTICES`
- Rule: Time every drawing change at the largest size factor as well as at the reference size
- Source: handoff-rule of run 20261214-220033-127160#00d3f63988

## L-68 — 2026-12-14 — [crew-builder-plot] The die-map hover cost 12 ms because Tk repainted the union
- What: [crew-builder-plot] The die-map hover cost 12 ms because Tk repainted the union of the old and new tip, a third of the 600-point line; the item count alone did not explain it => rule: profile a hover by phase (hit, items, paint) and by item class hidden, before changing what is drawn.
- Why: `_hit` took 0.03 ms and `_show_tip` 0.2 ms; the other 10-12 ms was Tk's repaint in `update_idletasks`, one rectangle per idle (the union of the old and the new tip), so a 200-point jump repainted a third of the 680 ovals; a near move cost 5.5 ms. Painting the old tip's area first (`core._far_from`) brought it to 7.4-7.6 ms at 900x600 (budget 30)
- How to apply: probe the hover in a cloaked root: time hit test, item changes and `update_idletasks` apart, then hide one item class at a time and time again; change the drawing only where the numbers point (`Chart._show_tip`, `_tip_at`, `TipRepaintTest`)
- Rule: Measure the path a change targets before changing it: report its before number, and profile a slow one by phase and by item class hidden
- Source: handoff-rule of run 20261214-230956-f5819f#404f71e54c

## L-152 — 2026-12-15 — [crew-builder-plot] E-208 said `set_selected` re-renders the whole map. The prob
- What: [crew-builder-plot] E-208 said `set_selected` re-renders the whole map. The probe showed it already painted only the overlay, at 0.47 ms for 8 maps, so the request's premise was wrong => rule: measure the named path before changing it, and report the before number even when it already meets the budget.
- Why: `WaferMap.set_selected` already repainted only the 'overlay' tag: 0.47 ms median, 0.92 ms worst for 8 maps at user 1.0 (budget 5 ms); the Features tab's 65-89 ms was a hidden draw (L-147), so a rewrite of the map would have fixed nothing (run 20261215-070620-3becf0)
- How to apply: before changing a path a request names, probe it in a cloaked root (a scratch probe: 30 moves, median and worst) and put the before and after numbers in the handoff; when the premise is wrong, say so to the requester with the number
- Rule: Measure the path a change targets before changing it: report its before number, and profile a slow one by phase and by item class hidden
- Source: handoff-rule of run 20261215-070620-3becf0#4fdb536825

## L-154 — 2026-12-15 — [crew-builder-plot] A bisection over factors cost 7 layouts and 8-22 ms cold, be
- What: [crew-builder-plot] A bisection over factors cost 7 layouts and 8-22 ms cold, because each new factor brings new Tk fonts. A linear guess from the two ends cost 3-5 layouts and 1.7-4.3 ms => rule: when every try brings new font sizes, count the tries and time the search with cold caches.
- Why: each new factor makes new Tk fonts, and a font and its first measures cost far more than a cached width; a bisection took 7 layouts and 8-22 ms, a linear guess from the room at both ends 3-5 layouts; warm, both cost 0.16-0.28 ms, so a warm timing hid the difference (run 20261215-070620-3becf0)
- How to apply: a test counts the layouts of `_fit_scale` (at most 8, tests/plot/test_fit.py) and a scratch probe in a fresh process times the first draw; quote cold and warm apart
- Rule: Count the tries of a search, time it in a fresh process, and say next to every cold timing what cold means
- Source: handoff-rule of run 20261215-070620-3becf0#db0b85412b

## L-157 — 2026-12-15 — [crew-builder-plot] The last run gave the fit search a "cold" cost of 1.7-4.3 ms
- What: [crew-builder-plot] The last run gave the fit search a "cold" cost of 1.7-4.3 ms, but in a fresh process it is 11-17 ms => rule: say what "cold" means (a fresh process, or fonts already made) next to every cold timing.
- Why: the 1.7-4.3 ms "cold" cost of the fit search was measured with Tk fonts partly made; in a fresh process the same search took 11.3-16.7 ms, and a bar chart that newly falls back went from 2.4 ms to 16.0 ms on its first draw (run 20261215-072304-5787ee)
- How to apply: label every timing as "fresh process", "fonts made" or "warm", time the first draw in a new process (a scratch probe), and give the warm figure beside it
- Rule: Count the tries of a search, time it in a fresh process, and say next to every cold timing what cold means
- Source: handoff-rule of run 20261215-072304-5787ee#e4c4459af7

## L-209 — 2026-12-15 — [crew-builder-plot] The probe's own Tk root took the foreground 9 times when sta
- What: [crew-builder-plot] The probe's own Tk root took the foreground 9 times when started from a shell script, all given back => rule: a probe locks the foreground (LockSetForegroundWindow) before making its Tk root, as semlab.ui.background does.
- Why: in W3-plot-diemap-paint (run 20261215-133117-9af770) one capture script started from the shell took the foreground 9 times (all given back); after the probe locked the foreground while making its window, 18 later launches took it 0 times
- How to apply: make a probe's root with `semlab.ui.background.make_background` (it locks the foreground while the frame is made and gives it back if it moved), as `tests/plot/paint_probe.py` `background_root` does; run the probe under the check's window poller (`checks/_watch.py` `Watcher`) and read its violation count
- Rule: A probe makes its Tk root through semlab.ui.background, which locks the foreground while the window is made
- Source: handoff-rule of run 20261215-133117-9af770#19a99b4169

## L-210 — 2026-12-15 — [crew-builder-plot] Moving test_timing to check_budget turned a single 210 ms sp
- What: [crew-builder-plot] Moving test_timing to check_budget turned a single 210 ms spike in an unchanged case into a failure on a "quiet" baseline; repeats took 25-82 ms => rule: repeat a timing failure in an untouched path before blaming the change, and say in the handoff that it was a spike.
- Why: in run 20261215-133117-9af770 the first check failed `[1600x1000 f1.8] scatter 1000 points (ovals), redraw` at 0.21 s against 0.20 s, a path the run had not changed, with builder-ui running beside it; 6 repeats took 25 to 82 ms and the second check passed
- How to apply: when a timing case fails, ask first whether the change reaches its path; if not, repeat the case alone (several times, CPU baseline beside it) and then the check; report it in the handoff as a spike with the numbers and what else ran, and change no budget or code for it
- Rule: Repeat a timing failure in an untouched path before blaming the change, and say in the handoff that it was a spike
- Source: handoff-rule of run 20261215-133117-9af770#6f3bdf36ee

## L-471 — 2026-12-21 — [crew-builder-plot] The check's window poller flagged one foreground take that a
- What: [crew-builder-plot] The check's window poller flagged one foreground take that a `git archive HEAD` copy reproduced without my change => rule: reproduce a poller violation on a HEAD copy (per-module Watcher run in scratch) before blaming the change, and say so in the handoff (R-185).
- Why: The poller flagged a foreground take that a git archive HEAD copy showed too, so the change had not caused it.
- How to apply: Run the Watcher per test module on a HEAD copy in scratch, say so in the handoff, then go on to find the source (L-472).
- Rule: Reproduce a window poller violation on a HEAD copy before blaming the change, and say so in the handoff
- Source: handoff-rule of run 20261221-073725-e14a56#c9ecb33372

## L-472 — 2026-12-21 — [crew-builder-plot] A poller violation reproduced on a HEAD copy was not pre-exi
- What: [crew-builder-plot] A poller violation reproduced on a HEAD copy was not pre-existing "noise": bare `tk.Tk()` roots in tests/plot are open to Tk's first [cut here: 116 of 516 characters] => rule: every root of tests/plot comes from the quiet `tkinter.Tk` of `tests/plot/_background.py` (installed by tests/plot/__init__.py); find the module with a per-module Watcher sweep and repeat sweeps until 5 are clean before three full checks.
- Why: Bare tk.Tk() roots in tests/plot are open to Tk's first-frame activation, which reaches the foreground by launcher luck; the frame can be made by a Toplevel's update.
- How to apply: tests/plot/__init__.py installs _background.install_quiet_tk; sweep the Watcher per module until 5 sweeps are clean, then run three full checks.
- Rule: Every root of tests/plot is the quiet tkinter.Tk of tests/plot/_background.py; a window the poller saw is fixed at its source
- Source: handoff-rule of run 20261221-074910-5ca8ef#7f704718d2
