# crew-builder-plot rules

Drafted by the steward from the role's lessons (digest of run 20261214-223121-d014ea), for the main to approve (approved rules carry `approved: <date>`). Ordered by instance count in `lessons.md`; each names its rule there, its lesson skill, its tier and what enforces it.

- R-4 (2): look at both ends of scale, the small page and the largest factor, after tuning either one. Skill: export-and-look. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-12 (1): after any drawing change, export the gallery (`python -m semlab.plot --export`) and look at every PNG. Skill: export-and-look. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-32 (1): when a painter feature is first used for real, compare the PNG geometry with the canvas. Skill: export-and-look. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-18 (1): measure text only through the chart's cached text width. Skill: chart-text-and-labels (`scripts/text_scan.py`). Tier 1. Enforced-by: none (the scan is ready as a check step). Now a step of checks/builder-plot.py (D-20). approved: 2026-12-14
- R-33 (1): resolve font families against tkfont.families() and assert the drawn family in a test. Skill: chart-text-and-labels (`scripts/text_scan.py`; tests/plot/test_plotsize.py `FontFamilyTest`). Tier 1. Enforced-by: none. Now a step of checks/builder-plot.py (D-20). approved: 2026-12-14
- R-30 (1): cut long labels in the middle. Skill: chart-text-and-labels. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-19 (1): never change a colour that encodes a value. Skill: marks-at-density-and-size. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-10 (1): rasters on a canvas are opaque RGB with the background painted in. Skill: marks-at-density-and-size. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-35 (1): cap any mark that grows with the factor at half the neighbour gap. Skill: marks-at-density-and-size. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-31 (1): above the size where each row can be read, draw an overview and let hover name the row. Skill: marks-at-density-and-size. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-11 (1): time and capture drawing in a mapped, cloaked background window (D-18), never withdrawn, never off screen. Skill: timing-a-drawing. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-34 (1): time every drawing change at the largest size factor as well as at the reference. Skill: timing-a-drawing. Tier 1. Enforced-by: none. approved: 2026-12-14
- Without a lesson yet (main's look at the real app found the serif text): look at the charts inside the real application on sample_data, not only the gallery. Skill: export-and-look. approved: 2026-12-14
