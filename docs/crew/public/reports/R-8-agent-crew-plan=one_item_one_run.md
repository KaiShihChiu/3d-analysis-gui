---
id: R-8
skill: agent-crew
version: 0.37.19
kind: request
severity: cost
fingerprint: agent-crew@0.37.19:plan=one_item_one_run
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-17
---
## Finding
A role runs one plan item at a time (crew plan start of a second is refused) and each item is one run, so several small items of one role become several fresh runs, each reading the rules, lessons, handoff, brief and contracts again. We now put the small items of a role into one dispatch by hand, and the plan cannot say so: the brief names one item, the hand-back review counts the parts of one item, and the others have to be closed by hand. Asked for: (1) a batch: crew plan start A B C for one role (or crew plan batch <role>, which gathers the role's ready items marked small) opens one run whose brief lists every item with its parts; (2) the hand-back says per item what was reached and crew integrate closes each (plan done per item, with --did); (3) crew plan done closes the inbox items it took in: it already prints 'handled E-...  -> crew inbox --set <id> done for each', which is one more command per item (five after one run here): a flag --close-inbox, or closing them by default when every part is reached; (4) crew plan add refuses a title over 160 characters only after the whole command was typed: say the limit in --help.

## Evidence (aggregates only)
one day, 2026-12-17: three one-line fixes of two roles ran as three runs; later runs carried 2 to 5 inbox items each, closed by 2 to 5 separate crew inbox --set calls; one plan add refused for a 198-character title

## Repro
crew plan start W-a (role qa), then crew plan start W-b (role qa): refused, one running item per role
