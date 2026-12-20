## as of
- run 20261221-065256-c71583 (written by the hook at the hand-back)
## did
- M13-steward-digest: placed builder-ui's 11 loose lessons in docs/crew/roles/builder-ui/skills/plan.json, no new topic, nothing retired, always topics unchanged (three). L-449 into the draw_turn rule and L-451, L-453, L-456 as one new rule in tk-stays-responsive-under-jobs; L-462 into its timing rule; L-461 into the no-walk-beside-the-suite rule of edit-and-prove-a-change; L-450, L-452 + L-455, L-454, L-460 into four existing rules of layout-fits-1280.
- Rewrote the matching headings, bodies and Lessons lines in the three SKILL.md files; fixed one stale heading in layout-fits-1280; added short do-first text to tk and layout (layout still 7 lines).
## checks
- `crew skills builder-ui --plan`: OK plan, 8 topic(s), 161 lesson(s), 0 retired; `--plan --apply` added the lessons to the three topics' references.
- `crew skills builder-ui --check`: "OK lesson skills: every one is a complete skill"; `crew skills builder-ui`: 161 lessons, 161 in a skill, 0 loose.
## left
- All 11 lessons are stubs: the Whys come from the What only and say so. L-460 has no example from a run. No eval case added; builder-ui rules.md not changed; skill_names.py not run over the new text.
- `crew` is not on PATH in the shell: run it as `python ~/.claude/skills/agent-crew/scripts/crew.py`.
## Discovered
- none
## Requests
- none
## Lessons
- `crew` was not on PATH in Bash or PowerShell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py skills <role> ...` from Bash.
