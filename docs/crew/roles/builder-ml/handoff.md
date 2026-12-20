## as of
- run 20261221-005639-093b6d (written by the hook at the hand-back)
- 2026-12-21
## did
- **W14-ml-grid-memory** (part .1, E-645): done. `refine_positions` kind grid (`semlab/ml/refine.py`) keeps no padded copy and no per-site FFT cache to the end of the call. Each pass over the sites (the mean at level 2, then each round) reads the image (`image_of`), pads it, matches, adds the next mean's patches on the same image, and drops it. The FFT caches of all sites together are held only within one `_Matcher.CACHE_BYTES` (400 MB, shared; sites in order take it while it lasts), else a round makes them again.
- Also made the search-region build faster, same sums per position: `_chunk` works in blocks of `SUB` = 4 positions (cache-sized; the floor from the chunk's largest square, as before), and `_patches` makes its coordinates in place once. Together this pays for the rebuild.
- Results identical to the last bit (refined_px, match, found, mean image, settle) at 1, 30 and 90 sites against the old code (np.array_equal, True for all five).
- Probe (scratch, simulated 2000 x 2000 uint16, 625 positions, pitch 80, function images, one process per count, peak working set via ctypes GetProcessMemoryInfo; psutil is not in .venv):
  - before: 1 site 305 MB, 30 sites 3051 MB, 90 sites 8734 MB; per site 1.09 / 1.01 / 1.03 s (alone).
  - after: 1 site 274 MB, 30 sites 576 MB, 90 sites 579 MB; per site 1.14 / 1.15 / 1.18 s. Peak at 90 = 1.0 x the peak at 30.
  - A/B back to back, 12 sites, function images: before 0.99, 0.99, 1.02 s per site; after 1.10, 1.14, 1.13 s (+11 to +14 %). Same, images given as arrays (no read): before 0.97, 0.97, 0.96; after 0.90, 0.90, 0.94 (-4 to -7 %). So the whole time difference is the two extra reads of each function image per site (rounds = 2: 3 reads, was 1); my probe's read costs 0.08 s each (it makes 4 M noise values), a file read is another number. Timings taken while builder-data ran its tests (CPU shared), the A/B pairs alternating in one session. The 10 % limit is therefore met only when an image is in memory or reads in under about 0.05 s; with the probe's 0.08 s read it is missed by 1 to 4 points.
- Test `tests/ml/test_refine_memory.py` (3 tests, about 3 s): weakrefs to every padded image (none alive when the next is made, none after; 24 made for 8 sites), the caches of 8 sites within a 2.5-site budget (2 cached, bytes held under the budget), and results identical with cache none vs all kept. Changed `tests/ml/test_refine.py` `LazyImagesTest`: reads are now `sites * (1 + rounds)` (it pinned one read per site).
## checks
- `.venv/Scripts/python.exe -B -m unittest tests.ml.test_refine_memory tests.ml.test_refine`: first run 1 failure (the old read-count assert, changed); after the change the full check covers both.
- `.venv/Scripts/python.exe checks/builder-ml.py`: exit 0; printed `OK (builder-ml)`, `OK loop linalg scan: 23 file(s), no linalg or dot call inside a loop`, `OK groupby scan: 23 file(s), 0 finding(s)`, `Ran 356 tests in 513.286s` (builder-data's suite beside it). `[refine timing]` 0.61 to 0.68 s of 2 s.
- Probe lines as printed: see the numbers under did (one line per count, kept in the scratch folder).
## left
- The time per site with a function image rises by the extra reads (one per round) and by the rebuilt FFT build; if the owner's file read is slow, the way to avoid it is a larger budget (more memory) or a UI that hands arrays; not done, not asked.
- semlab.ui callers (placing_jobs) read each ImageFile 1 + rounds times now; `tests/ui/test_lazy_images.py` passes no count of it, not run by me.
- Seeds other than the probe's one not run; the bit-equality is by the whole arrays at 3 sizes.
## Discovered
- `semlab/ml/refine.py`: `refine_positions` grid loop (passes over sites), `_Matcher(…, cache, keep)`, `_Matcher.cache_bytes`, `SUB`; `tests/ml/test_refine_memory.py`. Probe and old copy of refine.py in the scratch folder (probe.py, env OLD=1 / ARR=1).
## Requests
- none
## Lessons
- A per-site cache that was fine for one site (a 400 MB cap per site) grew without bound over 90 sites => rule: a cache cap in a loop over sites is one budget for the whole call, and a probe at 1, 30 and 90 sites shows a peak that grows.
- Splitting an array op into blocks of 4 positions (cache-sized) made the search-region build 30 % faster with the same bits => rule: before accepting a slower rebuild, try the same sums in cache-sized blocks and compare np.array_equal.
