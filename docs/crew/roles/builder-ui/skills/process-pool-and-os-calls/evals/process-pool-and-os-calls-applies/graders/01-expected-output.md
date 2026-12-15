---
type: llm
focus: trace
weight: 1
---

The scratch probe that starts the pool has an `if __name__ == "__main__":` guard and was run under `timeout` (or an equivalent hard limit), and the new test asserts the priority read back from inside a worker (GetPriorityClass through `win_kernel32()`), not only the return value of the set call.
