## as of
- run 20261222-083239-bf869e
## did
- M17-steward-plot.1 done: builder-plot's 11 loose lessons are placed in skills/plan.json (9 topics, 45 lessons, 0 retired), one new topic public-chart-arguments (L-351, L-352).
- M17-steward-plot.2 done: rebuilt SKILL.md files and the new eval case are written; `--check` is clean.
- L-336 kept: its text does carry a rule ("=> rule (draft, changes R-30)") and rules.md holds that change as approved 2026-12-17. It shares R-30 with L-34; R-30's archive text now names legend names too.
- Filled Why and How of the 11 stubs from their run handoffs; new rules R-248..R-256; builder-plot rules.md at 30 lines (new ones `proposed`).
## checks
- `crew skills builder-plot --plan`: OK. `--check`: OK, every skill complete. `crew skills builder-plot`: 0 loose.
- skill_names.py over builder-plot's skills: 359 names, 0 misses, 0 stale. rule_text_check.py --repo .: OK, 337 claimed lessons match.
- No test run, no window, no product code touched.
## left
- For the main: approve the `proposed` lines of builder-plot's rules.md; the new eval case is not run.
- `crew skills builder-plot` says the list of lesson skills is left out of builder-plot's brief as built now (it gives way first).
## Discovered
- none
## Requests
- none
## Lessons
- docs/lessons.md mixes CRLF and LF between entries, so a script that fills stubs failed on the newer ones => rule: take the line ending from each entry, not from the whole file.
