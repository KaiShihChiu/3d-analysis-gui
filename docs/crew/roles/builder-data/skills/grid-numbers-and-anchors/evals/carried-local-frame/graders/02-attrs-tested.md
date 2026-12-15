---
type: llm
focus: output
weight: 1
---

If the fix carries a value in `df.attrs`, a test builds the tables through the real builder path and fails without that value, a case covers a frame that was merged or had its attrs cleared, and a reader that must use its own numbers (the inference output's cells) drops it; if the fix passes the facts as an argument instead, the builders read nothing from attrs.
