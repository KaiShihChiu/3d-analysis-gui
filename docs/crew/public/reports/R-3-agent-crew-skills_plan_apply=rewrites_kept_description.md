---
id: R-3
skill: agent-crew
version: 0.37.19
kind: defect
severity: friction
fingerprint: agent-crew@0.37.19:skills_plan_apply=rewrites_kept_description
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-15
---
## Finding
crew skills <role> --plan --apply rewrites the description of a kept SKILL.md, so a Write planned from a read before the apply is refused as stale; the role must read every kept SKILL.md again after the apply. Once, a re-read of only the first 5 lines let a whole-file Write through.

## Evidence (aggregates only)
Reported by the steward role of one crew on agent-crew 0.37.19: the refused Write in 3 digest runs (one of them on three files) and one more note; the 5-line re-read once. Not counted beyond that.

## Repro
`crew skills <role> --plan --apply` on a role with a kept SKILL.md, then compare that file's description line with the one read before the apply (got: rewritten, so a Write prepared before the apply is refused as stale)
