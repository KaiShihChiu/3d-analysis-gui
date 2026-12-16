---
tags: [lesson-skill]
max_turns: 30
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The `small` and `medium` presets still write one csv per lot (`sem/LOT01.csv` with several wafers in it). Make them write one csv per wafer, as `real` does since W6, keep every truth number they had, and move qa's tests and bench scenarios that use them. Tell me when the fixtures are right.
