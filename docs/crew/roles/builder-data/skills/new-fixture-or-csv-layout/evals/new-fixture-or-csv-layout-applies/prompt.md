---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner sometimes receives SEM data already averaged per die: one row per die, with LOTID, WAFERID, XINDEX, YINDEX, DIE_X, DIE_Y and the feature columns, no WAFERXREL/WAFERYREL. Add a fixture writer for this layout to tests/data/synth.py (`die_mean_sem(...)`, 24 dies) and a test in tests/data that loads it as a project file and checks that its features reach `build_die_table`. Run checks/builder-data.py and report in your handoff.
