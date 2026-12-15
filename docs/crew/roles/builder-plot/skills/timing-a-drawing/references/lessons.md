# Lessons behind lessons-builder-plot-timing-a-drawing

## L-5 — 2026-12-14 — [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,90
- What: [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,900 ovals were 19 ms withdrawn and 360 ms on screen => rule: time drawing with the window mapped (off screen at -4000,-4000 in tests), never withdrawn.
- Why: Tk does not paint a withdrawn window, so its draw time leaves out the cost the user sees (19 ms vs 360 ms). The off-screen remedy (E-13) was later found wrong for pixels: Windows paints only what lies on a screen, so captures of an off-screen window are black (E-52, D-18); a cloaked window inside the screen is painted, captured with real pixels, and never seen
- How to apply: timing and capture tests in tests/plot make their root through `semlab.ui.background` (tests/ui/helpers.py `background_root`, cloaked inside the screen after W3-ui-cloak) and pump idle tasks before reading the clock; never `withdraw()` the measured window and never place it at -4000,-4000 (amended 2026-12-14 for D-18, E-70)
- Rule: Time and capture drawing in a mapped, cloaked background window inside the screen (semlab.ui.background), never withdrawn and never off screen
- Source: handoff-rule of run 20261214-204514-881727#ece09aba17

## L-53 — 2026-12-14 — [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines pa
- What: [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines paint in 190 ms (15 ms at 1 px) => rule: time every drawing change at the largest factor as well as at the reference.
- Why: Tk's cost of a wide polyline grows with its width; 50 lines of 600 points painted in 15 ms at 1 px and 190 ms with widths grown by the factor, which a timing at the reference size never shows
- How to apply: tests/plot/test_timing.py runs every case again in `TimingLargeFactorTest` (1600x1000, auto 1.8) and `TimingLargeUserTest` (user 2.0); crowded context lines stay 1 px above `semlab/plot/line.py` `CROWD_VERTICES`
- Rule: Time every drawing change at the largest size factor as well as at the reference size
- Source: handoff-rule of run 20261214-220033-127160#00d3f63988
