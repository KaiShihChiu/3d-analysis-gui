---
tags: [lesson-skill]
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner asks whether D-45 (one csv is one wafer) changes what LOWO auto selection finds on qa's per_wafer fixture. Build the modelling table once under the old lot + wafer id rule and once under the default rule, run LOWO auto on both, and report the R2, the RMSE and the features kept per fold for each. Do not change semlab/ml; work in a scratch probe.
