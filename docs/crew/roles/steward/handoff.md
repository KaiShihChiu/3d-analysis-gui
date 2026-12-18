## as of
- run 20261218-071220-f92b57 (written by the hook at the hand-back)
## did
- M7-digest-builder-ml: placed builder-ml's 11 loose lessons, all in the existing topic placing-csv-on-an-image of docs/crew/roles/builder-ml/skills/plan.json (they all come from image-placement fixtures); no new topic, nothing retired. Placed: L-334 into the hoist/time rule (heading extended with summed-area vs gather); L-333, L-361, L-376 one new rule each; L-377 + L-386 one rule; L-362 + L-378 one rule; L-397 + L-398 one rule; L-392 one rule. Rules now 15 (the cap). Two do-first / hand-back lines added. The other five topics: 0 lessons added, unchanged.
- Rewrote only docs/crew/roles/builder-ml/skills/placing-csv-on-an-image/SKILL.md.
## checks
- `crew skills builder-ml --plan`: "OK plan: 6 topic(s), 50 lesson(s), 0 retired".
- `--plan --apply`: placing-csv-on-an-image 11 lessons added to its references; the rest unchanged.
- `crew skills builder-ml --check`: "OK lesson skills: every one is a complete skill".
- No evals run (as told). skill_names.py not run.
## left
- The 11 lessons are stubs (Why/How pending): Why lines are from their Whats and Examples for L-333, L-361, L-376, L-362, L-378, L-397, L-392 name modules and fixtures, not exact test names; replace when the archive fills them. `--check` fails after the archive fills one until `--plan --apply` again.
- placing-csv-on-an-image is at the 15-rule cap: the next lesson there merges into a rule or the topic is split.
- M3-steward-digest not taken, as told.
## Discovered
- none
## Requests
- none
## Lessons
- `crew` is not on PATH in this shell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py <args>`.
