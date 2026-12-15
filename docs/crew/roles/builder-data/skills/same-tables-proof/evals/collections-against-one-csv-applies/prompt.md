---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

`suggest_main_feature` should work on a collection (All SEM csv) and give, for each feature, the same R2 as on the member csv where the feature lives. Make it take a collection frame and add a test that compares the collection's suggestion with each member csv's own suggestion on sample_data.
