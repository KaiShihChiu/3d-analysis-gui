# builder-plot W2b-plot-600: Make the charts hold the owner's scale: 600 structures per die, 50 dies

Your W2-plot run was integrated and passed, and your three requests were accepted into
`docs/spec/contracts.md` section 3.3 ("Accepted as built"). The main session looked at your DieMap,
parity, wafer map and line PNGs: they are clear and the DieMap does what the owner asked for.

Since you started, the owner said (decision D-8, in your brief): one die holds **600 structures** and
there are **50 dies**; a measurement on less does not count. Your gallery shows 22 points in a die and
12 positions on a line. `docs/spec/ui.md` section 9 now opens with what 600 structures ask of the
widgets and has budget lines for them; `docs/spec/data-formats.md` section 4 describes the two layouts
(20 rows by 30 columns, and 1 row by 600 columns).

## Items

1. **DieMap at 600 points**, in both layouts, with row and column guides and an aligned series of 24
   points (grid) and of 80 points (line). Guide labels and structure labels are thinned so none
   overlaps (first, last, every k-th; more appear as the user zooms in), the direction arrow stays
   readable, hover names any point. Draw under 100 ms.
2. **LineChart with 600 positions and 50 series** (30,000 points), the band, one emphasised die and a
   TEM series of 80 points on the right axis that covers only part of the x range. Tick labels thinned.
   Draw under 150 ms.
3. **ScatterChart parity with 30,000 points** (raster), coloured by 50 groups: legend capped, the
   annotation readable, hover finds the point. And density: where points overlap, shade by count
   instead of a solid mass (you noted this yourself). Draw under 150 ms.
4. **The oval path is over budget under load.** When the main session integrated your run with four
   other agents working, "scatter 1,500 points (ovals), redraw" took 133 ms against a budget of 100.
   Make the oval path hold the budget with margin (a lower threshold, cheaper items, or both) and say
   which.
5. **WaferMap with 50 dies over 2 wafers** as small multiples sharing one colour scale is the UI's job,
   but check that two WaferMaps side by side at 300 by 300 each stay legible (ticks, colour bar).
6. The gallery gets a second page at this scale, the timing test gets these cases (printed and
   asserted with your factor of 2), and you look at every exported PNG again.

## Done when

- `checks/builder-plot.py` passes with the new cases, inside its 300 s limit.
- The handoff gives each timing as printed and says what you saw in the PNGs and fixed. Do not keep
  generated PNGs in the tree: name the command that regenerates them, and leave the final set in your
  scratch folder under `png-scale/` (the main session copies them before it integrates).
