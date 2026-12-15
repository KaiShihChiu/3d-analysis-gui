# Lessons behind lessons-builder-ui-ui-code-map

## L-124 — 2026-12-15 — [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list
- What: [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list => rule: when I add a tab, grep tests/ui for tab counts before running the check.
- Why: in W3-ui-models Models became the seventh tab and the first check run failed in tests/ui/test_app.py, which hard-coded six tabs (`[True] + [False] * 5`) (run 20261215-025647-35ffeb)
- How to apply: after adding a tab to `TAB_SPECS`, grep tests/ui for tab counts (`\* 5`, `n_tabs`, `six`) and update them, or derive them from `len(TAB_SPECS)`, before running the check
- Rule: When you add a tab, grep tests/ui for tab counts before running the check
- Source: handoff-rule of run 20261215-025647-35ffeb#6421d9f59c

## L-220 — 2026-12-15 — [crew-builder-ui] A test that put an alignment in use for the project leaked int
- What: [crew-builder-ui] A test that put an alignment in use for the project leaked into the next test of the class => rule: a test that changes project-wide state gets its own ProjectApp class.
- Why: `ProjectApp` shares one workspace across the tests of a class, so a test that put an alignment in use for the project changed what the next test of the class read (run 20261215-131225-ee8ef1)
- How to apply: a test that stores project-wide state (an alignment in use for the project, a name map, a main feature) is a class of its own subclassing `ProjectApp`, as tests/ui/test_tabs.py `AlignmentRoomTest` ("Its own workspace")
- Rule: Give a test that changes project-wide state its own ProjectApp subclass
- Source: handoff-rule of run 20261215-131225-ee8ef1#324460519b
