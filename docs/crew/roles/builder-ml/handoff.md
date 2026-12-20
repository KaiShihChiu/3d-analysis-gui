## as of
- run 20261220-215430-b3083a (written by the hook at the hand-back)
- 2026-12-20 (run id written by the hook at the hand-back)
## did
- **W14-ml-read-curve**: `semlab.ml.read_curve(profile, direction="y", polarity=None, smooth_px=None, x_pitch=None)` in `semlab/ml/fswlines.py`, exported from `semlab.ml` (`__init__` import and `__all__`). It returns the curve the peaks are found on, as a float64 array of the profile's length, turned so that peaks are maxima (dark: negated). y = `line_peaks`' own curve (linear detrend, slow trend out, Gaussian of `smooth_px` or 1/30 pitch); x = `profile_peaks`' curve (linear detrend, Gaussian of a fifth of the pitch, given or found). NaN array where the proposal finds no peaks to read. No existing code changed, so what the refinement finds is the same.
- What the others are (in the docstring): the x centre is the extent's middle at EDGE_LEVEL on a lighter smoothing; the level-3 refinement (`fswrefine`) matches each line's own strip and reports the line's top, not a maximum of any pooled profile.
- Test `tests/ml/test_readcurve.py` (5 tests, 12 s) on test_fswlines' fsw fixture (seed 7, 6 sites).
- Tolerance: y 0.5 px (the parabola's bound; measured worst 0.50) over 48 profiles (bright/dark x smoothing None, 0, 1, 3 px); heights equal the curve's values to 1e-9. x 1.5 px allowed, measured worst 1.03 px (0.93 with the pitch given by hand), the extent middle of a skewed bump. Only seed 7 was run.
## checks
- `.venv/Scripts/python.exe -B -m unittest tests.ml.test_readcurve`: `Ran 5 tests in 11.543s`, `OK`. Prints `[read curve y]`, `[read curve x]`, `[read curve timing]` (y 0.25 ms, x 0.17 ms per 2000 samples, budget 20 ms, met).
- `.venv/Scripts/python.exe checks/builder-ml.py`: `Ran 353 tests in 661.776s`, `OK (skipped=6)`, `OK (builder-ml)`, loop linalg scan OK, groupby scan OK. 661 s of the 780 s limit on a loaded machine (the module adds about 12 s): near it.
- Not run: the lesson skill scripts other than the check's own; no real SEM image.
## left
- The x curve is read on the x projection of the ROI as `x_gaps` gives it; a caller pooling x another way gets that curve of what it passes.
- Seeds other than 7 for the x tolerance not run.
## Discovered
- `semlab/ml/fswlines.py` `read_curve` (after `line_peaks`); `tests/ml/test_readcurve.py` (borrows `tests.ml.test_fswlines.wafers()`, so it runs the fixture chain once per process if it runs first).
## Requests
- to builder-ui: call `semlab.ml.read_curve(profile, "y", polarity, smooth_px)` for the y profile (the same `polarity_y` and `smooth_px` the job used, the pooled profile of `y_profile` or `column_offsets`) and `read_curve(profile, "x", polarity_x, None, x_pitch)` for the x profile; it returns a float64 numpy array of len(profile), peaks as maxima (dark profiles negated, so the values are not the raw grey levels' scale: a trend-free curve around 0), NaN everywhere when no peaks can be read (draw nothing then, leave the csv column empty); MlError for a bad direction, polarity or smoothing outside 0 to 6; cost about 0.25 ms (y) and 0.17 ms (x) for 2000 samples => done when: the csv column `read_on` and the grey line hold this curve against the same positions as `raw`
## Lessons
- none
