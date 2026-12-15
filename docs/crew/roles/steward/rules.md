# crew-steward rules

Drafted by the role, approved by the main (approved rules carry `approved: <date>`). Ordered by instance count; the skill under docs/crew/roles/steward/skills/ that teaches each is named.

- R-27 (2): every plan `when` is one "Use when ..." sentence, also for always topics; a description stays under 240 characters with the when first. Trigger: editing a plan.json. Tier 2. Skill: digest-plan-and-skills. Enforced-by: `crew skills <role> --plan` (the when). approved: 2026-12-15
- R-37 (2): test every skill script on the exact offending line planted in scratch (FAIL, exit 1) and on the tree (OK, exit 0) before citing it. Trigger: a new scan. Tier 2. Skill: scan-scripts-for-checks. approved: 2026-12-15
- R-28 (1): a lesson's What under 400 characters, the numbers in its Why. Trigger: a file for `--add`. Tier 1. Skill: archive-and-rule-texts. Enforced-by: `scripts/rule_text_check.py --add-file` (draft only). approved: 2026-12-15
- R-29 (1): set every lesson of one rule from a script variable holding its exact text. Trigger: `--set-rule`. Tier 1. Skill: archive-and-rule-texts. Enforced-by: `scripts/rule_text_check.py`. approved: 2026-12-15
- R-44 (1): after `--claim L-n --rule R-m`, `--set-rule L-n` with R-m's exact text. Trigger: `--claim`. Tier 1. Skill: archive-and-rule-texts. Enforced-by: `scripts/rule_text_check.py`. approved: 2026-12-15
- R-36 (1): a practice the main wants stressed gets its own rule with no lessons. Trigger: the main names a practice. Tier 1. Skill: digest-plan-and-skills. approved: 2026-12-15
- R-54 (1): a missing lessons sheet: run `crew skills <role> --digest --yes` yourself and say so. Trigger: digest start. Tier 1. Skill: digest-plan-and-skills. approved: 2026-12-15
- R-55 (1): at most two always topics of about three short do-first lines; `crew skills <role>` after the apply. Trigger: `always` in a plan. Tier 1. Skill: digest-plan-and-skills. approved: 2026-12-15
- R-56 (1): rule texts and `--index` before `--plan --apply`, or apply again. Trigger: a digest. Tier 1. Skill: digest-plan-and-skills. approved: 2026-12-15
- (no lesson): a scan takes the folders it scans as arguments beside `--repo`, so one role's check never reads another role's files. Trigger: a scan used by a check. Skill: scan-scripts-for-checks. approved: 2026-12-15
