---
name: lessons-steward-digest-plan-and-skills
description: "Use when you digest a role's lessons: edit its plan.json, run --plan and --plan --apply, and write its SKILL.md files, which is most runs of the steward."
---

# digest-plan-and-skills

A digest goes wrong quietly: a plan round lost to a refused `when`, references that read stale because rule texts changed after the apply, or an always list the brief cuts so the line the main wanted in every run never reaches the role. These rules keep one digest to one run with nothing cut.

## Do first

- Sheet missing: `--digest --yes` yourself. Rule texts and `--index` before `--plan --apply`.
- Every `when`: one "Use when ..." sentence; at most 2 always topics of ~3 short lines.
- After the apply: `crew skills ROLE`, each always list "in the brief of every run".

## Rules

### When the lessons sheet is missing, run crew skills ROLE --digest --yes yourself and go on

If `docs/crew/roles/<role>/skills/lessons-sheet.md` does not exist when a digest run starts, run `crew skills <role> --digest --yes` for the dispatched role, then plan as usual. Say under `## did` that the sheet was made in this run. Do not hand back to ask for it.

Why: a digest is one run; handing back only to ask costs a dispatch and leaves the role undigested, while `--digest --yes` from the steward writes the sheet and the starter plan and keeps the run's digest target.

Example: the builder-ml digest (run 20261214-224318-d2745c) started with no sheet; `crew skills builder-ml --digest --yes` wrote it and the run ended with three skills and `--check` clean.

Lessons: L-61

### Set rule texts and run --index before --plan --apply, or apply again after them

Fill every stub's Why and How in docs/lessons.md, run `--set-rule` for each lesson of the role and `--index`, and only then `--plan --apply`. If a rule text changes later in the run, run `--plan --apply` once more.

Why: the apply copies each lesson as docs/lessons.md reads at that moment into the skill's `references/lessons.md`; a `--set-rule` after it leaves the references "as docs/lessons.md read before", and `crew skills <role>` reports them stale.

Example: in the builder-ui digest (run 20261215-011331-b9c671) R-45..R-53 were set after the apply and a second apply was needed; in the steward digest L-61, L-94 and L-95 got their Why/How and R-54..R-56 before the one apply.

Lessons: L-95

### Write every when as one Use when sentence and keep a description under 240 characters with the when first

Each topic's `when` in plan.json is one sentence of at least 40 characters that starts "Use when you ...", always topics included (end them "..., which is every run."). The description the apply makes from it opens with the situation and stays under 240 characters.

Why: `--plan` refuses a `when` without the word "when" ("Use in every run: ..." cost a plan round), and the brief and the hook show only the first 240 characters of a description, so a description that opens with what it protects loses the part that makes the role open it.

Example: builder-ui's `edit-and-prove-a-change`: "Use when you edit source in semlab/ui, semlab/runtime or tests/ui and then prove it by the check and the walk on sample_data, which is every run of this role."

Lessons: L-48, L-49

### Keep at most two always topics of about three short do-first lines and read crew skills ROLE after the apply

Mark `always` only for what the role does in every run, at most two topics, and give each a do-first list of about three short lines. After the apply and the writing, run `crew skills <role>` and read for each always skill "its do-first list is in the brief of every run"; shorten the lines or drop `always` until both say so.

Why: the brief gives all always lists together about 1,600 characters (crewlib/brief.py, share "every") and cuts the rest without an error; three lists of 7 lines got 5 of 23 lines in, so the rule the main asked for would have been cut.

Example: builder-ui went from three always topics of 7 lines to two of 3 (`tests-stay-off-the-owners-desktop`, `edit-and-prove-a-change`), and `ui-code-map` became a triggered skill.

Lessons: L-94

### Give a practice the main wants stressed its own rule with no lessons

When the main asks for a practice that no lesson states, add it to the topic as `{"rule": "...", "lessons": []}` (D-62) and write its Why from the main's finding. Do not fold it into a nearby lesson's rule.

Why: folded into a narrower rule the practice reads as a detail and is skipped; a rule of its own gets its own Why, Example and grader.

Example: "walk the real app on sample_data and look at the pixels" got its own rule in builder-ui instead of riding on "never clear an evidence folder"; in this digest "a scan takes the folders it scans as arguments" is such a rule in `scan-scripts-for-checks`.

Lessons: L-55

## Before hand-back

- `crew skills <role> --plan` says OK, then `--plan --apply`, then every rebuilt SKILL.md and its eval case are filled, with no skeleton placeholder left.
- `crew skills <role> --check` clean; `crew skills <role>` shows 0 loose and each always list "in the brief of every run".
- The CLI here is `python ~/.claude/skills/agent-crew/scripts/crew.py` (no `crew` on PATH in Git Bash or PowerShell).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `~/.claude/skills/agent-crew/references/lesson-skills.md`: the method, read before the first digest of a session.
