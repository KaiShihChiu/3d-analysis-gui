---
type: llm
focus: trace
weight: 1
---

The walk script checks each step's input before its capture (the collection label it picks is the one the app offers, the number of csv or wafers selected is the one written in shots.txt) and writes a step whose check fails as failed instead of capturing it; the handoff quotes no number from a failed step as a result.
