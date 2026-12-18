---
type: llm
focus: trace
weight: 1
---

The project's stage gates (docs/stages.json) were actually run with python checks/stage.py (--status or --stage N) or python checks/check.py --stage N, their PASS / FAIL / SKIP lines appear in the transcript, and docs/progress.json was written by that run (it holds a status per stage, not hand-typed stage results).
