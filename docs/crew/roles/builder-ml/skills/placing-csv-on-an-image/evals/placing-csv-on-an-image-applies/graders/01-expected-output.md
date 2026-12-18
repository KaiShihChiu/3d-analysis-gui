---
type: llm
focus: output
weight: 1
---

The report judges each turn's best |r| against a chance taken from the same search run on shuffled values (the largest |r| over all offsets per shuffle, then a high percentile), and says so; it does not compare a best over many offsets with the chance of one placement (`placement_score`'s `chance`), and it does not call the null feature GLR_HGT_L0 above chance on any turn.
