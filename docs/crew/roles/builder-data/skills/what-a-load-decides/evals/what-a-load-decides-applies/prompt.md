---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner's new tool writes a column `FLAG` that is empty for the first 800 rows and then holds `YES` / `NO`, and another column `SHIFT` with values like `−0.4` (Unicode minus). The sniff already shows FLAG as a feature. Make `load_sem_csv` and `Workspace.load_sem` handle both, and keep the sniff fast: the scan reads hundreds of files.
