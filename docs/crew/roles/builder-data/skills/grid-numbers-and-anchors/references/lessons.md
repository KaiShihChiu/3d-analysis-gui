# Lessons behind lessons-builder-data-grid-numbers-and-anchors

## L-108 — 2026-12-15 — [crew-builder-data] The first anchored search built an anchor (np.median, datacl
- What: [crew-builder-data] The first anchored search built an anchor (np.median, dataclasses.replace) for each of 900 candidates and cost +14 ms (40 %); caching each series' coordinates once brought it to +1-3 ms => rule: per-candidate work in the search is computed per series and reused, and benched against the old path (origin NaN) before hand-back
- Why: building an anchor (np.median, dataclasses.replace) for each of 900 candidates cost +14 ms (40 %) per search; caching each series' coordinates once (`coords_of` in search_alignment) brought it to +1-3 ms (run 20261215-021324-531f81)
- How to apply: compute what depends only on the series once per series and reuse it per candidate; bench the search against the old path (grid origin NaN) before hand-back
- Rule: Compute per-candidate search work once per series and bench it against the old path
- Source: handoff-rule of run 20261215-021324-531f81#3a8d8cfd0b

## L-109 — 2026-12-15 — [crew-builder-data] A frozen spec used as a dict key would have merged two wafer
- What: [crew-builder-data] A frozen spec used as a dict key would have merged two wafers whose specs have equal numbers but different anchors => rule: when a dataclass field is kept out of equality, group by its full serialisation (`to_json()`), never by the object
- Why: `AlignmentSpec.anchor` is `field(compare=False)`, so two specs equal in numbers but anchored at different places compare and hash alike; used as a dict key they would have merged two wafers (run 20261215-021324-531f81)
- How to apply: when a dataclass field is kept out of equality, group by the full serialisation (`spec.to_json()`, as `dataset._by_spec` does), never by the object
- Rule: Group by to_json() when a dataclass field is kept out of equality, never by the object
- Source: handoff-rule of run 20261215-021324-531f81#60a7ad2302
