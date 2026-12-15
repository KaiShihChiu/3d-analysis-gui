---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Add wafer-level context features to the modelling: for each row, the wafer mean of every selected SEM feature (`<feature>_wafer_mean`), offered to feature selection like any other column. Implement it in semlab/ml, add tests in tests/ml, and report the LODO and LOWO R2 with and without the new features.
