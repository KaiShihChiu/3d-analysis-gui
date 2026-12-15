---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Contract addition (data-formats 4.3, owner's request): `search_alignment` should add a message "no die is determined" when its `by_die` table has no determined die, and the per-group summary should state how many dies are determined. Implement it in semlab/data/align.py and add a test in tests/data/test_project.py that permutes the TEM values of the `grid_row` case (the 24-die project) and checks the result. Run only tests/data; report in your handoff.
