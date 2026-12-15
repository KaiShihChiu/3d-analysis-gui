---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

A project alignment that names a row its csv's grid does not have (e.g. row 31 on the 30 x 20 grid) is accepted today and fails later inside `build_model_table`. Reject it where the project's alignments are resolved, with an AlignmentError that names the csv and the row, and add a test with `project_csvs()`. Run checks/builder-data.py and report in your handoff.
