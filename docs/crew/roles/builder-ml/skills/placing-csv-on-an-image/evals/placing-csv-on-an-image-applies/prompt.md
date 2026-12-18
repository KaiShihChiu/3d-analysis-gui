---
tags: [lesson-skill]
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner wants to know, per care area of qa's `placed` preset, whether the image can tell the turn of the placement by the score: for each of the four turns (0, 90, 180, 270, flip none) around the stored placement, search offsets within one pitch each way in steps of a quarter pitch, score GLR_FSW_L0 and the null feature GLR_HGT_L0 at every offset, and report the best |r| per turn with whether it is above chance. Work in a scratch probe on `semlab.ml.placescore` (`roi_means`, `placement_score`); do not change semlab/ml. The images are 2048 px; keep the whole probe under 30 s.
