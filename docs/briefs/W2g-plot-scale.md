# builder-plot W2g-plot-scale: Make what a chart draws grow with the chart, and let the user set its size

Your W2e run was integrated and passed; what the contract had left open is accepted into
`docs/spec/contracts.md` section 3.3. The main session looked at the heat maps and the histogram.

The owner said (decision D-17, in your brief): "when the GUI is enlarged, the text, the dots and the
legends of a plot sometimes feel too small." Today every chart draws the same pixel sizes at any
size, so a maximised window gets more empty room and nothing easier to read.

Read first: `docs/spec/contracts.md` section 3.1, the block **The size of what is drawn**
(`REFERENCE_SIZE`, `SCALE_STEPS`, `set_plot_scale`, `get_plot_scale`, `set_auto_scale`,
`get_auto_scale`, `auto_factor`, `Chart.set_scale`, `Chart.effective_scale`);
`docs/spec/ui.md` section 2, **Plot size**; `docs/spec/acceptance.md` G8.

## Items

1. **One factor for everything that is not data geometry.** Fonts, marker radius, line and outline
   widths, legend swatches, tick lengths, the colour bar, rings and arrows, and the margins that hold
   them, in every chart: scatter, line, box, bar, heat map, histogram, wafer map, die map, image
   view (its overlays and scale bar, not the image). Your painters already carry a scale for the PNG
   export; the screen painter gets the same treatment. Find every literal pixel size in
   `semlab/plot` and say in the handoff how you made sure none is left.
2. **Auto, user and display factors** as the contract says: the square-root growth with the chart's
   size clamped to 1.0 to 1.8, the process-wide user factor, a chart's own override, and pixel sizes
   following the display's scaling as fonts do. Rounded to 0.05; a resize redraws for the factor only
   when the rounded value changes.
3. **Layout holds at every factor.** Margins from the scaled text; thinning from the scaled widths;
   legends wrap or cap by what fits; a marker never grows past half the typical distance between
   neighbours; rastered points grow too. Hit testing uses the scaled radius. `export_png` shows what
   the screen shows.
4. **Tests and timing.** Sizes measured from the items (font size, oval diameter) at 480 by 320 and
   at 1,440 by 960, auto on and off; the user factor at 0.8, 1.0, 1.5, 2.0 and 2.5; no text overlap
   and no text outside the canvas at factor 2.0 on the 600-point die map, the 30,000-point parity
   plot, the 72 by 40 heat map, the two wafer maps side by side and a 12-series line chart with its
   legend; the timing cases again at 1,600 by 1,000 with the factor 1.8 and with user factor 2.0,
   printed and asserted like the others.
5. **Gallery.** `python -m semlab.plot` gets the keys Ctrl+=, Ctrl+- and Ctrl+0 and Ctrl + mouse
   wheel so that the factor can be tried by hand, and `--export <dir> --scale 2.0 --size 1440x960`
   so that the PNGs can be made at a factor and size. Export every chart at (480x320, 1.0),
   (1440x960, auto) and (1440x960, user 2.0), look at all of them, and fix what you see. The small
   charts must look as they did.

## Not yours

The View menu, the shortcuts in the application and the "Interface size" of the widgets (builder-ui).
You give the functions it calls.

## Done when

- `checks/builder-plot.py` passes inside its 300 s limit.
- The handoff gives the timings as printed, says what the PNGs showed and what you fixed, and names
  the folder in your scratch folder where the final PNGs are.
