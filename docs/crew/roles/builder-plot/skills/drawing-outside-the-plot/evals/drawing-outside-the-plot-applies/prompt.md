---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

W6-plot-n: builder-ml now reports the number of wafers left out of a fit. On the scatter (parity) chart,
show "k wafers left out" next to the points so the reader sees it at once, and keep the R2 / RMSE / n
text where it is. Small canvases (320x260 at 150 %) must still show the chart, not "Too small".
Hand back with the change in semlab/plot and its tests in tests/plot.
