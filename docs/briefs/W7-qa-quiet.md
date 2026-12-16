# W7-qa-quiet: the stall budgets on a quiet machine, and one mark to remove

For qa, plan item W7-qa-stall-ab (answers E-457). Nobody else of the crew runs while you do
this: the machine is yours. The owner wants the branch merged to main after this; a red or an
unjudged budget stops the merge, so say plainly which it is.

## 1. The mark that is now wrong

`tests.e2e.test_placed_fixture.PlacedInTheWorkspaceTest.test_folders_proposed_their_csv` is an
expected failure naming builder-data. builder-data fixed it in W8-data-placement
(`_reguess_folders`; integrated, its check green: 375 tests). The test is now an unexpected
success and `checks/qa.py` would be red. Remove the mark, run the module, say what it reads.

## 2. Two readings that were never judged

Every full UI check of today ran with the CPU over the quiet line (20.5 %), so these read
"not shown". The last one (the integration of W7-ui-fit-and-radius, 252 tests OK):

- `tests.ui.test_tabs.StallWithRealJobsTest`: p99 69.9 ms, max 113.5 ms, 11 ticks over 50 ms,
  1 over 100 ms (CPU 29/29 %). On a quiet machine before the tab stack (W6-ui-after-scope, four
  runs): p99 24.2, 22.3, 21.9, 26.8 ms; max 50.3, 41.7, 63.2, 67.9 ms; all met.
- `tests.ui.test_tabs_e.TabsETest.test_three_jobs_and_30_switches`, "Tk stall with the
  switches": max 1730 ms (CPU 27/24 %). Before: 130, 120, 90, 125 ms on a quiet machine;
  105, 109, 88, 98 ms under load today. 1730 ms is not load-shaped; find out whether it comes
  back and what the tick was doing if it does.

What to do:

- Say what the machine is doing first (the per-process CPU over a few seconds). OneDrive was
  seen holding about one core of 16 at 23:10; that is the owner's and is not to be stopped. If
  the quiet line cannot be reached, say so with the reading and give the numbers anyway.
- Run each of the two tests alone, five times, with `SEMLAB_BUDGET_LOG` set, nothing else of
  yours running. Give every p99 / max and the verdict word of each run.
- The tree before the tab stack no longer exists (the run's scratch folder went at the
  integration). Do not rebuild it: the budget (p99 under 50 ms, never over 100 ms) is the
  judge, and the four quiet readings above are the reference.
- Then `checks/builder-ui.py` whole, once, alone; give its BUDGET lines as printed.

## 3. Your own check

`checks/qa.py` green on the tree as it is (W7-ui-fit-and-radius and W8-data-placement are
integrated; nothing is committed since 68a8fbb).

## Done when

- the mark is gone and `checks/qa.py` is green, with its summary line;
- for each of the two tests: five alone readings and one sentence: met, missed, or not judged
  and why;
- if a budget is missed on a quiet machine: a request to builder-ui with the readings and what
  the slow tick was doing (the test's own report, or a probe), not a loosened budget and not a
  skip.

Windows of tests stay in the background as always (the owner works on this machine).
