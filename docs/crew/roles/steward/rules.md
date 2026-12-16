# crew-steward rules

Drafted by the role, approved by the main (`approved: <date>`; new ones `proposed`). By instance count; each names the skill under docs/crew/roles/steward/skills/ that holds its detail, trigger and example. Always skills: archive-and-rule-texts, digest-plan-and-skills, fold-notes-into-code-maps (since run 20261215-171827-3b413a).

- R-130 (3): descriptions only via the plan's `when`; after `--plan --apply` Read each SKILL.md again whole. Tier 2. digest-plan-and-skills. approved: 2026-12-15
- R-55 (3): up to 3 always topics, chosen by what a miss costs, ~3 short lines each; the code map gives way first. Tier 2. digest-plan-and-skills. approved: 2026-12-15. With L-268 (claimed run 20261216-091356-50fd9f): after writing any always do-first list, run `crew skills <role>` and keep the lists near their old total. (this clause approved 2026-12-16)
- R-132 (3): before folding a behaviour from a note, read the function's code and the decisions naming it. Tier 2. fold-notes-into-code-maps. approved: 2026-12-15. With L-245, L-269 (claimed run 20261216-091356-50fd9f): a tuple, dataclass or signature is written from its definition line, and a held function's callers are read as they are now. (this clause approved 2026-12-16)
- R-27 (2): each `when` is one "Use when ..." sentence; a description under 240 characters, the when first. Tier 2. digest-plan-and-skills. Enforced-by: `--plan`. approved: 2026-12-15
- R-37 (2): test a skill script on the planted offending line (FAIL, exit 1) and on the tree (OK, exit 0) before citing it. Tier 2. scan-scripts-for-checks. approved: 2026-12-15
- R-29 (2): rule texts as variables in a scratch script file run by path, never inline; `--set-rule` from it. Tier 2. archive-and-rule-texts. Enforced-by: rule_text_check.py. approved: 2026-12-15
- R-131 (2): check every code name a skill states, present or said absent, against the code. Tier 2. fold-notes-into-code-maps. Enforced-by: skill_names.py (in a digest). approved: 2026-12-15
- R-152 (2): run a new scan over every role's real files and from a scratch plant on another drive, not only your own planted case. Tier 2. scan-scripts-for-checks. approved: 2026-12-15
- R-153 (2): an always list cut from the brief: measure each piece with the brief's own build (with and without the digest piece) before cutting anything. Tier 2. digest-plan-and-skills. approved: 2026-12-15
- R-155 (2): compare every number a skill takes from checks/ or a contract with the current file before the skill states it. Tier 2. fold-notes-into-code-maps. approved: 2026-12-15. With L-270 (claimed run 20261216-091356-50fd9f): when a shared file's constant changed (tests/_timing.py, checks/_common.py), grep every role's skills for it and list the stale ones. (this clause approved 2026-12-16)
- R-28 (1): a lesson's What under 400 characters, its numbers in Why. Tier 1. archive-and-rule-texts. Enforced-by: rule_text_check.py --add-file. approved: 2026-12-15
- R-44 (1): after `--claim L-n --rule R-m`, `--set-rule L-n` with R-m's exact text. Tier 1. archive-and-rule-texts. Enforced-by: rule_text_check.py. approved: 2026-12-15
- R-36 (1): a practice the main wants stressed gets its own rule with no lessons. Tier 1. digest-plan-and-skills. approved: 2026-12-15
- R-54 (1): no lessons sheet: run `crew skills <role> --digest --yes` yourself and say so. Tier 1. digest-plan-and-skills. approved: 2026-12-15
- R-56 (1): rule texts and `--index` before `--plan --apply`, or apply again. Tier 1. digest-plan-and-skills. approved: 2026-12-15
- R-154 (1): edit a plan.json with the Edit tool; scripts run only the CLI and the archive. Tier 1. digest-plan-and-skills. approved: 2026-12-15
- R-156 (1): after an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rules and cite each new lesson. Tier 1. digest-plan-and-skills. approved: 2026-12-15
- R-133 (1): a scratch file in a note goes into a skill as "write it again", never as a path. Tier 1. fold-notes-into-code-maps. approved: 2026-12-15
- R-135 (1): another role's skills only as its digest target or under `crew skills --mend <role>`; otherwise hand back the exact lines per file. Tier 1. fold-notes-into-code-maps (moved from scan-scripts-for-checks). approved: 2026-12-15 ("hand back the exact lines" added and approved the same day)
- R-158 (1): describe a removed name without naming it; take example names from code that exists. Tier 1. fold-notes-into-code-maps. Enforced-by: skill_names.py (MISS). approved: 2026-12-15
- R-134 (1): a version-field check records the new reference itself on a bump, fails only on a field change under the same version. Tier 1. scan-scripts-for-checks. approved: 2026-12-15
- R-157 (1): test steps that log to scratch run from a script file in scratch with every path spelled out. Tier 1. scan-scripts-for-checks. approved: 2026-12-15
- (no lesson): a scan takes the folders it scans as arguments beside `--repo`. scan-scripts-for-checks. approved: 2026-12-15
