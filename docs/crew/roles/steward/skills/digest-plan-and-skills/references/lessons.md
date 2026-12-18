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
- Rule: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261215-011331-b9c671#9ea75fb6e5

## L-95 — 2026-12-15 — [crew-steward] I set rule texts with `--set-rule` after the apply, and the skill
- What: [crew-steward] I set rule texts with `--set-rule` after the apply, and the skills' references then read as stale => rule: run `--set-rule` / `--index` for the role's lessons before `--plan --apply`, or apply again after them.
- Why: `--plan --apply` copies each lesson as docs/lessons.md reads at that moment into the skill's references/lessons.md; a `--set-rule` after it leaves the references "as docs/lessons.md read before", and `crew skills <role>` reports them as stale (builder-ui digest, run 20261215-011331-b9c671)
- How to apply: in a digest, fill stubs and run `--set-rule` per lesson and `--index` before `crew skills <role> --plan --apply`; when a rule text changes later in the run, run `--plan --apply` once more
- Rule: Set rule texts and run --index for the role lessons before --plan --apply, or apply again after them
- Source: handoff-rule of run 20261215-011331-b9c671#50043dfe80

## L-119 — 2026-12-15 — [crew-steward] I edited a skill's description in SKILL.md and the next `--plan -
- What: [crew-steward] I edited a skill's description in SKILL.md and the next `--plan --apply` reset it to the plan's when => rule: change a description through the topic's `when` in plan.json, never in SKILL.md alone.
- Why: in the builder-data digest (run 20261215-030148-cfe7e7) a description edited in SKILL.md was undone by the next `--plan --apply`, which rewrites a SKILL.md description to the plan's `when` whenever the two differ, also for a kept topic
- How to apply: change a description by editing the topic's `when` in plan.json, then `crew skills <role> --plan` and `--plan --apply`; never edit only the `description:` line of SKILL.md
- Rule: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
- Source: handoff-rule of run 20261215-030148-cfe7e7#4e6ef466ec

## L-125 — 2026-12-15 — [crew-steward] After `--plan --apply` my Writes to three SKILL.md files were ref
- What: [crew-steward] After `--plan --apply` my Writes to three SKILL.md files were refused as changed since read, because the apply had rewritten their descriptions => rule: Read each SKILL.md again after the apply before writing it.
- Why: in the builder-ui digest (run 20261215-033303-c63ebe) the apply added lessons to three kept topics and rewrote their descriptions to the plan's when, so three Writes over SKILL.md files read before the apply were refused as changed since read
- How to apply: after `--plan --apply`, Read again, whole, every SKILL.md you will write, before the Write; the apply's output names each kept topic whose "description now reads as the plan's when"
- Rule: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
- Source: handoff-rule of run 20261215-033303-c63ebe#2309ebb760

## L-138 — 2026-12-15 — [crew-steward] The listing asked for "always" on two lesson skills while the rol
- What: [crew-steward] The listing asked for "always" on two lesson skills while the role already had an always code map, and my R-55 allows two => rule: when the listing suggests always beyond two topics, the code map gives way first and becomes a path-triggered skill, and the handoff says so for main to reverse.
- Why: in the builder-ml digest (run 20261215-052418-ec5ce3) the listing called scores-that-can-leak and numeric-cost-at-scale "used in every run" while ml-code-map was already always, and R-55 then allowed two; ml-code-map became triggered by its paths (registry.py, formula.py, experiments.py, frames.py). R-55 now allows up to three when the lists fit the brief together (E-236), and three always lists push the role's list of lesson skills out of the brief (builder-ui, qa, builder-data)
- How to apply: choose always topics by what a missed rule costs the owner; when more ask for always than the limit or the brief allows, the code map gives way first (its paths name it anyway), and the handoff says so for main to reverse
- Rule: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261215-052418-ec5ce3#631b6b319e

## L-185 — 2026-12-15 — [crew-steward] My Write of prove-on-the-target's SKILL.md was refused: `--plan -
- What: [crew-steward] My Write of prove-on-the-target's SKILL.md was refused: `--plan --apply` had rewritten its description after I read the file, so my read was stale => rule: after an apply that says "its description now reads as the plan's when", Read that kept SKILL.md again before writing it whole.
- Why: in the builder-data digest (run 20261215-112353-a2971f) the apply said of prove-on-the-target "2 lesson(s) added ... description now reads as the plan's when", and the Write over the copy read before the apply was refused; the same as L-125 (run 20261215-033303-c63ebe), which no skill held yet. Re-reading only the first 5 lines let a Write through (E-188)
- How to apply: after `--plan --apply`, Read again, whole, every kept SKILL.md the apply names with "description now reads as the plan's when", before writing it whole
- Rule: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
- Source: handoff-rule of run 20261215-112353-a2971f#31cd6a080a

## L-201 — 2026-12-15 — [crew-steward] `crew skills steward` says my two always lists (6 short lines) re
- What: [crew-steward] `crew skills steward` says my two always lists (6 short lines) reach 0 of 8 lines of the brief, before and after I cut this handoff from 45 to 30 lines; crewlib/brief.py lets "every" go to 0 only after rules and handoff are at their shares, s [cut here: 70 of 470 characters] => rule: when an always list is "left out", find which piece fills the cap in brief.py's GIVE_WAY before cutting always topics or the handoff.
- Why: in run 20261215-130105-f4c738 the steward's always lists reached 0 of 8 lines of a digest run's brief even after the handoff was cut from 45 to 30 lines; brief.py's GIVE_WAY takes "every" to 0 before rules and handoff fall below 900, so cutting the handoff or an always topic would have lost text and changed nothing
- How to apply: when `crew skills <role>` says an always list is "left out" or cut, read SHARES, GIVE_WAY and GIVE_BACK in ~/.claude/skills/agent-crew/scripts/crewlib/brief.py and find which piece holds the room, before cutting always topics, rules.md or the handoff
- Rule: Before cutting always topics, rules or the handoff for a cut brief, measure each piece with the brief's own build, with and without the digest piece
- Source: handoff-rule of run 20261215-130105-f4c738#ecc915419b

## L-202 — 2026-12-15 — [crew-steward] `crew skills steward` said my always lists reach 0 of 8 lines; I
- What: [crew-steward] `crew skills steward` said my always lists reach 0 of 8 lines; I measured the brief with brief.built in scratch and found the digest piece and the handoff's give-back, not rules.md, keep them out => rule: before cutting rules or always topics for a cut brief, measure each piece with the brief's own build, with and without the digest piece.
- Why: measured in run 20261215-131148-fe4bc2: brief 8,878 of 9,000 characters; the digest piece 2,476 (never left out), rules 1,014, handoff 1,918, every 126 of 890; without the digest piece "every" was whole, so shortening rules.md would not have brought the always lists back (reported upstream as a request)
- How to apply: in a scratch script, build the brief with crewlib.brief's own build for the role, once with the digest piece and once without, and print each piece's length; cut only the piece the numbers name, and ask main upstream when the cause is the brief's order (GIVE_BACK) rather than a file of the role
- Rule: Before cutting always topics, rules or the handoff for a cut brief, measure each piece with the brief's own build, with and without the digest piece
- Source: handoff-rule of run 20261215-131148-fe4bc2#bbaa2c3a96

## L-203 — 2026-12-15 — [crew-steward] I wrote builder-data's plan.json with an inline python heredoc; i
- What: [crew-steward] I wrote builder-data's plan.json with an inline python heredoc; it was not refused, but it breaks the crew rule => rule: edit a plan.json with Edit, and keep scripts for the CLI and the archive only.
- Why: the crew rule is that files are written with Write or Edit, not shell code; a heredoc that writes a plan.json leaves no diff the guard and the main can read, and only went unrefused because the guard did not see a redirect (run 20261215-131148-fe4bc2)
- How to apply: in a digest, change `skills/plan.json` with Edit (one topic or rule per edit) or Write after a Read; scratch scripts run only the CLI (`crew skills ... --plan`) and the archive (`distill-runner.py --set-rule`, `--index`)
- Rule: Edit a plan.json with the Edit tool, and keep scripts for the CLI and the archive
- Source: handoff-rule of run 20261215-131148-fe4bc2#45d85e3d87

## L-205 — 2026-12-15 — [crew-steward] The apply kept scores-that-can-leak and numeric-cost-at-scale (le
- What: [crew-steward] The apply kept scores-that-can-leak and numeric-cost-at-scale (lessons added) and left their old rule headings, which no longer matched the plan's merged rules => rule: after an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rule texts and cite each new lesson under one of them.
- Why: a kept topic keeps its body; the apply only appends the new lessons to its references/lessons.md, so in run 20261215-132141-800d8d scores-that-can-leak and numeric-cost-at-scale still had headings of the old split rules, and the new lessons were cited by none until rewritten
- How to apply: after `--plan --apply`, for each topic the apply names with "lesson(s) added to its references", Read the SKILL.md again whole, set one `### ` heading per plan rule (its text), move or merge the old rule bodies under them, and put each added lesson in a `Lessons:` line
- Rule: After an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rule texts and cite each new lesson under one
- Source: handoff-rule of run 20261215-132141-800d8d#394061b66e

## L-236 — 2026-12-15 — [crew-steward] a grader's file name kept naming the rule that moved out of the t
- What: [crew-steward] a grader's file name kept naming the rule that moved out of the topic (03-mend-before-other-roles-skills) => rule: when a lesson moves to another topic, move or rename its graders too.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-171827-3b413a#ed50c2aede

## L-268 — 2026-12-16 — [crew-steward] Adding one do-first line to each of two always skills pushed the
- What: [crew-steward] Adding one do-first line to each of two always skills pushed the third (tk-stays) out of the brief, 2 of 5 lines reached it, and only `crew skills <role>` after the writing showed it => rule: after writing any always skill's do-first list, run `crew skills <role>` and keep the three lists at about their old total length.
- Why: - pending
- How to apply: - pending
- Rule: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261216-083926-b09c66#0711836cf8

## L-271 — 2026-12-16 — [crew-steward] running-the-suite-unseen's grader 01 still forbade a size-only `g
- What: [crew-steward] running-the-suite-unseen's grader 01 still forbade a size-only `geometry("WxH")` after the rule was rewritten to allow it, and `--check` passed => rule: after rewriting a rule, read its topic's case.yaml and graders and change every statement the new text contradicts.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261216-090152-004eaf#8d9d8d71c4

## L-344 — 2026-12-17 — [crew-steward] builder-ui's rules.md stood at 30 lines and a digest added seven
- What: [crew-steward] builder-ui's rules.md stood at 30 lines and a digest added seven rules => rule: at the 30-line cap, put new proposed rules into the existing line of their skill, and move a rule whose count rose to its place by count, instead of adding a line.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-051527-17a2ab#8c9e969386
