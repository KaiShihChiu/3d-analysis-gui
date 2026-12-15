---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The box chart should label each box with its feature name under the axis, bold, shortened to the box width when the names are long (image features like `IMG_Topography3_glcm_homogeneity` and `IMG_Topography3_glcm_contrast`), and use the system's default UI font. Its y axis title is the plotted feature's name, which can be one long word such as `GLR_FSW_L0_LINEWIDTH`; on a small chart at 250 % it must not run past the plot. Implement it in semlab/plot/box.py with tests in tests/plot.
