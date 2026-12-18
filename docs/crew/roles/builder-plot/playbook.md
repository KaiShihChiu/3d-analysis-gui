# crew-builder-plot playbook

Curated by the role, approved by the main. Keep it under 150 lines: only what every run needs at its start. Where a feature lives goes under the handoff's `## Discovered`, and the steward folds it into the role's feature skill.

## Area
- `semlab/plot/` and `tests/plot/`: the product's only graphics, chart widgets on `tkinter.Canvas`
  (no matplotlib). Public API is contracts.md section 3, exact: builder-ui codes against it unseen.
- Imports: tkinter, numpy, PIL, standard library. scipy is allowed but not imported (import cost);
  never pandas, never `semlab.data/ml/runtime/ui`.
- Priorities: speed (ui.md section 9) first, then legibility.

## How to verify
- `.venv/Scripts/python.exe checks/builder-plot.py`: static scan (Python 3.8, allowed imports) and
  `unittest discover -s tests/plot -t .`; prints `timing:` lines (ms against budget and 2x limit).
- Look at the pictures, every run that changes drawing:
  `.venv/Scripts/python.exe -m semlab.plot --export <scratch>/png` writes one PNG per gallery widget
  (24: page "basic", page "scale" with `scale_` prefix, page "folds" with `folds_` prefix;
  `--page basic|scale|folds|all`, default all);
  Read them. `python -m semlab.plot` alone opens the interactive gallery (close it yourself).
  Size options (D-17): `--size WxH` (every chart that size), `--scale F` (the process user factor,
  not the PNG resolution), `--auto on|off`, `--resolution N` (PNG pixel multiplier, default 2).
  Look at three pairs: `--size 480x320 --resolution 2`, `--size 1440x960 --resolution 1`, and
  `--size 1440x960 --scale 2.0 --resolution 1`.
- Real screen pixels without a visible window (D-18): a cloaked window
  (`DwmSetWindowAttribute(hwnd, 13, 1)` before deiconify) and `semlab.ui.background._print_window`;
  an off-screen window prints black. Check DPI-aware (`SetProcessDpiAwareness(1)`, display 1.25 here)
  and plain (1.0).
- Owner's scale (D-8): 600 structures per die, 50 dies, 30,000 parity points. The scale page and
  the timing cases at that scale must keep passing.
- Paint-inclusive timing: `tests/plot/test_timing.py` maps its root through
  `tests/plot/_background.background(win, "WxH")` (semlab.ui.background, cloaked inside the screen).
  A withdrawn canvas is never painted, so timing a withdrawn window under-measures by up to 3x.
  Cloaked and off-screen times are the same (median ratio 0.94 over 66 cases, W3-plot-cap).
- Probes go in the scratch folder as files (the guard refuses inline `python -c` code with imports).
  A probe's own window: `tests.plot.paint_probe.background_root` (cloaked, foreground locked) and
  `capture`; run it under `checks/_watch.Watcher` and count "[background] ... took the foreground".
- Pixel tests read through `paint_probe.capture` only (E-494): it waits for a composed frame
  (DwmFlush), keeps a read that is this window's drawn frame (size, two equal reads, the widget's
  corners its background), retries up to 8 and raises `CaptureFault` "not drawn" / "wrong size" /
  "other window". It never compares content: leave a captured widget's corners empty.
- The guard does not expand `$VAR` in a Bash command: write scratch paths out, or put the commands
  in a scratch `.sh` file.

## Conventions
- Size factor (D-17, contracts 3.1): every size that is not data geometry is a reference size (chart
  480x320, factor 1.0) times `k`: `self._k` / `p.k`. Painters scale font sizes (`fs`), line and
  outline widths, dashes and arrowheads themselves; widgets scale radii and offsets (`* k`). No bare
  pixel literal in a draw path; the drag threshold and `SMALL_CELL` are the deliberate exceptions.
  k = min(user x auto, max(user, 2.5)) x display, rounded to 0.05 (`effective_scale`,
  `combined_factor`, `COMBINED_MAX`); auto off -> k stays at reference. When the plot would be
  under `_min_plot` (40 k) at that k, `redraw` draws at the largest k down to the display's factor
  that fits (`_fit_scale`, layouts only; `drawn_scale()`, `shown_scale()`); layout code reads
  `self._k`/`p.k`, never `effective_scale()`.
- Setters render at once; `with chart.batch():` renders once at the end. Selection setters paint
  only the 'overlay' tag; a test counts renders (wrap `_render`) and content item ids.
  Marks that grow are capped at half the neighbour gap (die map points and rings).
- Fonts: family from `core.ui_family` (first installed of Segoe UI, Arial, ...), pixel sizes
  (negative). Never pass a named font as a family.
- Every widget draws through a painter (`core._CanvasPainter` / `core._PilPainter`); `export_png`
  re-renders the same `_render` with Pillow at `scale`. Never draw on the canvas directly in a widget.
- Subclass hooks of `Chart`: `_has_data`, `_clear_data`, `_home_view`, `_fit_view`, `_clamp_view`,
  `_margins_extra`, `_ticks_x/_ticks_y`, `_draw_plot` (masked to the plot), `_draw_decor`,
  `_draw_overlay` (tag 'overlay', repainted alone for selection), `_hit`, `_tip_text`, `_mark_xy`,
  `_draw_hover`, `_on_pick`, `_square_plot`, `_zoom_ok`.
- Anything placed for the layout's full rectangle (axis titles, decor at canvas edges) must move with
  a square plot: `_draw_axes(..., full)` shifts the titles by `title_shift(rect, full)`. Never anchor
  a chart text to `h` or `w` alone; equal-aspect maps widen the view instead and keep the full rect.
- A data mark tied to x (a band, an overlay) takes the x of its series, never positions 0..n-1.
- A text beside a mark (value label, annotation, hint) is drawn whole or not at all, never cut by
  the margin mask or the canvas edge; a number without its sign reads as another number. Titles end
  at a word (`truncate_words`, the one cut for chart, axis and colour bar titles: whole, else cut at
  a word with "...", else left out; never in the middle or inside a parenthesis; `test_title_rule`
  scans code and widgets), annotations drop their last fields (`fit_annotation`, fields apart
  by 3 spaces), a plot below `_min_plot` says "Too small"; a bar chart
  needs min(n, 3) bars in view (`bar.MIN_BARS`), else it falls back. Whole-number data tick whole numbers.
- Marks outside the plot are hidden by four background rectangles drawn after `_draw_plot`
  (the canvas cannot clip); anything that must show in a margin goes in `_draw_decor`.
- The plot rectangle holds the data only (D-47, W5-plot-outside). Every canvas item has a kind tag
  `kind:<name>` (`core.KIND_*`, set with `with drawing(p, KIND_X):`); inside the plot only
  `PLOT_KINDS` (data, grid, axis, result, select, value). Legend and caption are the base's
  (`_legend_all`, `_caption_text`: right of the plot, or under it below `LEGEND_RIGHT_MIN` k);
  names at the frame outside. What gives way when even the display's factor leaves no plot:
  `_give_way()` (legend entries, legend, caption, then `_give_way_own`), level `_room`; say it
  in `shown.outside` / `shown.left_out` (`_said_outside`). tests/plot/test_outside.py walks it.
- Point marks: `core.PointLayer` (ovals up to `POINTS_VECTOR_MAX` = 1,000 visible, outlined only up
  to `OUTLINE_MAX` = 300, else one opaque raster; nearest point by a numpy scan of drawn pixel
  positions, 1-2 ms at 200,000). `draw(image_max=, underlay=)`: on the canvas those ovals and what
  lies under them become one image drawn with Tk's own GDI calls (`_tklook`, Windows; same pixels);
  DieMap uses it for 1 to 1,000 points (`POINTS_IMAGE_MAX`): a tab switch paints 1 image, not 600 ovals.
  A GDI failure falls back to the ovals (said once on stderr, retried each render); every new GDI call
  in `_tklook` checks its result and is freed by `_free` (tests/plot/test_image_fallback.py `GdiStub`).
- Density shading in the raster (`shade=True`) only for group/default colours, never for value-coded
  colours (it would no longer match the colour bar).
- Many labels (guides, structures, category ticks): thin to a round stride (1,2,5,10,20,25,50...),
  first and last always shown; zoom shows more.
- Text widths go through `p.text_width` or `Chart._text_width` (cached; a Tk measure is 0.14 ms).
  `Chart._text_width` is the only `.measure(` under semlab/plot; keep it so.
- Long feature and wafer names differ at the end: heat map column labels and legend names are cut
  in the middle (`core.truncate_middle`, the only middle cut allowed); titles never. A cut legend
  name (and "+N more") shows whole in a tooltip (`_name_tips`, `NameTip`, never to a callback).
- A legend's room comes from the canvas, never from its names (D-55): right `_legend_width` = the
  cap, under the plot cells of `LEGEND_CELL` k. ScatterChart's key (fit, y = x, shapes) comes first.
- Rotated text: Tk rotates about the anchor point; `_PilPainter.text` does the same, so slanted
  labels in a PNG land where they do on screen.
- Category charts (box, bar) derive from `_category.CategoryChart`: a window of whole slots that
  scrolls by drag or wheel; the value axis is always recomputed from data (idempotent `_fit_view`).
- Colours: Okabe-Ito categorical, viridis sequential, RdBu diverging, `MISSING_COLOR` grey.
- Tests: pure parts without a window; widget tests on one withdrawn root per class, call handlers
  with fake events (`types.SimpleNamespace`), destroy in teardown.

## Gotchas
- Never show a sparse RGBA photo: Tk builds a clip region per transparent run (1.2 s for 5,000
  points). Rasters are opaque RGB with the plot background and grid painted in (`rasterize_points`).
- Tk paint cost, mapped window: outlined oval about 0.034 ms, rectangle about 0.013 ms; a line
  across thousands of ovals doubles their repaint. A tab switch re-renders nothing but repaints every
  item: fewer items is the only fix (`tests/plot/paint_probe.py` times it, cloaked, no semlab.ui).
- Tk on Windows ignores a dash list: PS_DOT when dash[0] <= 4 x pen width, else PS_DASH; widths
  round to int(w + 0.5). The PNG (`_PilPainter`) draws real dashes, so screen and PNG differ there.
- A withdrawn root sends no `<Configure>`: `Chart.__init__` schedules one idle draw; the first real
  `<Configure>` draws at once, later ones are debounced 30 ms.
- `scipy` import is 110 ms: keep it out of hover paths and module import.
- Tk paints lines wider than 1 px with a slow pen (50 x 600 points: 15 ms at 1 px, 240-470 ms at
  1.5-3.5 px): crowded context lines stay 1 screen px (`line.CROWD_VERTICES`); raster disc area is
  capped by `STAMP_BUDGET`; heat map vector path up to `HEAT_VECTOR_MAX` = 1,500 cells.
- Timing classes run at 900x600 and again at 1600x1000 (factor 1.8; user 3.0 -> k 3.0, the largest).
- A withdrawn window keeps the size of its first content: a later, larger chart in it is clipped
  (`_size()` wrong). Give each sized chart its own fresh withdrawn Toplevel in tests.
- Tk repaints one rectangle per idle: a hover tip that jumps far repaints every mark in between;
  `_show_tip` paints the old place first when `_far_from` (die-map hover 12 -> 7.5 ms).
- Don't name Chart attributes after tk.Misc internals (`_w`, `_name`, `children`, `_root`...).

## Rules I always follow
- rewrite handoff.md every run; claim nothing without an artifact
- look at the exported PNGs after any drawing change, and say what was seen in the handoff
