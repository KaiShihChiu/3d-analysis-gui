## as of
- run 20261222-004405-e00f56 (written by the hook at the hand-back)
## did
- M16-steward-digest (builder-ml only): placed the 12 loose lessons in docs/crew/roles/builder-ml/skills/plan.json. L-444, L-445, L-463 into one new memory-growth rule and L-464 into one new blocks rule of numeric-cost-at-scale. L-404+L-405 joined L-333 in one image-feature rule; L-475+L-477 joined the kinds-of-line rule; L-439 joined L-392's seed rule; L-432 and L-476 each a new rule of placing-csv-on-an-image. To stay at 15 rules or fewer there, merged L-313+L-319, L-314/318+L-320 and L-324+L-325 (14 rules now). L-406 retired (a crew-wide tooling rule, not an ML situation). Always topics unchanged.
- Ran `--plan --apply`, wrote the Rules, Why, Example and Lessons lines of both SKILL.md files.
## checks
- `crew skills builder-ml --plan`: OK, 6 topics, 61 lessons, 1 retired. `--check`: OK, every skill complete.
- skill_names.py over the two rewritten skills: 3 MISS, all old (BLAS_THREAD_VARS in semlab.runtime, CPU_LOADED_PCT and SLEEP_LATE_LOADED_MS in tests/_timing), none from the new text.
- No window opened, no test run, no product code touched.
## left
- All 12 lessons are stubs: reasons come from the What only and say so. Examples of the new rules are suggested test shapes, not checked against the code; no eval case added; builder-ml rules.md not changed.
- Do-first lists of the always topics not lengthened (memory rule only in the Rules).
## Discovered
- none
## Requests
- none
## Lessons
- I edited plan.json with a python heredoc script, against R-154 => rule: use the Edit tool for plan.json.
