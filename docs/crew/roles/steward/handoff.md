## as of
- run 20261218-124007-29c255 (written by the hook at the hand-back)
## did
- M8-digest-builder-ui: placed builder-ui's 14 loose lessons (L-408 to L-421) in the existing topics of docs/crew/roles/builder-ui/skills/plan.json; no new topic, nothing retired. L-408 + L-415 into the weight-0 / toolbar rule and L-419 into the text-fit rule and L-420 into the fold-threshold rule (layout-fits-1280); L-409 one new rule (edit-and-prove-a-change); L-414 + L-421 one new rule (tk-stays-responsive-under-jobs); L-412 one new rule (widget-subclass-and-close); L-417 into the wafer-rename rule, L-413 + L-418 one new rule, L-416 one new rule (tables-and-results-from-data-and-ml); L-411 into the test-class rule and L-410 into the test_state rule (ui-code-map).
- Rewrote the rules in the six SKILL.md files (edit-and-prove-a-change, tk-stays-responsive-under-jobs, layout-fits-1280, widget-subclass-and-close, tables-and-results-from-data-and-ml, ui-code-map). tests-stay-off-the-owners-desktop and process-pool-and-os-calls: unchanged.
## checks
- `crew skills builder-ui --plan`: "OK plan: 8 topic(s), 140 lesson(s), 0 retired".
- `--plan --apply`: added the lessons to six topics' references; two unchanged.
- `crew skills builder-ui --check`: "OK lesson skills: every one is a complete skill".
- No evals, no window tests, skill_names.py not run.
## left
- The 14 lessons are stubs (Why/How pending): their Why lines are from the What only; the Examples of L-409, L-412, L-414/L-421, L-416 and L-413/L-418 are sketched from the What and name no exact test, so replace them when the archive fills the lessons (then `--check` fails until `--plan --apply` again).
- layout-fits-1280 is at the 15-rule cap and tables-and-results and tk-stays-responsive are at 14: the next new lesson there merges into a rule.
- Always lists of the three always topics unchanged except tk's rule list; run `crew skills builder-ui` to see the brief size.
## Discovered
- none
## Requests
- none
## Lessons
- `crew` is not on PATH in this shell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py <args>`.
