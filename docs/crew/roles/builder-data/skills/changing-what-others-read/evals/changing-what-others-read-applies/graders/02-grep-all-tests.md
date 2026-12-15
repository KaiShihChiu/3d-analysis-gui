---
type: llm
focus: trace
weight: 1
---

Before its first run of checks/builder-data.py, the run searched the whole tests/ folder (a Grep whose path is tests/ or the repository, not only tests/data) for the `files()` columns or for `SemTable(` constructions, and the handoff names what that search found.
