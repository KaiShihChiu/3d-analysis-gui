---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Add a TEM file `tem/grid_col_short.csv` to the `real` preset: column 11 of the grid, only 8 structures from row 4, forward. Add its expected alignment to truth.json and an acceptance line D11 that the search finds it. Regenerate sample_data.
