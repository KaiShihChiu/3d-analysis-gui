---
name: lessons-steward-archive-and-rule-texts
description: Use when you add lessons with distill-runner.py --add, fill a stub's Why and How, or set, claim or index rule texts, which is every run of the steward.
---

# archive-and-rule-texts

The archive (docs/lessons.md) and the index (lessons.md) disagree without an error: a What cut at maxWhat loses its "=> rule:", a rule text typed twice becomes two rules, and a `--claim` leaves the archive reading "unclaimed". These rules keep the two files saying the same thing.

## Do first

- What under 400 characters; numbers go to Why.
- Rule texts in a scratch script variable, `--set-rule` from it, also after `--claim`.
- Run `scripts/rule_text_check.py --repo .` after `--index`.

## Rules

### Keep a lesson's What under 400 characters and put the numbers in its Why

In a file for `distill-runner.py --add`, the What holds the event and the rule; the measurements, sizes and ids go to `- Why:`. Check a draft with `scripts/rule_text_check.py --add-file <draft>` before adding it.

Why: the archive cuts a longer What at maxWhat and inserts a "[cut here ...]" marker, which can drop the "=> rule:" part a reader looks for; a 423-character What lost its tail that way.

Example: L-29's What was cut on `--add` and shortened by hand afterwards; six archived Whats (L-69, L-78, L-80, L-83, L-92, L-105) still carry the marker today, which the script names in a note line.

Lessons: L-30

### Set every lesson of one rule from a script variable holding its exact text, also right after --claim

Write a scratch script in the run's scratch folder with `R='...'` and one `--set-rule L-n "$R"` per lesson, then `--index`. After `--claim L-n --rule R-m`, set the same lesson with R-m's text read from its `## R-m:` heading in lessons.md. Run the script from a file, not inline: the owned-path guard reads `<role>` in an inline command as a redirect and refuses it.

Why: `--index` groups lessons into one R-n only when their Rule strings are identical, so one changed character makes a second rule with one instance; and `--claim` writes only the index, so the archive, the lessons sheet and the brief show a claimed lesson as unclaimed.

Example: in the steward digest (run 20261215-025701-b7704f) `setrules.sh` in the scratch folder set R61/R94/R95 from variables and ran `--index` (R-54..R-56); the inline version was refused by the guard. L-60 came from a `--claim` that left the Rule line at "unclaimed".

Lessons: L-31, L-60

## Before hand-back

- `python docs/crew/roles/steward/skills/archive-and-rule-texts/scripts/rule_text_check.py --repo .` prints OK (exit 0): every claimed lesson's archive Rule equals its rule's heading. Add `--add-file <draft>` for each file you gave to `--add`.
- `python ~/.claude/skills/distill/scripts/check-lessons.py` for the claim counts.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/rule_text_check.py`: archive against index, and draft Whats against the 400-character limit.
