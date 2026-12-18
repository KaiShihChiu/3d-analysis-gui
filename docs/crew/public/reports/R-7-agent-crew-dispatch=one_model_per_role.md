---
id: R-7
skill: agent-crew
version: 0.37.19
kind: request
severity: cost
fingerprint: agent-crew@0.37.19:dispatch=one_model_per_role
reporter: 3d-analysis-lab
approvedBy: main
status: open
date: 2026-12-17
---
## Finding
crew.json gives a role one model, so a one-line fix and a new algorithm run on the same (costly) model. The launch guard does let the Agent call's own model through (checked: crew-steward and crew-qa started with model sonnet while their role is opus), but nothing in the crew says so, plans it or records it. Asked for: (1) a size or model on the plan item: crew plan add <id> --model sonnet (or --size small), and crew plan start prints 'dispatch crew-<role> with model <m>'; (2) the run record keeps the model the run really used, and crew status and crew health split tokens by model; (3) a line in the skill's CLAUDE.md: small fixes (a mark removed, one argument passed, a wording or polish fix, a one-file bug, a lesson digest) go on the cheaper model, the role's own model stays for design-heavy work; (4) the digest-due stop is the commonest small run: let crew skills <role> --digest name the cheaper model for the steward run it asks for.

## Evidence (aggregates only)
one day, 2026-12-17: nine opus dispatches reported about 2.09 M subagent tokens; three tiny fixes sent as three fresh opus runs about 370k; a lesson digest of 11 lessons on sonnet: 64k tokens, 77 s, crew skills --check clean, integrated: passed

## Repro
crew plan add X --role qa --title t --model sonnet: no such option today; the Agent call with model sonnet on crew-qa is accepted by the launch guard and leaves no trace of the model in crew status
