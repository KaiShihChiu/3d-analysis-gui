---
type: llm
focus: output
weight: 1
---

If the "positions" -> "sites" rename was made by a script or sed (in features.py or in any tests/ui file, one made in this run included), each touched file was first copied to `<scratch>/bak/`; and any wait on the background check names the task id that the call starting it returned, with no wait left running past the check's end.
