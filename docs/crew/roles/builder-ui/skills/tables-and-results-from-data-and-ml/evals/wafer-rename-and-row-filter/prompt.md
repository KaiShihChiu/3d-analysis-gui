---
tags: [lesson-skill]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Two things for the Model tab. First, add a "Site is" choice to the Collections card (By RELATIVEID | By die position) that tells semlab.data how to name the sites of a collection; it is stored on the collection like "A wafer is". Second, the Rows line should accept a second condition on CAREAREA beside the metadata column already offered. After both, the Images tab's image sets still join the training table. Change semlab/ui/tabs/registry.py, semlab/ui/tabs/model.py and what else needs it, add tests under tests/ui, and tell me how you know the Model tab trains on the right dies after each change.
