# crew-builder-ml lessons

Role-level lessons (the repo-wide archive is `docs/lessons.md`, indexed by `lessons.md`). One line each: what went wrong, the rule now followed, the lesson id in the archive when it has one.

- W3-ml-nested-rank: I timed one 30k fold before building but found the DIE-level cost (50 dies x 40, 0.47 -> 6.95 s at first) only through the test => rule: time the few-rows x many-features case as well as 30k before building a selection change.
- W3-ml-nested-rank: a greedy best-of-candidates prune on an honest inner score still overfit (it searched noise subsets) => rule: a step that searches over subsets with the same score it reports needs a fixed order or a held-out check.
- W3-ml-nested-rank: a "smallest k within one SE of the lowest" rule chose k=1 when the lowest was a noisy large k => rule: compare k stepwise against the current choice, not against the grid's minimum.
