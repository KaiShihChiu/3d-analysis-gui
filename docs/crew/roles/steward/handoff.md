## as of
- run 20261215-070604-211ab4 (written by the hook at the hand-back)
- 2026-12-15, builder-ui digest (the hook writes the run id)

## did
- Filled Why/How of builder-ui's 13 stubs in docs/lessons.md from their 3 source handoffs (.claude/crew/.state/handoffs/20261215-034331-9bc012, -045803-5c279a, -054934-e2478c). Rule texts set from scratch `setrules.sh` (one variable per rule), then `--index`, all before the apply.
  - Joined existing rules (exact text): L-128 to R-74, L-150 to R-52, L-147 to R-48.
  - New rules: R-90 (L-142, L-149), R-91 (L-129, L-140), R-92 (L-130), R-93 (L-139), R-94 (L-148), R-95 (L-131), R-96 (L-141), R-97 (L-132).
- plan.json: 8 topics, 48 lessons, none retired. One `--plan --apply`: 1 new topic, 4 kept topics with lessons added, 3 unchanged.
- Topics, and where each new lesson went:
  - tests-stay-off-the-owners-desktop (always): unchanged.
  - edit-and-prove-a-change (always):
    - L-150 joins L-87 in "copy every file a scripted edit touches to scratch first, even for one line";
    - new rule "make the walk check itself": L-142, L-149;
    - grader 04 added.
  - layout-fits-1280:
    - L-128 joins L-102 and L-110 (read every chart at both sizes);
    - L-132 joins L-73 (one-line note under a chart, a hidden chart's row at weight 0).
  - tk-stays-responsive-under-jobs:
    - L-147 joins L-72 (a result that lands on a hidden tab is drawn after on_show);
    - new rule on debounce, release and throttle: L-129, L-140;
    - grader 03 added, and the prompt now has a hidden-tab case.
  - widget-subclass-and-close (when widened to callbacks, canvas images and tab build). New rules:
    - e=None callbacks: L-148;
    - blank a hidden canvas image: L-139;
    - reads at build through when_ready: L-130;
    - grader 03 added.
  - config-and-columns-sent-to-ml (new): L-131 and L-141, with an eval case (prompt, case.yaml, 2 graders).
  - process-pool-and-os-calls: no lesson added. Its triggers were too broad (named 7 of 7, by path jobs.py, OPENBLAS_NUM_THREADS and spawn), so I narrowed them:
    - dropped the jobs.py path and the keywords spawn, OPENBLAS_NUM_THREADS, multiprocessing and `__main__`;
    - added `_get_pool`, `_init_worker`, mp_context, argtypes and mapcall.py;
    - the when now says why to open it ("mistakes there hang or fail with no error").
  - ui-code-map: unchanged in the plan apart from a new Images rule, and the map was updated.
- Always topics: still tests-stay-off-the-owners-desktop and edit-and-prove-a-change. My approved R-55 allows two.
  - Gave way: layout-fits-1280, tk-stays-responsive-under-jobs, widget-subclass-and-close and ui-code-map. The listing suggested "always" for each of them.
  - Why these two stay: the walk and the scratch copy are enforced by nothing and are needed in every run, and a window shown on the owner's desktop cannot be taken back.
  - The others are named by their triggers in almost every run anyway, and the stall test is in the check.
  - Main can flip tk-stays-responsive-under-jobs to always in plan.json for W3-ui-tabs-f, whose section 0 is the stall test. To stay within two, one of the two would then have to give way.
- ui-code-map, from inbox E-178, E-191 and E-206 (Experiments record, Images tab, plot and interface size, D-34/D-36/D-37 in the window): every name was checked against the code. Scratch `names.py` ran over 26 files and found 3 misses, each settled:
  - "export" is `export_job`; the map uses the real job names `list_job` .. `settings_job`;
  - `fold_channel` lives in semlab.data and is called from tabs/images.py, so the map says that;
  - `report_callback_exception` is not set anywhere: it is the lesson's proposal, not code. The map and widget skill say "no report_callback_exception is set".
  - Further greps confirmed the names I added beyond the inbox:
    - `image_feature_set` in semlab/ml/experiments.py;
    - `_settings_lines`, and `settings_job` read by Load settings;
    - view "reference" and "prune_note";
    - LatencyTest, ImagesApp, `THUMBS_EVERY_MS` and `PHOTO_RECENT`.
- builder-ui rules.md: 29 lines by instance count.
  - Approved single-instance rules of one skill now share a line.
  - R-90..R-97 are marked "proposed".
  - R-52 and R-48 gained a clause from their new lessons ("one line included"; "a result that lands on a hidden tab is drawn after on_show").
- Main's stall-test rule: no lesson says it, so I wrote no rule for it.
  - L-147 records the events in its Why: check2 failed, max 41 ms run alone twice, check3 and check4 passed, then it failed at integration on a quiet machine.
  - L-147's rule is about drawing a hidden tab's result. L-16 (R-1) gives a 2x margin, which the test did not have.
  - The tk skill's L-16 example now says that a test at its limit has no margin, which is all the lessons carry. "Run a timing test at its limit several times and give every run's number" is not in any lesson; main files it.

## checks
- `crew skills builder-ui --plan`: "OK plan: 8 topic(s), 48 lesson(s), 0 retired". Then one `--plan --apply`.
- `crew skills builder-ui --check`, first run: ui-code-map Do first had 8 items. After the fix: "OK lesson skills: every one is a complete skill".
- `crew skills builder-ui`: "48 lesson(s), 48 in a skill, 0 loose". Both always skills say "in the brief of every run". The process-pool notes are from earlier runs, before the trigger change.
- `python -I checks/steward.py` (the rule-text step): "OK rule texts: 127 claimed lesson(s) match their rule", 23 lessons wait for a digest (other roles' and my own L-118, L-119, L-125, L-138), "OK (steward)". `rule_text_check.py --repo .` gave the same OK.
- No test suite was run, nothing opened a window, and nothing under semlab/plot was read.

## left
- R-90..R-97 wait for main's approval. R-52 and R-48 have their widened text.
- process-pool-and-os-calls' new triggers are unmeasured until builder-ui runs again.
- config-and-columns-sent-to-ml and the new graders have not been run (`crew skills builder-ui --eval <topic>`).

## Discovered
- `crew skills <role> --plan --apply` on a kept topic whose plan rule headings changed only appends the lessons to references. The SKILL.md headings and text are the steward's to rewrite by Edit. `--check` does not compare headings with the plan.

## Requests
- to main: approve or strike R-90..R-97 in docs/crew/roles/builder-ui/rules.md, and confirm the widened R-52 and R-48 texts => done when: each carries `approved:` or is struck.
- to main: close inbox E-178, E-191 and E-206. They are folded into ui-code-map, each name checked against the code => done when: `crew inbox` no longer lists them.
- to main: R-52 (copy to scratch before a scripted edit) recurred after it was taught (L-87, then L-150). Consider a guard that refuses a shell command writing a file under semlab/ui, semlab/runtime or tests/ui unless `<scratch>/bak/` holds a copy => done when: a guard exists or main declines it in decisions.
- to main: no lesson carries "a timing test at its limit is run several times before it is called passing, and the handoff gives every run's number" => done when: main files it as a lesson or a rule of its own for builder-ui.
- to builder-ui: `semlab/ui/app.py` sets no `report_callback_exception`, so an exception in a Tk callback passes every test (L-148) => done when: the App records Tk callback errors into `App.errors` with the callback's name, and a test with a raising `tag_bind` callback asserts it.

## Lessons
- My names check of the inbox and the lessons found `report_callback_exception`, named in L-148's rule as if it existed, nowhere in the code; written into the skill as is, it would have sent the role looking for a hook that is not there => rule: check every code name of a lesson's rule and How against the code too, not only the inbox's, before a skill states it as fact.
