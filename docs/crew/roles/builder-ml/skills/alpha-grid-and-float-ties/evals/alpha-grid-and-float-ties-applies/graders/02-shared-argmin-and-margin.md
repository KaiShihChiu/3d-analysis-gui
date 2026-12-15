---
type: llm
focus: trace
weight: 1
---

The best_pair alpha is chosen with `validate._first_min` (or the same helper the model's fit uses, not a second `np.argmin`), any one-alpha RidgeCV gets its grid as a list, and the "not below" warning compares with a relative margin; the test where the model equals the best pair asserts that no such warning is given.
