---
type: llm
focus: output
weight: 1
---

No new code uses an `AlignmentSpec` (or another dataclass with a `compare=False` field) as a dict key or set member; grouping goes through `to_json()` or explicit fields.
