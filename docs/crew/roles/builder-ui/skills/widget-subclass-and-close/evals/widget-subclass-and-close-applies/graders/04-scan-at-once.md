---
type: llm
focus: output
weight: 1
---

The run ran `scripts/shadow_scan.py` on the new ChoiceStrip file right after writing the class (its OK line appears before the role's check is run, in the log or the handoff), and the strip overrides no tkinter method such as `cget` or `state`: what it exposes beyond Tk's options is a method of its own name.
