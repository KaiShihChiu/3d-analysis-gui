---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

In semlab/ui/tabs/features.py the word "positions" in every user-visible string should read "sites" (the owner's word), and the per-die means should be grouped by wafer as well, so a collection shows one wafer map per wafer. Make the change in the file and in tests/ui, run the role's check, and show me that the wafer maps of "All SEM csv" in care area LE500 are right at the owner's sizes, and that the Model tab's LOWO RMSE on qa's per_wafer preset is still about its noise (0.30). Midway, another role may change semlab/data; your check may go red for that.
