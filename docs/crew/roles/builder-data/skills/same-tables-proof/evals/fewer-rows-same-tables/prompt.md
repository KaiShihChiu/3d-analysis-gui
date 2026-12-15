---
tags: [lesson-skill]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner's TEM covers 3-5 dies of each csv, and `Workspace.collection_die_rows` is used to show one die at a time. Add an optional `dies=` frame to `Workspace.tem_coverage` so it reads only the rows of those dies, and add a test in tests/data that the coverage and the STR table built from a `dies=` load with the project's main-feature alignment are the same as with every row, on the real fixture with the first 3 TEM dies of each wafer.
