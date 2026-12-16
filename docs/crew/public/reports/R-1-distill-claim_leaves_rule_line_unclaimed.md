---
id: R-1
skill: distill
version: 0.1.9
kind: defect
severity: friction
fingerprint: distill@0.1.9:claim_leaves_rule_line_unclaimed
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-15
---
## Finding
distill-runner.py --claim L-n --rule R-m records the claim in the index but leaves the lesson's own Rule: line as 'unclaimed', so the lessons sheet still lists the lesson as unclaimed and the two disagree. Running --set-rule L-n '<the rule's exact text>' afterwards makes both agree. Expected: --claim writes the lesson's Rule: line too, or the sheet reads the index.

## Evidence (aggregates only)
Reported by the steward role from one digest run (2026-12-14) on distill 0.1.9. How many claims of that run it touched was not counted.

## Repro
`distill-runner.py --claim L-n --rule R-m` on an unclaimed lesson, then read the lesson's Rule: line in docs/lessons.md (expected: it names R-m; got: left unclaimed)
