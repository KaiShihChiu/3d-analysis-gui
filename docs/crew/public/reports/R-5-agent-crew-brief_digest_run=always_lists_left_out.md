---
id: R-5
skill: agent-crew
version: 0.37.19
kind: defect
severity: friction
fingerprint: agent-crew@0.37.19:brief_digest_run=always_lists_left_out
reporter: 3d-analysis-lab
approvedBy: pending
status: draft
date: 2026-12-15
---
## Finding
In a digest run the steward's always do-first lists get 126 of their 890 characters (0 of 8 lines): the digest brief (2,476 characters) is never left out and, when room is handed back, brief.py serves rules, playbook, then handoff, and the always lists last. In a run without a digest they fit whole. Asked: serve the always lists before the handoff, or count the digest brief in the shares.

## Evidence (aggregates only)
Measured once by the steward role of one crew on agent-crew 0.37.19 with the tool's own brief builder: brief 8,878 of 9,000 characters, rules 1,014, handoff 1,918. Seen in two digest runs of that role.

## Repro
(none yet: add a fake-CLI test id or a single command)
