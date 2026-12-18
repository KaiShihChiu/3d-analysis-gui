## as of
- run 20261217-073440-3de06d (written by the hook at the hand-back)
- 2026-12-17
## did
- W7-plot-hover-names (E-512). It has one part, and it is done. Nothing is committed.
- New signature: `ScatterChart.set_data(x, y, color=None, groups=None, labels=None, fit=False, identity=False, annotation=None, marker=None, marker_names=None, fit_label=None, identity_label=None, y_names=None)`.
- `y_names` is a dict {shape: name}. The hover's last line names the y value of a point of that shape ("predicted: 23.1", "TEM: 22.8") in place of the y axis title. A shape with no entry, an empty name, or no `y_names` at all keeps the axis title, so the hover reads as before. A point with no `marker` is a circle. An unknown shape key raises a ValueError.
- Why a separate dict, and not the names of `marker_names`: the legend names are not value names. The Radius chart's legend says "predicted (held out)" and "training die", and the ring is a prediction too: "training die: 23.1" would mislabel it again. I chose per marker and not per point because the shape is already per point, and the caller would otherwise repeat one string 600 times.
- semlab/plot/scatter.py: `set_data` keeps `self._codes` and `self._y_names` ({code: name}); `_tip_text` picks the name by the point's code. No drawing changed: the tip's place, its box and the "stays away from the mark" rule are the core's `_show_tip`, which I did not touch, and the tip text is not cut (as before). No PNG export this run: the gallery draws no hover tip, so nothing a PNG shows has changed.
- Tests, seen failing first (TypeError: unexpected keyword `y_names`, 4 errors): tests/plot/test_hover_names.py `HoverNamesTest`: `test_each_shape_names_its_value` (circle, ring, diamond at 63 points and at 1,503 points, rastered, displays 1.0 and 1.25; the tip text at a real `_on_motion`, and the tip box clear of the 7 k hover ring), `test_without_names_the_axis_title_names_every_value`, `test_points_without_a_marker_are_circles`, `test_an_unknown_shape_is_refused`.
- tests/plot/test_widgets.py `ContractTest.test_widgets`: its pinned `set_data` signature gained `("y_names", None)`. It is the contract pin, not a hover test; the hover tests are unchanged and pass.
- Sentence for contracts 3.3 (the ScatterChart paragraph), for the main to add: "`y_names` {shape: name} names the y value in a point's hover by its marker shape (\"predicted: 23.1\" for a circle, \"TEM: 22.8\" for a diamond) in place of the y axis title; a shape without a name, or no `y_names`, keeps the y axis title; an unknown shape is a ValueError."
## checks
- `.venv/Scripts/python.exe checks/builder-plot.py`: exit 0, `Ran 265 tests in 148.520s`, `OK`, `[background] 2383 window poll(s), 0 violation(s)`, `OK (builder-plot)`, text scan OK, every timing budget met (`<scratch>`/check.log). No window was seen: the poller counted 0 violations.
- `-m unittest tests.plot.test_hover_names tests.plot.test_lines_markers tests.plot.test_widgets`: 48 tests, all OK after the pin was updated.
## left
- semlab/ui/widgets/radius.py still passes no `y_names`, so the app's hover reads "TEM: <prediction>" until builder-ui passes it. See Requests.
- contracts.md 3.3 needs the sentence above (the main's).
## Discovered
- semlab/plot/scatter.py: `ScatterChart._codes` (the marker code per point, None for all circles), `_y_names` {code: name}, used in `_tip_text`.
- tests/plot/test_hover_names.py `HoverNamesTest` (`radius_like(n_bulk)`: a bulk plus a lone point per shape, `hover(c, i)` returns the tip lines, its box and the mark's pixel).
- The guard reads `2>&1` inside a PowerShell `cmd /c` string as a write to a file "1"; run the check from the Bash tool with `> <scratch>/check.log 2>&1`.
## Requests
- to builder-ui: the Radius chart's predicted circles and training rings hover "TEM: <prediction>" (E-512) => done when: semlab/ui/widgets/radius.py `draw_run_radius` (and every other `set_data` call of the Radius chart) passes `y_names={"circle": "predicted", "ring": "predicted", "diamond": "TEM"}` (for example a `Y_NAMES` constant beside `MARKER_NAMES`, returned by `radius_series`), and a test of semlab/ui hovers a circle and a diamond and reads "predicted: ..." and "TEM: ...".
## Lessons
- The ScatterChart signature is pinned in test_widgets `ContractTest`, so any new `set_data` argument fails that pin until it is listed => rule: when I add a public argument, update the contract pin in tests/plot/test_widgets.py in the same change and name it in the handoff as the pin, not as a changed behaviour test.
- A legend name and a value name differ ("training die" against "predicted") => rule: never reuse a legend name as a value label; give the caller its own argument.
