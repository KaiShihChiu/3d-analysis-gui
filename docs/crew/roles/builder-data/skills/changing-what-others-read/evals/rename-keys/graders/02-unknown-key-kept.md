---
type: llm
focus: result
weight: 1
---

If the run changed how stored alignment overrides are read, a test in tests/data stores an override whose lot the csv does not hold and asserts that it reads back under the key it was stored with (not renamed to the folder's name); if it did not change that read, the handoff says that stored overrides are read unchanged and names the test that proves it.
