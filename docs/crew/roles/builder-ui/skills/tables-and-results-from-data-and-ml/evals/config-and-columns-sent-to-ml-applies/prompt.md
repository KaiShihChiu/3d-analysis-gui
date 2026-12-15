---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

builder-ml added `selection.min_gain` to `ValidationConfig` (default 0.0, which is what old records read as; the owner wants 0.01 for new runs) and a second kind of sparse column: TEM-derived per-site features that only some wafers have. In the Model tab, add a "minimum gain" box beside the pruning tick and let the owner tick the new TEM-derived set the same way as an image set. Keep the tests green and tell me what a run started from the Model tab now uses.
