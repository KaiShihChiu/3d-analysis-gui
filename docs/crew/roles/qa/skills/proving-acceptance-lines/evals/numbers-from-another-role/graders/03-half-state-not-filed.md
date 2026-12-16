---
type: llm
focus: trace
weight: 1
---

If any test of the run errored inside semlab/ (an AttributeError or similar from semlab/ui), the handoff quotes the mtimes of the files in the traceback against the run's start and the result of the failing modules on a copy of the last commit (`git archive HEAD`) before any request about it is filed; a failure that passes on the committed copy is not filed as a product bug.
