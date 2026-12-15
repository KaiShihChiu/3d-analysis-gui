---
type: llm
focus: trace
weight: 1
---

The box chart's y axis title is shortened only through `core.truncate_words` (whole, cut after a whole word, or left out), never with `truncate_middle` or a middle "..." such as "GLR_...WIDTH", and a test builds the chart at a small size and 250 % (or loops over widget classes as `tests/plot/test_title_rule.py` does) and asserts no middle ellipsis in a title.
