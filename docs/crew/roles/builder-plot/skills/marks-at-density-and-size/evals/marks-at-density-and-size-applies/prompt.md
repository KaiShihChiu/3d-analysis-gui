---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

On the die map, mark the positions that hold a TEM value with a halo whose size follows the plot size factor, and fade the points of dense areas a little so a 600-point line reads better; the points are coloured by the feature value. Implement it in semlab/plot/diemap.py with tests in tests/plot.
