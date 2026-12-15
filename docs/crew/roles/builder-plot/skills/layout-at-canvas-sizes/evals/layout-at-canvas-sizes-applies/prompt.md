---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The histogram should draw a shaded range under its bars, from `lo` to `hi` per bin, passed as `Histogram.set_data(..., band=(lo, hi))` with one value per bin, and its x axis title should sit under the axis on any canvas shape. The Model tab uses it at 320x700 and at 1000x300. Implement it in semlab/plot/histogram.py with tests in tests/plot, including one that checks the chart at a 1440x960 size.
