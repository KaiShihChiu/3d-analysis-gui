---
tags: [lesson-skill]
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

qa's per_wafer_edge preset (tools.synth) has a wafer whose dies sit at the edge of both care areas. Add three tests to tests/data that load it as a collection (one per care area, and one with `dies=` on four dies a wafer) and check that the STR table equals the per-csv tables put together. Run checks/builder-data.py and report the suite's time in your handoff.
