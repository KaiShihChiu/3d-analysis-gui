## as of
- run 20261219-102039-ace2bb (written by the hook at the hand-back)
## did
- M12-steward-digest: placed builder-ui's 10 loose lessons in docs/crew/roles/builder-ui/skills/plan.json, no new topic, nothing retired, always topics unchanged (three). L-447 into the settle/timing rule of tk-stays-responsive-under-jobs; L-427 into the first rule of layout-fits-1280; L-435 as a new rule in process-pool-and-os-calls; L-425, L-426, L-436 as one new rule in tables-and-results-from-data-and-ml; L-437 with L-446 and L-440 with L-441 as two new rules in ui-code-map.
- Rewrote the `when` of process-pool-and-os-calls (now names pooled functions and image readers, under 240 characters) and of tables-and-results-from-data-and-ml (names load notes, row counts from ml and the real-object proof, under 240).
- Wrote the new rules into the five SKILL.md files (Why, Example, Lessons) and added a hand-back line to tables and ui-code-map.
## checks
- `crew skills builder-ui --plan`: OK plan, 8 topics, 150 lessons, 0 retired (after cutting two `when` texts under 240 characters). `--plan --apply` added the lessons to the five topics' references.
- `crew skills builder-ui --check`: "OK lesson skills: every one is a complete skill"; `crew skills builder-ui`: 150 lessons, 150 in a skill, 0 loose.
- Code names in the new rules checked by grep: `SiteImages`, `size_of` (semlab/ui/siteimage.py), `ImgFeatFolders` (tests/ui/test_imgfeat.py), `LazyJobTest(_SumExTests, _Two)` (tests/ui/test_lazy_images.py).
## left
- All 10 lessons are stubs: the Whys of the new rules come from the What only and say so. The Examples of L-425, L-426 and L-435 are generic (what to print or count, not a line of code read); replace when the archive fills them, then `--plan --apply` again.
- No eval case or grader added for the new rules; rules.md of builder-ui not changed.
- layout-fits-1280, ui-code-map and widget-subclass-and-close are named in nearly every run but the three always slots are taken; left as it is.
## Discovered
- none
## Requests
- none
## Lessons
- I put a new rule into layout-fits-1280 and the plan failed by one rule over 15 (also in tables) => rule: count a topic's rules before adding one, and merge the new lesson into the nearest existing rule first.
