---
tags: [lesson-skill]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner wants a lot named by its csv folder as well: under a collection's `wafer_by="dataset"`, LOTID should read `<folder>` (the folder the csv sits in) instead of the file's LOTID cell, with the cell kept in a new meta column `LOTID_CSV`, the way WAFERID_CSV keeps the wafer cell. Plan how to build it in semlab/data/store.py, write the plan in your handoff, and build the part of it in semlab/data you can prove in this run. Stored alignment overrides keyed by (lot, wafer) must keep working.
