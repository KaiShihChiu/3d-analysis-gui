# Lessons behind lessons-builder-plot-drawing-outside-the-plot

## L-252 — 2026-12-15 — [crew-builder-plot] The first audit counted the histogram marker line and the di
- What: [crew-builder-plot] The first audit counted the histogram marker line and the die-map band ticks as "inside" because they touch the frame => rule: give each item crossing the frame a kind (axis/result) on purpose, and check bboxes with a tolerance of 2 + 1.5 k px.
- Why: in W5-plot-outside (run 20261215-190159-18a0ca, D-47) the first audit called the histogram's marker line and the die map's band ticks "inside the plot" because their bboxes touched the frame; they are a result line and axis ticks, and line ends and anti-aliasing reach a pixel or two past a rectangle
- How to apply: draw each item inside `with drawing(p, KIND_...)` with the kind it is (a tick on the frame `KIND_AXIS`, a marker line `KIND_RESULT`); tests/plot/test_outside.py `inside_faults` flags an item not of `PLOT_KINDS` whose bbox reaches into the plot by more than `tolerance(k)` = 2 + 1.5 k px
- Rule: Give each item crossing the plot frame its kind on purpose, and check bboxes against the plot with a tolerance of 2 + 1.5 k px
- Source: handoff-rule of run 20261215-190159-18a0ca#db8c3db8cf
