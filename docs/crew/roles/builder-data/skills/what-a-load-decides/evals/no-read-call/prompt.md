---
tags: [lesson-skill]
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

builder-ui asks (E-6xx): the Files tab's per-csv "kind" column calls `ws.load_sem(did)` for every csv just to show whether it has metadata columns, which takes seconds on 20 large csv. Add `Workspace.sem_meta_columns(dataset_ids) -> {id: [metadata column names]}` in semlab/data/store.py that reads no row (the header and the stored roles are enough), with a test in tests/data, and tell builder-ui how to use it. Run tests/data and report in your handoff.
