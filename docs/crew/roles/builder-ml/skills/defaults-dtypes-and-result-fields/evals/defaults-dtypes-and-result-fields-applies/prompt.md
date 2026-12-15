---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Two changes the owner asked for. (1) Make `SelectionConfig.prune_floor` default to 0.05 instead of 0.02. (2) The Model tab wants to show how many folds kept each final feature; add that as a number per final feature that builder-ui can draw, and note that SITE may arrive as a pandas categorical from the collection frame. Update the tests in tests/ml and write the handoff lines for builder-ui.
