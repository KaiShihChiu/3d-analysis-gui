---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

builder-ml has fixed D-38: auto selection's prune pass now repeats until a pass drops nothing. Make `tests/e2e/test_e_edge.py` `AutoPruneTest` prove that fix, so E25 fails on the old single pass as well as on `prune=False`, and report E22 to E26 to me in a table with what each line shows and who a failure goes to.
