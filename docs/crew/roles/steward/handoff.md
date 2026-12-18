## as of
- run 20261218-192634-9e922b (written by the hook at the hand-back)
## did
- M9-digest-qa: placed qa's 11 loose lessons in docs/crew/roles/qa/skills/plan.json, no new topic, nothing retired. Into proving-acceptance-lines two new rules (now 13): L-366 + L-367 + L-368 (a window test sets its own page state and runs at the owner's scale) and L-372 + L-373 + L-375 (reader and bounds on a seeded fixture from a measured spread). Into fixture-design three new rules (now 9): L-374; L-384 + L-385 + L-399; L-400.
- Wrote those five rules into the two SKILL.md files (Why, Example, Lessons). running-the-suite-unseen, acceptance-timing and qa-code-map: unchanged.
## checks
- `crew skills qa --plan`: "OK plan: 5 topic(s), 64 lesson(s), 0 retired". `--plan --apply`: added the lessons to the two topics' references.
- `crew skills qa --check`: "OK lesson skills: every one is a complete skill". `crew skills qa`: 64 lessons, 64 in a skill, 0 loose.
- No evals, no window tests, skill_names.py not run. Always lists unchanged.
## left
- All 11 lessons are stubs: the Whys are from the What only, and the Examples of the five new rules are sketched from the What (no exact test name beyond `open_place`, `_support.py`); replace them when the archive fills the lessons, then `--check` fails until `--plan --apply` again.
- proving-acceptance-lines has 13 rules and fixture-design 9 (cap 15). fixture-design is named in 20 of 21 runs; the always slots are full, so it stays as it is.
## Discovered
- none
## Requests
- none
## Lessons
- `crew` is not on PATH in the Bash or PowerShell tools of this repository => rule: call `.claude/crew/bin/crew` by that path from Bash.
