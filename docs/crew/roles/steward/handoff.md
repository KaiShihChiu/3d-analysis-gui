## as of
- run 20261221-183905-ad97a1 (written by the hook at the hand-back)
## did
- M14-steward-digest (builder-data only): placed the 10 loose lessons in docs/crew/roles/builder-data/skills/plan.json, no new topic, nothing retired, always topics unchanged. L-457 into the timing-failure rule and L-466 into the profile rule of prove-on-the-target, L-465 into its speed-split rule, L-474 as one new rule there; L-434 and L-473+L-479 as two new rules in changing-what-others-read; L-433+L-438 and L-478 as two new rules in new-fixture-or-csv-layout.
- Wrote those rules, with Why and Example, in the three SKILL.md files.
## checks
- `crew skills builder-data --plan`: OK plan, 8 topics, 93 lessons, 0 retired; `--plan --apply` added the lessons to the three topics' references.
- `crew skills builder-data --check`: OK, 93 lessons, 93 in a skill, 0 loose.
## left
- All 10 lessons are stubs: Whys are from the What only and say so; examples name the run only. builder-builder-plot's digest (the brief named 11 loose lessons) is a separate run. No eval case added, rules.md of builder-data not changed, skill_names.py not run over the new text. L-465's What is cut in the archive.
## Discovered
- none
## Requests
- none
## Lessons
- A rule heading's `Why (L-n ...)` was rejected by --check, which needs a literal `Why:` => rule: start every rule's reason line with `Why:`.
