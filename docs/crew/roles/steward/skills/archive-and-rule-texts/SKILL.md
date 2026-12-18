---
name: lessons-steward-archive-and-rule-texts
description: Use when you add lessons with distill-runner.py --add, fill a stub's Why and How, or set, claim or index rule texts, which is every run of the steward.
---

# archive-and-rule-texts

The archive (docs/lessons.md) and the index (lessons.md) disagree without an error: a What cut at maxWhat loses its "=> rule:", a rule text typed twice becomes two rules, and a `--claim` leaves the archive reading "unclaimed". These rules keep the two files saying the same thing.

## Do first

- What under 400 characters; numbers go to Why.
- Rule texts as variables in a scratch script file, never inline; `--set-rule` from it, also after `--claim`.
- Run `scripts/rule_text_check.py --repo .` after `--index`.

## Rules

### Keep a lesson's What under 400 characters and put the numbers in its Why

In a file for `distill-runner.py --add`, the What holds the event and the rule; the measurements, sizes and ids go to `- Why:`. Check a draft with `scripts/rule_text_check.py --add-file <draft>` before adding it.

Why: the archive cuts a longer What at maxWhat and inserts a "[cut here ...]" marker, which can drop the "=> rule:" part a reader looks for; a 423-character What lost its tail that way.

Example: L-29's What was cut on `--add` and shortened by hand afterwards; the script names every archived What that still carries the marker in a note line (nine on 2026-12-15, L-83 to L-193, after the steward's second digest shortened L-180's and L-184's).

Lessons: L-30

### Set every lesson of one rule from a variable in a scratch script file, never inline, also right after --claim

Write a script file in the run's scratch folder with `R='...'` and one `--set-rule L-n "$R"` per lesson, then `--index`, and run it with bash by its path. After `--claim L-n --rule R-m`, set the same lesson with R-m's text read from its `## R-m:` heading in lessons.md. To join a lesson to an existing rule, copy that rule's heading text into the variable; to reword a rule that holds one lesson, set that lesson first and the joining ones after it (the index renames the rule then). A text with an apostrophe goes in double quotes.

Why: `--index` groups lessons into one R-n only when their Rule strings are identical, so one changed character makes a second rule with one instance; `--claim` writes only the index, so the archive, the lessons sheet and the brief show a claimed lesson as unclaimed; and an inline call is refused by the owned-path guard, which reads a `<role>` inside the quoted text as a shell redirect into a file outside the owned paths.

Example: in the first steward digest (run 20261215-025701-b7704f) the inline `--set-rule ... "<role> ..."` was refused and `setrules.sh` in the scratch folder ran the same texts. In this digest `setrules.sh` renamed R-55 through L-94 and joined L-138 to it, joined L-118 to R-29, and made R-130..R-135. L-60 came from a `--claim` that left the Rule line at "unclaimed".

Lessons: L-31, L-60, L-118

### Call crew by its path, since it is not on PATH in the Bash or PowerShell tools

Run the CLI as `.claude/crew/bin/crew <args>` from Bash (from the repository root), or as `python ~/.claude/skills/agent-crew/scripts/crew.py <args>`. Do not type a bare `crew`.

Why: the shells of this repository have no `crew` on PATH, so a bare call fails with "command not found" and costs a round before the first plan or check.

Example: this digest ran `.claude/crew/bin/crew skills steward --plan` from Bash; the run before (20261218-192634-9e922b) lost a call to a bare `crew skills qa --plan`.

Lessons: L-403, L-428

## Before hand-back

- `python docs/crew/roles/steward/skills/archive-and-rule-texts/scripts/rule_text_check.py --repo .` prints OK (exit 0): every claimed lesson's archive Rule equals its rule's heading. Add `--add-file <draft>` for each file you gave to `--add`.
- `python ~/.claude/skills/distill/scripts/check-lessons.py` for the claim counts.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/rule_text_check.py`: archive against index, and draft Whats against the 400-character limit.
