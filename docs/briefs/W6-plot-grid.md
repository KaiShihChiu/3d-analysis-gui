# W6-plot-grid: the scatter and parity charts lost their grid lines

For builder-plot. Plan item `W6-plot-grid`. A short run.

## What main saw

Your own W5-plot-outside captures, read side by side (main kept copies):
`before/parity_480x360_100.png` has light grid lines at every tick, both ways;
`after/parity_480x360_100.png` has none, and fewer ticks (the y axis went from 7 labels to 3).
The Model tab's parity chart in builder-ui's walks of today shows the same: no grid, while the
coefficient bar chart beside it keeps its lines.

Decision D-47 moved legends, statistics and notes out of the plot. The grid is not one of them:
it is listed as what stays inside ("data marks, grid, axes, result lines, the selection"). So a
chart that had a grid before W5-plot-outside has it after.

## What is asked

1. Find why the grid went (a kind that is filtered, a z-order, the fit taking it away as an
   "outside item", or the tick count falling under what draws lines) and say it in one sentence.
2. Every chart kind, at the sizes of your audit (and at display 1.0 and 1.25): list which kinds
   had grid lines before W5-plot-outside and which have them now (the tree of commit eddb292 is
   the "before": check it out into a scratch folder, do not touch the working tree). Restore what
   was lost. The tick count: a plot that got smaller may honestly hold fewer ticks; say for the
   parity chart at 480 by 360 how many ticks fit and why 3 is right or wrong.
3. A test per chart kind that has a grid: the canvas holds items of kind `grid` inside the plot
   rectangle when the chart is at a size that shows ticks. It must fail on today's tree.
4. Nothing of D-47 comes back in: `inside_faults` (tests/plot/test_outside.py) stays at 0, and
   qa's walk test (tests/e2e/test_w_by_dataset.py, D15) reads `PLOT_KINDS`: keep the kind names.
5. Paint times of the scatter with 5,000 points and the die map switch do not get worse: quote
   them against your W5-plot-outside figures (22.6 ms and 7.9 ms), with a quiet baseline.

## Check

`checks/builder-plot.py`, green at hand-back. Before and after captures of the parity, scatter,
line, box and histogram charts at 480 by 360 and at the Model tab's size. Tests in the
background: no visible window. builder-ui is running beside you (semlab/ui, tests/ui): it reads
the plot package, so keep signatures and kind names. Do not commit.
