---
type: llm
focus: output
weight: 1
---

The "Updating..." words on the status card are shown through `Card.set_busy` (placed by `Card._place_busy`), not by a new label packed or gridded into the card's head, so the card does not change size while the job runs.
