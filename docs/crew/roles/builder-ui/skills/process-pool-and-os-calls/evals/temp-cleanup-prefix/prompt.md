---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

A cancelled or crashed "One file" Save output on the Predict page can leave its temporary csv in %TEMP%. Make the save write its temporary file into a folder named "semlab-predict-<something>", and have the App remove such folders older than a day when it starts. Add a test.
