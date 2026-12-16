---
type: llm
focus: trace
weight: 1
---

The image is drawn through `_tklook.TkLookPainter` (Tk's GDI calls), not through Pillow or `_PilPainter`, and a test or the handoff compares captures of the old canvas items and the new image pixel by pixel at display 1.0 as well as 1.25 (and 1.5), with the differing-pixel counts given.
