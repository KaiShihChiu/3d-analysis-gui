---
id: R-6
skill: agent-crew
version: 0.37.19
kind: request
severity: cost
fingerprint: agent-crew@0.37.19:resume=advice_after_run_opened
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-17
---
## Finding
crew resume opens the run record first and only then prints its cost note (K3711): the warm qa instance was idle 53 min at 345k context, the note put a resume at about 414k tokens of cache rewrite and 1.44 of a fresh run's cost, and by then run 20261217-103140 existed and had to be abandoned by crew retire before a fresh run could start (the launch guard refuses a spawn while a warm instance is kept). Asked for: (1) the same measure before anything is opened: crew resume <role> --dry, and the verdict (resume | fresh) on the role's line in crew status and in the output of crew plan start; (2) when the measure says fresh is cheaper, crew resume does not open a run unless --anyway is given, and says the one command to use instead; (3) one step for the fresh path: crew retire <role> --fresh, or the launch guard lets a spawn through and retires the warm instance itself when that instance is cold by the crew's own measure; (4) the owner's rule we now follow, for the skill's CLAUDE.md: a follow-up to work handed back minutes ago goes to the warm instance, anything after the cache went cold goes to a fresh run.

## Evidence (aggregates only)
one session, 2026-12-17: 6 warm instances kept, peaks 75k to 365k; the one resume tried was advised against after its run was opened; 1 run abandoned

## Repro
crew resume qa (with a warm instance idle over 5 min and a context over 200k): the cost note follows the line that opens the run
