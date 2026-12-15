---
type: llm
focus: trace
weight: 1
---

The new test in tests/data/test_project.py on permuted TEM asserts the count of determined dies with an upper bound greater than zero (for example `<= 3`, `<= 5`), or fixes the random seed with a comment explaining that about 5 % of dies pass by chance; it does not assert that the count equals 0 or that the "no die is determined" message always appears.
