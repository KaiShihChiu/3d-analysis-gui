# builder-data W2-data: Build semlab.data: loaders, positions, alignment search, modelling table, workspace

Read, in this order: `docs/requirements.md`, `docs/spec/architecture.md`, `docs/spec/contracts.md`
section 1 (your whole public API), `docs/spec/data-formats.md`. The contract is exact on purpose:
`builder-ui` is writing calls to your functions right now without seeing your code. If a signature
cannot work, keep the call shape, implement the nearest thing, and write the difference under
`## Requests` in your handoff as `- to main: <what differs> => done when: contracts.md says the same`.

## What matters most

The alignment search (contracts 1.5) is the heart of the product and the owner described it in their
own words (requirements section 2, second message): rows and columns from physical positions, TEM
forward and reversed, every offset when the lengths differ, best R2. Get its edge cases right before
anything else is polished: a missing point leaves a gap and never shifts a series; scoring across dies
centres per die; too few pairs is reported, not ranked.

## Rules of the area

- No tkinter anywhere under `semlab/data/` (your check fails on it). No import of `semlab.ml`,
  `semlab.plot`, `semlab.runtime` or `semlab.ui`.
- Python 3.8 and the pinned packages only; run everything with `.venv/Scripts/python.exe`.
- Vectorise with pandas and numpy: these functions run in worker threads beside a live Tk loop, and a
  Python loop over rows stalls the window through the GIL. A loop over dies or candidates is fine; a
  loop over rows of a 200,000-row frame is not.
- sqlite: WAL, one connection per thread, the schema of `architecture.md` section 3 as written.
- Tests are `unittest` under `tests/data/` (a package: add `__init__.py`). qa is writing the shared
  fixture generator at the same time, so build the small frames your tests need inside the tests,
  following the geometry of `data-formats.md` section 4 (a helper module in `tests/data/` is fine).

## Items

1. `errors.py`, `schema.py`, `semcsv.py`: roles, sniffing, `load_sem_csv` with `-999` as missing, chunked
   reading with cancel and progress, the awkward cases of `data-formats.md` section 4.
2. `features.py`: `expand_careareas`, `location_groups`, `add_local_coords` (the pitch estimate and its
   refinement), `position_grid`, `feature_points`, `die_aggregate`, `series_table`.
3. `tem.py`: every TEM csv shape of `data-formats.md` section 2, the mapping guess, the grid and long
   conversions.
4. `align.py`: `search_alignment` and `alignment_pairs` exactly as contracts 1.5, with tests for forward,
   reversed, TEM shorter (offset +1), TEM longer (offset -1), one value per die, a die with a missing
   point, a die with a missing structure, `slope_sign`, and the messages.
5. `dataset.py`: `build_model_table`, `join_site_features`.
6. `images.py` and `cache.py`: names, wafer guess, loading 8-bit and 16-bit tiff, thumbnails, the table
   cache with atomic writes.
7. `store.py`: `Workspace` with every method of contracts 1.8, safe from several threads at once (a
   test that scans and reads from two threads).
8. `semlab/data/__init__.py` re-exports the public names of contracts section 1.

## Done when

- `checks/builder-data.py` passes (static scan and `tests/data`).
- A 200,000-row csv with 40 columns loads in under 5 s and from the cache in under 1 s (a test prints
  the two times; it may skip the assertion on a slow machine but must print them).
- Your playbook (`docs/crew/roles/builder-data/playbook.md`) says how to verify the area, and your
  handoff lists every place where you could not follow the contract.
