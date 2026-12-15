"""qa's end-to-end tests: the fixture generator's own tests (test_fixtures) and the acceptance lines of
docs/spec/acceptance.md sections A to F, one test per line, named by the line.

A test whose package is not importable yet (or lacks a name of contracts.md) is skipped with a reason
that names it. Set SEMLAB_E2E_STRICT=1 to turn those skips into failures (the acceptance run)."""
