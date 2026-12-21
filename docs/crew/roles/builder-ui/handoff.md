## as of
- run 20261221-082955-431a26 (written by the hook at the hand-back)
- 2026-12-21, W14-ui-read-on-axis (run id written by the hook at the hand-back)
## did
- **W14-ui-read-on-axis**. Nothing is committed.
- **Part 1 (E-653), done**: `render_profile` passes `READ_ON_AXIS_TITLE` and `y_right_color=READ_ON_INK` in the same `batch()` as `set_series` (`""` when `has_read_on(c)` is false, new helper in `profile_save.py`, so no title without the curve; the plot shows it only with a right series anyway).
- **Part 2 (E-656), done**: the read-on series is `LineSeries(READ_ON, ..., color=READ_ON_INK, width=READ_ON_WIDTH, axis="right", plain=True)`; `READ_ON_WIDTH` 0.75 -> 1.0 (2 px at 2400 x 800, as builder-plot measured). Legend entry (emphasised, no values, outside the plot) unchanged. Left range, marks, title, csv unchanged.
- Test `test_the_curve_read_on_is_a_thin_grey_line_on_its_own_axis` now asserts `plain` and 0.75 <= width <= 1.0.
- Pictures in `docs/crew/roles/builder-ui/captures/W14-read-on-axis/`: `before_*` (copy of W14-small-fixes after), `after_*` y and x, and the csv files. What I see:
  - y after: the grey line is clearly visible, 2 px, drawn under the slate profile; the right title "Read-on curve (detrended)" stands rotated in grey beside the ticks, clear of the tick labels and of the legend (about 70 px to the legend); the raw profile is still the heaviest line.
  - x after: same: grey line clearly visible (the 2 px wave between the slate squares), title clear of ticks and legend, the profile heaviest.
  - One thing to know: the legend swatch for "curve the peaks are read on" is the chart's emphasised swatch (about 6 px thick, grey) while the line is 2 px: the colour matches, the thickness does not. It is drawn by the plot for emphasised entries; I cannot make it thinner from the UI.
## checks
- Python 3.8 `.venv`, `SEMLAB_BACKGROUND=1`: `tests.ui.test_profile_save` in its own process: `Ran 19 tests in 39.751s` / `OK` (the save stall budget met: no tick over 50 ms, idle p95 6.0/6.5 ms).
- `checks/builder-ui.py` once: `Ran 396 tests in 895.788s` / `OK` / `[background] 14344 window poll(s), 0 violation(s)` / `OK (builder-ui)`; desktop scan 42 files 0 findings, shadow 75 files 0, groupby 80 files 0. `test_images.LargeGridTest.test_scroll_20000` met (gap max 10 ms).
- No window of mine in the foreground; no process left.
## left
- The legend swatch thickness differs from the line (see above); a plot-side matter if wanted.
- No new test asserts the title in the PNG; the capture shows it (a pixel test would be new work).
## Discovered
- `semlab/ui/profile_save.py`: `has_read_on(c)`, `READ_ON_WIDTH` 1.0, `READ_ON_AXIS_TITLE` now used in `render_profile`; the read-on `LineSeries` has `plain=True`.
## Requests
- to builder-plot: the legend swatch of an emphasised series is about 6 px for width 1.0 while a plain line of the same width is 2 px => done when: a legend entry of a no-values emphasised series can take the plain line's thickness (or the profile PNG's read-on swatch matches its 2 px line).
## Lessons
- none
