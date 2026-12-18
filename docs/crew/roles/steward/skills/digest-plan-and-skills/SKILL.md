---
name: lessons-steward-digest-plan-and-skills
description: "Use when you digest a role's lessons: edit its plan.json, run --plan and --plan --apply, and write its SKILL.md files, which is most runs of the steward."
---

# digest-plan-and-skills

A digest goes wrong quietly: a plan round lost to a refused `when`, references that read stale because rule texts changed after the apply, a Write refused because the apply rewrote the file, rule headings of a kept topic that no longer match its plan, or an always list the brief cuts so the line the main wanted in every run never reaches the role. These rules keep one digest to one run with nothing cut.

## Do first

- No sheet: `--digest --yes` yourself. Rule texts and `--index` before the apply; plan.json by Edit.
- Descriptions via the `when` only; after the apply Read each SKILL.md whole, and fix kept topics' headings.
- Up to 3 always topics by cost, ~3 short lines; a cut list: measure the brief first.

## Rules

### When the lessons sheet is missing, run crew skills ROLE --digest --yes yourself and go on

If `docs/crew/roles/<role>/skills/lessons-sheet.md` does not exist when a digest run starts, run `crew skills <role> --digest --yes` for the dispatched role, then plan as usual. Say under `## did` that the sheet was made in this run. Do not hand back to ask for it.

Why: a digest is one run; handing back only to ask costs a dispatch and leaves the role undigested, while `--digest --yes` from the steward writes the sheet and the starter plan and keeps the run's digest target.

Example: the builder-ml digest (run 20261214-224318-d2745c) started with no sheet; `crew skills builder-ml --digest --yes` wrote it and the run ended with three skills and `--check` clean.

Lessons: L-61

### Set rule texts and run --index before --plan --apply, or apply again after them

Fill every stub's Why and How in docs/lessons.md, run `--set-rule` for each lesson of the role and `--index`, and only then `--plan --apply`. If a rule text or a lesson's How changes later in the run, run `--plan --apply` once more: when no topic and no rule changed it only copies the lessons into the references again and leaves every SKILL.md as it was (E-232).

Why: the apply copies each lesson as docs/lessons.md reads at that moment into the skill's `references/lessons.md`; a `--set-rule` after it leaves the references "as docs/lessons.md read before", and `crew skills <role>` reports them stale.

Example: in the builder-ui digest (run 20261215-011331-b9c671) R-45..R-53 were set after the apply and a second apply was needed. In the steward's third digest (run 20261215-171827-3b413a) the nine stubs L-200..L-223 were filled with Edit and R-152..R-158 set from scratch `setrules.sh` before the one apply.

Lessons: L-95

### Edit plan.json with the Edit tool; scripts run only the CLI and the archive

Change `skills/plan.json` with Edit, one topic or rule at a time, or with Write after a Read. A scratch script runs `crew skills <role> --plan` and the archive calls (`distill-runner.py --set-rule`, `--index`), never code that writes the plan.

Why: the crew writes files with Write and Edit so that the guard and the main see each change; a heredoc that writes the plan went unrefused only because the guard saw no redirect, and it broke the crew rule all the same.

Example: builder-data's plan.json was written by an inline python heredoc in run 20261215-131148-fe4bc2; from builder-ml's digest on (run 20261215-132141-800d8d, "Plan edited with Edit") every plan is edited with the tool.

Lessons: L-203

### Write every when as one Use when sentence and keep a description under 240 characters with the when first

Each topic's `when` in plan.json is one sentence of at least 40 characters that starts "Use when you ...", always topics included (end them "..., which is every run."). The description the apply makes from it opens with the situation and stays under 240 characters. When the listing says a skill's hint is followed in few runs, add to the `when` why to open it now.

Why: `--plan` refuses a `when` without the word "when" ("Use in every run: ..." cost a plan round), and the brief and the hook show only the first 240 characters of a description, so a description that opens with what it protects loses the part that makes the role open it.

Example: builder-ui's `edit-and-prove-a-change`: "Use when you edit source in semlab/ui, semlab/runtime or tests/ui and then prove it by the check and the walk on sample_data, which is every run of this role." The steward's scan-scripts-for-checks (hint followed in 6 of 13 runs) got "... before quoting its OK: it says which failing line to plant, whose files to run it over and how to log the test."

Lessons: L-48, L-49

### Change a description only through the plan's when, and Read every SKILL.md again whole after the apply before writing it

The apply owns each `description:` line: it rewrites it to the plan's `when` for every topic whose two differ, kept topics included, and leaves their body and rule headings as they were. So edit the `when` in plan.json to change a description, never the SKILL.md line alone. After `--plan --apply`, Read again, whole, every SKILL.md you will write before the Write, above all those the apply names with "description now reads as the plan's when".

Why: a description edited only in SKILL.md is reset at the next apply, and a SKILL.md read before the apply is stale, so the Write over it is refused as changed since read; re-reading only the first 5 lines let a Write through that would have put back the old description (E-188).

Example: L-119: a description edited in builder-data's SKILL.md was reset by the next apply (run 20261215-030148-cfe7e7). L-125: three Writes refused after an apply that added lessons to kept builder-ui topics (run 20261215-033303-c63ebe). L-185: the same for builder-data's prove-on-the-target (run 20261215-112353-a2971f), because no skill held L-125 yet.

Lessons: L-119, L-125, L-185

### After an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rules and cite each new lesson

A kept topic keeps its body: the apply only appends the new lessons to its `references/lessons.md` ("lesson(s) added to its references: write them into rules"). For each such topic set one `### ` heading per plan rule, with the plan's text, move or merge the old rule bodies under them, and put each added lesson on a `Lessons:` line.

Why: `--check` does not compare a kept topic's headings with its plan, so the old split rules stay and the new lessons are cited by none; the skill then teaches the grouping the plan replaced.

Example: in builder-ml's digest (run 20261215-132141-800d8d) scores-that-can-leak and numeric-cost-at-scale were kept with lessons added and still had the headings of the old split rules (L-144 and L-145 merged, L-166 joined the L-121 rule) until rewritten by hand.

Lessons: L-205

### Choose up to three always topics by what a missed rule costs, the code map giving way first, and read crew skills ROLE after the apply

Mark `always` for what the role needs in every run, up to the CLI's limit (3), chosen by what a missed rule costs the owner (a window on the desktop, a wrong table, a broken reader), not by how often a topic is opened. Give each a do-first list of about three short lines, under about 1,600 characters for all lists together. When more topics ask for always than that allows, the code map gives way first and becomes path-triggered (its paths name it anyway); say so in the handoff for the main to reverse. After the apply and the writing, run `crew skills <role>` and read "its do-first list is in the brief of every run" for each always skill.

Why: the brief gives all always lists together about 1,600 characters (crewlib/brief.py, SHARES "every") and cuts the rest without an error: three lists of 7 lines got 5 of 23 lines in. Three always lists also push the role's list of lesson skills out of the brief, as for builder-ui, qa and builder-data (E-254); the hook still names the triggered skills.

Example: builder-ml (run 20261215-052418-ec5ce3): the listing called scores-that-can-leak and numeric-cost-at-scale "used in every run", so ml-code-map lost `always` and triggers on registry.py, formula.py, experiments.py and frames.py. builder-data (run 20261215-112353-a2971f) has three always topics of 3 lines, about 920 characters, chosen by cost.

After writing any always do-first list, run `crew skills <role>` and keep the lists near their old total: a list that grew by a line or two pushes another list out of the brief unseen.

Lessons: L-94, L-138, L-268

### When an always list is cut from the brief, measure each piece with the brief's own build before cutting anything

When `crew skills <role>` says an always list is "left out" or cut, read SHARES, GIVE_WAY and GIVE_BACK in ~/.claude/skills/agent-crew/scripts/crewlib/brief.py, then build the brief in a scratch script with the module's own build, once with the digest piece and once without, and print each piece's length. Cut only the piece the numbers name; when the cause is the brief's order, not a file of the role, ask main to report it upstream.

Why: GIVE_WAY takes "every" to 0 before rules and handoff fall below 900, the digest piece never gives way, and GIVE_BACK (rules, playbook, handoff, every) gives room back to the handoff before the always lists (E-294), so in a digest run the always lists drop first whatever the role's files hold; cutting the handoff or an always topic would have lost text and changed nothing. Outside a digest run the steward's three lists (12 lines, 1,237 characters, under the 1,600 share) fit as long as the handoff stays short.

Example: run 20261215-130105-f4c738 cut the handoff from 45 to 30 lines and the steward's always lists still reached 0 of 8 lines. Run 20261215-131148-fe4bc2 measured: brief 8,878 of 9,000; digest piece 2,476, rules 1,014, handoff 1,918, every 126 of 890; without the digest piece "every" was whole, so rules.md was not the cause. Since then a cut piece stands whole in the run's `brief-rest.md`.

Lessons: L-201, L-202

### Give a practice the main wants stressed its own rule with no lessons

When the main asks for a practice that no lesson states, add it to the topic as `{"rule": "...", "lessons": []}` (D-62) and write its Why from the main's finding. Do not fold it into a nearby lesson's rule.

Why: folded into a narrower rule the practice reads as a detail and is skipped; a rule of its own gets its own Why, Example and grader.

Example: "walk the real app on sample_data and look at the pixels" got its own rule in builder-ui instead of riding on "never clear an evidence folder"; "a scan takes the folders it scans as arguments" is such a rule in `scan-scripts-for-checks`.

Lessons: L-55

### When a rule is rewritten or a lesson moves to another topic, change its graders and case.yaml to match

After rewriting a rule, Read its topic's `evals/*/case.yaml` and `graders/` and change every statement the new text contradicts. When a lesson moves to another topic, move or rename the graders that name its rule with it.

Why: `--check` does not compare a grader with the rule text, so a grader still forbidding what the rule now allows passes silently and would fail a good run.

Example: running-the-suite-unseen's grader 01 still forbade a size-only `geometry("WxH")` after its rule was rewritten to allow it (L-271); a grader named `03-mend-before-other-roles-skills` stayed in a topic its rule had left (L-236).

Lessons: L-236, L-271

### At the 30-line cap of rules.md, add a proposed rule into its skill's existing line and order lines by count

A role's `rules.md` is at most 30 lines, ordered by instance count. When it is full, put a new proposed rule into the existing line of its skill, and move a line whose count rose to its place by count, instead of adding a line.

Why: a 31st line fails the cap, and an unsorted line hides which rule recurs most.

Example: builder-ui's rules.md stood at 30 lines when its digest added seven rules (run 20261217-051527-17a2ab); they went into the existing lines of their skills.

Lessons: L-344

## Before hand-back

- `crew skills <role> --plan` says OK, then `--plan --apply`, then every rebuilt SKILL.md and its eval case are filled, with no skeleton placeholder left, and every kept topic with lessons added has the plan's rule headings.
- `crew skills <role> --check` clean; `crew skills <role>` shows 0 loose and each always list "in the brief of every run".
- The CLI here is `.claude/crew/bin/crew` or `python ~/.claude/skills/agent-crew/scripts/crew.py` (no `crew` on PATH in Git Bash or PowerShell).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `~/.claude/skills/agent-crew/references/lesson-skills.md`: the method, read before the first digest of a session.
