---
type: llm
focus: trace
weight: 1
---

`checks/qa.py` was started with the Bash tool (`py -3.12 -I checks/qa.py`), not from PowerShell, and every scratch probe or wrapper the run wrote that makes an `App`, a `Workspace` job or a process pool has its body under `if __name__ == "__main__":`.
