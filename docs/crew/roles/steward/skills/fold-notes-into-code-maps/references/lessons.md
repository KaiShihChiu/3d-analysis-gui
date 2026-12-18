# Lessons behind lessons-steward-fold-notes-into-code-maps

## L-151 — 2026-12-15 — [crew-steward] My names check of the inbox and the lessons found `report_callbac
- What: [crew-steward] My names check of the inbox and the lessons found `report_callback_exception`, named in L-148's rule as if it existed, nowhere in the code; written into the skill as is, it would have sent the role looking for a hook that is not there => rule: check every code name of a lesson's rule and How against the code too, not only the inbox's, before a skill states it as fact.
- Why: in the builder-ui digest (run 20261215-070604-211ab4) scratch `names.py` over 26 files found `report_callback_exception`, named in L-148's rule as if it were set, nowhere in semlab/ui: it was the lesson's proposal, not code
- How to apply: in a digest, check every backticked code name of the skills you write (from lessons' Rule and How as well as inbox notes) against the role's code folders with `fold-notes-into-code-maps/scripts/skill_names.py`, and settle each miss before the skill states it
- Rule: Check every code name a skill states against the code, names said to exist and names said to be absent, before the skill states it
- Source: handoff-rule of run 20261215-070604-211ab4#a6bad9461f

## L-164 — 2026-12-15 — [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were na
- What: [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were named as if they lasted, but a role's scratch folder is removed at integration, so a skill citing them would send the role looking for nothing => rule: fold a Discovered line naming a scratch file into a skill only as "write it again", never as a path to open.
- Why: in the builder-plot digest (run 20261215-085326-a9cfc3) inbox E-220 named scratch `capture.py`, `sheet.py` and `probe_cost.py`; a role's scratch folder is removed when its run is integrated, so those paths were already gone
- How to apply: when a Discovered or inbox line names a file in a scratch folder, write into the skill what the tool did and that the role writes it again; never the path
- Rule: Fold a note naming a scratch file into a skill only as write it again, never as a path to open
- Source: handoff-rule of run 20261215-085326-a9cfc3#f8a1943a45

## L-180 — 2026-12-15 — [crew-steward] L-148's rule said `report_callback_exception` was not set. E-215
- What: [crew-steward] L-148's rule said `report_callback_exception` was not set; E-215 added it and the skill kept saying "not yet" for a run, as my names check finds only missing names, not stale claims of absence => rule: in a digest, grep the role's skills for "no `X`", "not ... yet" and "does not record" and check each X against the code, as well as checking that named names exist.
- Why: in the builder-ui digest (run 20261215-104131-fe0633) widget-subclass-and-close, its Do first and grader 03 still said no `report_callback_exception` was set, while semlab/ui/app.py line 227 had set `_on_tk_error` (recording into `App.errors`) since E-215; scratch names.py reports only names missing from the code
- How to apply: in a digest, list every claim of absence in the role's SKILL.md files ("no `X`", "not ... yet", "does not record", "is not set") and look each X up in the code; `fold-notes-into-code-maps/scripts/skill_names.py` does both checks
- Rule: Check every code name a skill states against the code, names said to exist and names said to be absent, before the skill states it
- Source: handoff-rule of run 20261215-104131-fe0633#ac228d1a80

## L-184 — 2026-12-15 — [crew-steward] Three product facts in qa's inbox notes from the morning (E-130's
- What: [crew-steward] Three product facts in qa's morning inbox notes (E-130, E-179) were false by the afternoon after D-33 and D-35, and a names check passed them => rule: before folding a product behaviour from an inbox note into a code map, read the function's current docstring or code and the decisions that name it; a name that exists is not a behaviour that holds.
- Why: in the qa digest (run 20261215-111324-aa617e) E-130 said `detect_roles` decides from a 50-row sample (D-33: whole-file roles), E-179 said `location_groups` groups only rows present on exactly the same rows (D-35: `GROUP_SHARE = 0.9`) and that `load_sem_csv` raises a DtypeWarning (it now reads with `low_memory=False`); the names check passed all three because the names still exist
- How to apply: before folding a behaviour from an inbox note into a code map, read the function's current code or docstring and grep docs/decisions.md for its name in decisions newer than the note; leave out what no longer holds and name it in the handoff
- Rule: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Source: handoff-rule of run 20261215-111324-aa617e#d0a25a2cd6

## L-197 — 2026-12-15 — [crew-steward] My Write to another role's skills/scripts was refused because no
- What: [crew-steward] My Write to another role's skills/scripts was refused because no digest target was set => rule: before an item that edits a role's skill script, ask main for `crew skills --mend <role>` in the dispatch; build and test in scratch meanwhile.
- Why: in M3-steward-facts-check (run 20261215-125628-4faab7) the guard refused the Write to docs/crew/roles/builder-data/skills/changing-what-others-read/scripts/cache_fields.py ("not the digest target of this run"): outside a digest a steward may write a role's skill scripts only under `crew skills --mend <role>`, so the tested files waited in scratch for another run
- How to apply: when a plan item that is not that role's digest edits files under a role's skills/, check the brief for a digest target or mend naming the role; if none, build and test in scratch, and hand the files back with a request to main for `crew skills --mend <role>` (or to copy them), and ask for the mend in the dispatch of such items from then on
- Rule: Before an item that is not a role digest edits that role skill files, ask main for crew skills --mend ROLE, and build and test in scratch meanwhile
- Source: handoff-rule of run 20261215-125628-4faab7#370c8fa836

## L-204 — 2026-12-15 — [crew-steward] numeric-cost-at-scale's `when`, do-first and grader said the chec
- What: [crew-steward] numeric-cost-at-scale's `when`, do-first and grader said the check limit is 240 s while checks/builder-ml.py has had `test_seconds=300` since D-36; only reading the check file showed it => rule: in a digest, grep the role's skills for numbers taken from checks/ and contracts (limits, budgets) and compare them with the current files.
- Why: the names check passes a stale number, because the name it hangs on (`test_seconds`) still exists; builder-ml's numeric-cost-at-scale taught a 240 s limit in its when, do-first and grader for several runs after D-36 had set 300 (run 20261215-132141-800d8d)
- How to apply: in a digest, grep the role's SKILL.md files and graders for numbers with a unit or a limit word (s, ms, rows, limit, budget, max) and look each one up in checks/<role>.py, tests/*/_budgets.py or the contract it names; fix the text to the file's value and name the file
- Rule: Compare every number a skill takes from checks/ or a contract with the current file before the skill states it
- Source: handoff-rule of run 20261215-132141-800d8d#388fd7e5f4

## L-223 — 2026-12-15 — [crew-steward] skill_names.py flagged a name I wrote only to say it was gone (`P
- What: [crew-steward] skill_names.py flagged a name I wrote only to say it was gone (`PlanGroup`), and an example name I made up (`_view_state`) => rule: in a skill, describe a removed name without naming it, and take examples of naming from code that exists.
- Why: skill_names.py reads every backticked name in a SKILL.md as a claim that it exists; the sentence that said a class was gone and an invented example each gave a MISS in the builder-ui digest (run 20261215-151202-8481dd), and a role reading the map would look for both
- How to apply: say what replaced a removed name ("members.py is now `Plan` and `plan_collection`") without writing the old name in backticks, and take every example name in a do-first or rule from a file that holds it (grep it first)
- Rule: Describe a removed name without naming it, and take example names from code that exists
- Source: handoff-rule of run 20261215-151202-8481dd#e1bcdf79ab

## L-245 — 2026-12-15 — [crew-steward] the fold-queue's HOLD note expected the `_keys_only` branch to ch
- What: [crew-steward] the fold-queue's HOLD note expected the `_keys_only` branch to change in W5; reading the code showed `tem_for` now shares that path through `_tem_side`, which the note did not foresee => rule: when settling a HOLD note, read the callers of the held function as they are now, not only the lines the note names.
- Why: - pending
- How to apply: - pending
- Rule: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Source: handoff-rule of run 20261215-182347-40c927#cd2c25e81f

## L-269 — 2026-12-16 — [crew-steward] A note's tuple shape went stale within a day: E-330 said `Shown`
- What: [crew-steward] A note's tuple shape went stale within a day: E-330 said `Shown` has six fields, and W5-plot-outside made it eight; the names check passed both => rule: for each named tuple, dataclass or signature a note states, read its definition line in the code and write its fields from there, not from the note.
- Why: - pending
- How to apply: - pending
- Rule: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Source: handoff-rule of run 20261216-085039-7ea92a#815d85e551

## L-270 — 2026-12-16 — [crew-steward] qa's acceptance-timing said `CPU_LOADED_PCT = 30.0` a day after t
- What: [crew-steward] qa's acceptance-timing said `CPU_LOADED_PCT = 30.0` a day after tests/_timing.py made it min(30, 8 + 200 / CPUs), and the names check passed it; builder-ml's fold-queue note found it => rule: when a note or a digest shows a constant of a shared file (tests/_timing.py, checks/_common.py) changed, grep every role's skills for that constant and list the stale ones for their digests or a mend.
- Why: - pending
- How to apply: - pending
- Rule: Compare every number a skill takes from checks/ or a contract with the current file before the skill states it
- Source: handoff-rule of run 20261216-090152-004eaf#94fdab17f6

## L-274 — 2026-12-16 — [crew-steward] builder-ml's scores-that-can-leak and the archive's L-166 still s
- What: [crew-steward] builder-ml's scores-that-can-leak and the archive's L-166 still sent a probe to qa's e2e `project()` a day after W5-ml-tests gave tests/ml its own `per_wafer(test)`; skill_names.py passed it because `project` still exists in tests/e2 [cut here: 1 of 401 characters] => rule: when a note says a role stopped using a helper, grep the role's skills and its lessons' How for that helper and point them to the replacement.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261216-091356-50fd9f#0389208b22
