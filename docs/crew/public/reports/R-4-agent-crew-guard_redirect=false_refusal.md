---
id: R-4
skill: agent-crew
version: 0.37.19
kind: defect
severity: friction
fingerprint: agent-crew@0.37.19:guard_redirect=false_refusal
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-15
---
## Finding
The PreToolUse guard refused two shell forms that write nowhere outside the role's paths: an angle-bracket word such as <role> inside a quoted argument was read as a redirect, and a redirect to a quoted variable path whose variable points into the run's scratch folder was refused.

## Evidence (aggregates only)
Reported by the steward role of one crew on agent-crew 0.37.19: the quoted angle-bracket word once, the variable path twice in one run. Not counted beyond that.

## Repro
`echo "say <role> here"` as one Bash call of a role (expected: it runs, nothing is written; got: refused as a redirect outside the role's paths)
