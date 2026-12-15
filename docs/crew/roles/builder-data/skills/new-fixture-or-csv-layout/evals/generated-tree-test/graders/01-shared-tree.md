---
type: llm
focus: result
weight: 1
---

No new test in tests/data calls `make_fixtures` itself (in a test, setUp or setUpClass); each reads the tree through `synth.fixture_tree(...)`, and none writes into that tree.
