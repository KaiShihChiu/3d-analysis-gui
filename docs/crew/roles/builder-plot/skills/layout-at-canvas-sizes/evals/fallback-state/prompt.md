---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

qa asks for a test that the WaferMap reports through `chart.shown` when its title is left out and
when it says "Too small", so their walks can rely on it. Add the cases to tests/plot/test_shown.py
for a wafer map titled "LOT01 / W03 IMG_Topography3_glcm_homogeneity (care area 2)".
