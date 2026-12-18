## as of
- run 20261218-202609-31450e (written by the hook at the hand-back)
## did
- M11-digest-builder-data: placed builder-data's 10 loose lessons in docs/crew/roles/builder-data/skills/plan.json, no new topic, nothing retired, always topics unchanged. L-338 into same-tables-proof (first rule); L-337 into the shell rule and L-396, L-401, L-402 as three new rules in prove-on-the-target; L-379 into the Grep-tests rule and L-423, L-424 as one new rule in changing-what-others-read; L-422 into the tolerance rule of contract-statistics; L-407 as a new rule in new-fixture-or-csv-layout.
- Wrote the rules into the five SKILL.md files (heading, Why, Example, Lessons). Rule heading of the shell rule in prove-on-the-target updated to the plan's text.
## checks
- `crew skills builder-data --plan`: "OK plan: 8 topic(s), 83 lesson(s), 0 retired". `--plan --apply` added the lessons to five topics' references.
- `crew skills builder-data --check`: "OK lesson skills: every one is a complete skill"; `crew skills builder-data`: 83 lessons, 83 in a skill, 0 loose.
- Checked in code: `SCHEMA_VERSION` (store.py), `Workspace.add_source`, `CollectionFacts.unit_scale` (collfacts.py), the "Cannot tell which way" text (semlab/ml/fswlines.py). No tests, no evals; skill_names.py not run.
## left
- All 10 lessons are stubs: the Whys and Examples of the new rules come from the What and the run id only (L-423/L-424 Example names `unit_scale`, and says the facts name holds the factors only when not 1, from L-424's What, not read in code). Replace when the archive fills them, then `--plan --apply` again.
- The `when` of contract-statistics, new-fixture-or-csv-layout and what-a-load-decides (notes: description does not say why to open it) was not rewritten; no eval case or grader was added for the new rules.
- grid-numbers-and-anchors is named in 23 of 27 runs but the three always slots are taken; left as it is.
- rules.md of builder-data not changed.
## Discovered
- none
## Requests
- none
## Lessons
- none
