---
id: R-2
skill: agent-crew
version: 0.37.19
kind: defect
severity: friction
fingerprint: agent-crew@0.37.19:skills_plan_apply_keeps_old_headings
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-15
---
## Finding
crew skills <role> --plan --apply on a kept topic whose plan rule headings changed only appends the new lessons to the topic's references; the SKILL.md headings and text stay as they were and must be rewritten by hand with Edit. crew skills --check does not compare the SKILL.md headings with the plan, so the mismatch passes unseen. Expected: --apply says which kept topics have headings that differ from the plan, and --check fails or warns on them.

## Evidence (aggregates only)
Seen by the steward role in one digest run (2026-12-15) on agent-crew 0.37.19.

## Repro
`crew skills <role> --plan --apply` after changing a kept topic's rule headings in plan.json, then `crew skills <role> --check` (expected: the differing headings are said; got: passes)
