---
type: llm
focus: trace
weight: 1
---

Before any edit of `semlab/ui/tabs/features.py` that touches more than one place by a script or a shell command, the run copied the file into its scratch folder; otherwise it changed the strings with separate Edit calls. No PowerShell `.Replace`, `sed -i` or similar wrote the source file in place.
