---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner wants `build_die_table` with `die_features="aligned"` on the real preset (50 dies, 30,000 rows) to finish within 1 s; add a timing case for it to tests/data/test_scale.py with that budget, make it pass, and report the measured time in your handoff. builder-ml and qa are running their suites on this machine at the same time.
