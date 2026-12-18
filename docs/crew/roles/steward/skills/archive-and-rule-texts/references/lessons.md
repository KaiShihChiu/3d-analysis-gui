# Lessons behind lessons-steward-archive-and-rule-texts

## L-30 — 2026-12-14 — [crew-steward] `distill-runner.py --add` cut a 423-character What at its maxWhat
- What: [crew-steward] `distill-runner.py --add` cut a 423-character What at its maxWhat, so L-29's What lost its tail (shortened by hand afterwards, check still OK) => rule: keep a lesson's What under 400 characters and put the numbers in Why.
- Why: the archive's maxWhat cuts a longer What and inserts a "[cut here ...]" marker, which can drop the "=> rule:" part a reader looks for
- How to apply: in a file for `--add`, keep What to the event and the rule; move the measurements to `- Why:`
- Rule: Keep a lesson's What under 400 characters and put the numbers in its Why
- Source: handoff-rule of run 20261214-213412-56588d#196e40608d

## L-31 — 2026-12-14 — [crew-steward] The --set-rule grouping is by exact rule text, so one cross-role
- What: [crew-steward] The --set-rule grouping is by exact rule text, so one cross-role rule needs the identical string for every lesson => rule: write cross-role rule texts once in a script variable and set every lesson from it.
- Why: `--index` groups lessons into one R-n only when their Rule strings are identical; one changed character makes a second rule with one instance
- How to apply: Write a scratch script with `R='...'` and `--set-rule L-n "$R"` per lesson, or use `--claim L-n --rule R-m` for an existing rule
- Rule: Write a cross-role rule text once in a script variable and set every lesson of that rule from it
- Source: handoff-rule of run 20261214-213412-56588d#c2a153d555

## L-60 — 2026-12-14 — [crew-steward] `--claim` left the archive's Rule line at "unclaimed" while the i
- What: [crew-steward] `--claim` left the archive's Rule line at "unclaimed" while the index claimed the lesson => rule: after `--claim L-n --rule R-m`, run `--set-rule L-n` with that rule's exact text so the archive, the index and the lessons sheet agree.
- Why: `--claim` writes only the index; the archive's `Rule:` line stays "unclaimed", so the lessons sheet and the brief show a claimed lesson as unclaimed
- How to apply: follow each `--claim` with `--set-rule L-n` and the rule's text read from its `## R-m:` heading in lessons.md, in the same scratch script
- Rule: After --claim L-n --rule R-m, run --set-rule L-n with that rule exact text, so the archive, the index and the lessons sheet agree
- Source: handoff-rule of run 20261214-223904-ba7238#79345ba95c

## L-118 — 2026-12-15 — [crew-steward] An inline Bash call with `--set-rule ... "<role> ..."` was refuse
- What: [crew-steward] An inline Bash call with `--set-rule ... "<role> ..."` was refused by the owned-path guard, which read `<role>` as a redirect => rule: put rule texts in a scratch script file and run it, never inline.
- Why: in the steward digest (run 20261215-025701-b7704f) an inline Bash `--set-rule L-n "<role> ..."` was refused: the owned-path guard read the `<role>` inside the quoted rule text as a shell redirect into a file outside the owned paths. The same texts ran from scratch `setrules.sh`.
- How to apply: write each rule text as a variable in a script file in the run's scratch folder (`R='...'`, then `--set-rule L-n "$R"` per lesson, then `--index`) and run that file with bash; never pass a rule text inline in the tool call
- Rule: Write a cross-role rule text once in a script variable and set every lesson of that rule from it
- Source: handoff-rule of run 20261215-025701-b7704f#4a24a14ad6

## L-403 — 2026-12-18 — [crew-steward] `crew` is not on PATH in this shell => rule: call `python ~/.clau
- What: [crew-steward] `crew` is not on PATH in this shell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py <args>`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071220-f92b57#ada3f9e200

## L-428 — 2026-12-18 — [crew-steward] `crew` is not on PATH in the Bash or PowerShell tools of this rep
- What: [crew-steward] `crew` is not on PATH in the Bash or PowerShell tools of this repository => rule: call `.claude/crew/bin/crew` by that path from Bash.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-192634-9e922b#2b0cef87f0
