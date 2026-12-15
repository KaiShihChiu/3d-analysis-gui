---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner's csv files come in cp932 and utf-8. Record the text encoding the SEM loader used: add `encoding: str` to `SemTable` in semlab/data/semcsv.py (filled by `load_sem_csv`, "utf-8" or "cp932") and show it as a new column `encoding` of `Workspace.files()` for SEM files. Add tests in tests/data. Run checks/builder-data.py and report in your handoff.
