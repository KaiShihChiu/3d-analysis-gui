# Lessons behind lessons-steward-digest-plan-and-skills

## L-48 — 2026-12-14 — [crew-steward] `--plan` refused "when" sentences that began "Use in every run:"
- What: [crew-steward] `--plan` refused "when" sentences that began "Use in every run:" for always topics, since they lacked the word when => rule: write every topic's "when" as "Use when ..." in one sentence, also for always topics.
- Why: `crew skills <role> --plan` checks each "when" for the word when and one sentence of at least 40 characters; a colon-led sentence fails and costs a plan round
- How to apply: in plan.json write "Use when you ..." for every topic, including `always` ones (e.g. "Use when you time code beside the other roles ..., which is every run.")
- Rule: Write every topic when as one sentence starting Use when, also for always topics, and keep a skill description under 240 characters with the when first
- Source: handoff-rule of run 20261214-221325-361def#9b9f17ba21

## L-49 — 2026-12-14 — [crew-steward] The skeleton's description was over the 240 characters the brief
- What: [crew-steward] The skeleton's description was over the 240 characters the brief shows once a "protects" clause came first => rule: put the when first in a skill description and keep it under 240 characters.
- Why: the brief and the hook show only the first 240 characters of a description, so a description that opens with what it protects can lose its "when", the part that makes the role open it
- How to apply: write "Use when <situation>; open it before <moment>, as <reason>." and read `crew skills <role>` for "description is N characters" notes before hand-back
- Rule: Write every topic when as one sentence starting Use when, also for always topics, and keep a skill description under 240 characters with the when first
- Source: handoff-rule of run 20261214-221325-361def#d4df584821

## L-55 — 2026-12-14 — [crew-steward] A rule the main wanted stressed (walk the real app on sample_data
- What: [crew-steward] A rule the main wanted stressed (walk the real app on sample_data and look at the pixels) had no lesson behind it => rule: give such a practice its own rule with an empty lessons list in the plan (D-62), rather than folding it into a lesson's rule.
- Why: folded into a narrower lesson's rule (clear no evidence folder) the practice reads as a detail and is skipped; a rule of its own gets its own Why, Example and grader
- How to apply: in plan.json add `{"rule": "...", "lessons": []}` to the topic (D-62) and give it a Why from the main's finding (e.g. the crash and stale panes main saw on sample_data)
- Rule: Give a practice the main wants stressed its own rule with no lessons in the plan, rather than folding it into a lesson rule
- Source: handoff-rule of run 20261214-222403-77a00a#9522d443d5

## L-61 — 2026-12-14 — [crew-steward] The lessons sheet named in the dispatch did not exist because the
- What: [crew-steward] The lessons sheet named in the dispatch did not exist because the digest had not been run => rule: when the sheet is missing, run `crew skills <role> --digest --yes` for the dispatched target and say so in the handoff, instead of handing back to ask.
- Why: a digest is one run (0.35.0); handing back only to ask for the sheet costs a dispatch and leaves the target undigested, while `--digest --yes` run by the steward writes the sheet and the starter plan and keeps the run's digest target (run 20261214-224318-d2745c, builder-ml)
- How to apply: if `docs/crew/roles/<role>/skills/lessons-sheet.md` is missing at the start of a digest run, run `crew skills <role> --digest --yes` for the dispatched role, go on with the plan, and write under `## did` that the sheet was made in this run
- Rule: When the lessons sheet of a dispatched digest is missing, run crew skills ROLE --digest --yes yourself and say so in the handoff, instead of handing back to ask
- Source: handoff-rule of run 20261214-224318-d2745c#2b43320d12

## L-94 — 2026-12-15 — [crew-steward] Three always topics of 7 do-first lines each got 5 of 23 lines in
- What: [crew-steward] Three always topics of 7 do-first lines each got 5 of 23 lines into the role's brief, so the rule the main wanted in every run would have been cut => rule: after a digest apply, run `crew skills <role>` and keep the always do-first lists short enough that each says "in the brief of every run"; prefer two always topics of about 3 short lines each.
- Why: the brief gives the do-first lists of all always topics together about 1,600 characters (crewlib/brief.py SHARES "every"); in the builder-ui digest three always lists of 7 lines got 5 of 23 lines in, so the line the main wanted in every run was cut without any error
- How to apply: give a role at most two always topics with about 3 short do-first lines each, run `crew skills <role>` after the apply and read for each always skill "its do-first list is in the brief of every run"; shorten or drop `always` until both say so
- Rule: Give a role at most two always topics of about three short do-first lines, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261215-011331-b9c671#9ea75fb6e5

## L-95 — 2026-12-15 — [crew-steward] I set rule texts with `--set-rule` after the apply, and the skill
- What: [crew-steward] I set rule texts with `--set-rule` after the apply, and the skills' references then read as stale => rule: run `--set-rule` / `--index` for the role's lessons before `--plan --apply`, or apply again after them.
- Why: `--plan --apply` copies each lesson as docs/lessons.md reads at that moment into the skill's references/lessons.md; a `--set-rule` after it leaves the references "as docs/lessons.md read before", and `crew skills <role>` reports them as stale (builder-ui digest, run 20261215-011331-b9c671)
- How to apply: in a digest, fill stubs and run `--set-rule` per lesson and `--index` before `crew skills <role> --plan --apply`; when a rule text changes later in the run, run `--plan --apply` once more
- Rule: Set rule texts and run --index for the role lessons before --plan --apply, or apply again after them
- Source: handoff-rule of run 20261215-011331-b9c671#50043dfe80
