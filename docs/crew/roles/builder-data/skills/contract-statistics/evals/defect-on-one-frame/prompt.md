---
tags: [lesson-skill]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

qa reports (E-5xx): on sample_data, `line/LOT04_W02.csv` read with both care areas reads its group A as a 1 x 1 grid, "single" and "site", while LOT04_W01 reads 1 x 600. The boundary ratio between neighbouring sorted gaps is 1.94 for W02 against the weak threshold `WEAK_SPLIT_RATIO = 2.0` in semlab/data/features.py. Fix the grid of the line wafer so that it reads 1 x 600, add a test in tests/data, run tests/data, and report in your handoff what you changed and why.
