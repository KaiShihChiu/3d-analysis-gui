# builder-plot W2-plot: Build semlab.plot: fast chart widgets on tkinter.Canvas

Read, in this order: `docs/requirements.md`, `docs/spec/contracts.md` section 3 (your whole public
API), `docs/spec/ui.md` sections 1, 4, 5, 6 and 9 (where each chart is used, and the latency budgets).
There is no matplotlib: these widgets are the product's entire graphics. `builder-ui` is writing calls
to them right now. If a signature cannot work, keep the call shape and write the difference under
`## Requests` as `- to main: ... => done when: ...`.

## What matters most

Two things, in this order. Speed: 5,000 points drawn in under 100 ms, 200,000 points (as a raster)
in under 150 ms, a hover answered in under 30 ms, a resize redraw debounced. Then legibility: the owner
asked for a high quality, user-friendly GUI, and a chart is judged at a glance. Sensible ticks, labels
that never overlap, a legend that does not cover the data, colours that a colour-blind reader can tell
apart, one clear emphasis per chart.

The position diagram (`DieMap`) is the chart the owner asked for by name: it shows a feature's physical
positions in a die, the rows and columns they fall into, and the aligned points labelled with their TEM
structure names and an arrow for the direction. Make it the best of the set.

## Rules of the area

- `semlab/plot/` imports tkinter, numpy, scipy and PIL only: no pandas, and nothing of `semlab.data`,
  `semlab.ml`, `semlab.runtime` or `semlab.ui`.
- A widget keeps its data and redraws from it; it never calls back into the application to fetch.
  All its public methods are called on the Tk thread and must return within the budgets.
- Past 4,000 marks, draw into one Pillow image with numpy and show that image, and still find the
  nearest mark for hover and select.
- Python 3.8 and the pinned packages; run with `.venv/Scripts/python.exe`.
- Tests are `unittest` under `tests/plot/` (a package: add `__init__.py`). They create a real `tk.Tk()`,
  call `update()`, and withdraw the window. Test the pure parts (ticks, palettes, layout arithmetic,
  box statistics, nearest-point lookup) without a window.

## Items

1. `palette.py`, `ticks.py`: the functions of contracts 3.2.
2. `core.py`: `Chart` with margins, axes, title, labels, the empty, message and busy states, zoom, pan,
   reset, hover tooltip, select, debounced resize, and `export_png` through a Pillow rendering of the
   same marks.
3. `scatter.py`: `ScatterChart` with groups and legend, the fit line, the identity line with equal
   ranges, the annotation, the raster path above 4,000 points, `set_selected`.
4. `line.py`: `LineChart` with `LineSeries`, categories, the band, emphasis, the right-hand axis.
5. `box.py`, `bar.py`: `BoxChart`, `BarChart` (horizontal and vertical, negative values, the secondary
   marker, scrolling when there are more bars than fit).
6. `wafermap.py`: `WaferMap` with `set_dies` (colour bar, marks, selection, arrow keys) and
   `set_points`.
7. `diemap.py`: `DieMap` with row and column guides and `set_alignment`.
8. `imageview.py`: `ImageView` that resamples only the visible part.
9. `semlab/plot/__init__.py` re-exports the public names of contracts section 3, and
   `python -m semlab.plot` opens a gallery window showing every widget with generated data, which is
   how you and the main session look at the result.

## Done when

- `checks/builder-plot.py` passes (static scan and `tests/plot`).
- A timing test draws 5,000 and 200,000 scatter points, a 60-die wafer map and a 300-series line chart
  on a 900 by 600 canvas and prints the milliseconds for each; it asserts the budgets of `ui.md`
  section 9 with a factor of 2 of slack.
- `export_png` of each widget writes a file whose pixels are not all one colour (a test), and you have
  looked at those PNGs yourself and say in the handoff what you saw and fixed.
- Your playbook says how to verify the area, and your handoff lists every place where you could not
  follow the contract.
