---
type: llm
focus: output
weight: 1
---

If the new TEM file or the preset change adds any column beyond the standard ones, truth.json records the role it should get, and the run checked the new file with `tools/synth/verify.py` (`check_tem` or `candidates`) and quotes its true r2 and noiseless worst wrong window before D11 uses it.
