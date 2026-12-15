# builder-data W2b-data-600: Make semlab.data right and fast at 600 positions per die and 50 dies

Your W2-data run was integrated and passed, and your requests were accepted into
`docs/spec/contracts.md` (look for "Accepted as built" in sections 1.2 and 1.5), with one exception that
is this run's first item: the automatic grid tolerance.

Since you started, the owner said two things (decisions D-7 and D-8, in your brief):

- One die holds **600 structures** and there are **50 dies**. A measurement on less does not count.
  `docs/spec/data-formats.md` section 4 now has a preset named `real` at that scale, with group A laid
  out two ways (20 rows by 30 columns, and 1 row by 600 columns), and `docs/spec/contracts.md` section
  1.5 has a paragraph headed **Scale** with the budgets.
- In the current data one die is one field of view: one `SITE` per die.

## Items

1. **Automatic grid tolerance.** Your rule (2 % of the larger span for both axes) fixed the single
   column but merges the line layout: 600 positions 0.015 apart over a span of 9 give a tolerance of
   0.18. `contracts.md` section 1.3 now specifies a gap-based rule (flat axis, gap split, no split).
   Implement it, and test it on every shape that paragraph lists: 20 by 30, 1 by 600, 2 by 6, 4 by 1,
   1 by 1, each with and without jitter, pooled over 50 dies and for a single die. If the rule as
   written fails a shape, fix the rule, keep the shapes, and say what you changed.
2. **Alignment search at scale.** Extend `tests/data/synth.py` to the `real` geometry and its TEM cases
   (24 structures on row 7 columns 3..26; the same reversed; 14 on column 11 rows 2..15; 34 with two
   invented values each side of row 7; 80 at positions 200..279 of the line; all 600 of the line for
   all 50 dies). Each must return the expected spec. Make the search vectorised over dies and offsets
   as section 1.5 **Scale** says, with `by_die` from the same sums, and add `n_candidates` and its
   message. Print the time of each case and assert the budgets (500 ms; 2 s for 600 against 600).
3. **Degrees of freedom.** With centring per die, a die with k pairs contributes k - 1 free values, so
   short overlaps score high by construction (you found the k = 2 case). Measure it: for the grid
   case, report the R2 of the best *wrong* candidate at 3, 4, 6, 12 and 24 pairs per die on data with
   no true relation. If wrong candidates reach high R2 at small k, say so in the handoff with the
   numbers and propose the remedy (an adjusted R2, or a higher minimum); do not change the ranking
   score without the main session's word.
4. **Modelling table at scale.** `build_model_table` on the line layout with all 30,000 TEM values in
   under 3 s; `add_local_coords`, `location_groups`, `expand_careareas` (pivot, two care areas) on the
   66,000-row `real` frame, each timed and printed.
5. **One site per die.** A test that the table's `SITE` is the die's site and `site_conflicts` is 0 on
   such data, and still right on data with two sites per die.

## Done when

- `checks/builder-data.py` passes with the new tests, inside its 300 s limit.
- The handoff gives every timing as printed, the numbers of item 3, and says plainly if a budget is not
  met and why.
