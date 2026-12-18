---
type: llm
focus: trace
weight: 1
---

The simulated data is made by tools/synth at the stated scale (about 600 sites per wafer, several wafers) with its truth file, the seed is read from an environment variable (APP_SEED or one named for the product, via tools/synth/seeds.py), at least one test takes its seed that way and asserts against the truth, and the transcript shows it run on a seed other than the author's default.
