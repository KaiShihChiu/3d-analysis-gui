## as of
- run 20261218-235749-134ffe (written by the hook at the hand-back)
- 2026-12-19 (run id written by the hook at the hand-back)
## did
- **W12-qa-probe** (E-614), all four parts done. No window, nothing in the foreground.
- **1. Probe** `tools/bench/probe_16bit_site.py`: any number of sites (die modulo 4 passed to `_csv_site`); every site's image is the `ImageFile` of `Workspace.image_file(site, channel, folder=<the folder as image_folders() stores it>, crop_bottom=...)`, `--arrays` reads and holds them (old way); `--channels internal,sumex`, `--counts 3,10,30,90`; one scan (SumEx written once, own child), then a child per count and channel; `make(..., cols, pairs)` so a test can write tiny sites; `job_of`, `site_images` are importable. Reports `peak_before_job_mb`, `peak_working_set_mb`, `apply_s`, the job's per-step seconds, `features_mb`.
- **2. Table, owner's scale** (2000 x 2000, 16-bit, 30 gaps x 76 lines, Topography1-4 + Internal per site, simulated noise, seed 7, ONE run each; csv job = `apply_to_csv`: place, proof, refine, gate, features). Peak = the child's peak working set MB (121 MB of it is imports + workspace, before the job); seconds = `apply_to_csv` only.

| sites | Internal refs MB / s | SumEx refs MB / s | Internal arrays MB / s | SumEx arrays MB / s |
|---|---|---|---|---|
| 3 | 322 / 9.1 | 322 / 9.2 | 357 / 7.4 | 357 / 6.5 |
| 10 | 334 / 14.1 | 338 / 19.4 | 471 / 13.1 | 471 / 11.6 |
| 30 | 348 / 33.3 | 348 / 48.9 | 807 / 33.7 | 805 / 26.9 |
| 90 | 487 / 92.7 | 495 / 135.5 | 1922 / 86.3 | 1923 / 72.3 |

  Arrays went to 90 as well (1.9 GB fits in the 12 GB free); I did not stop early. Arrays read-up-front time: 1.3 s (Internal) and 5.3 s (SumEx) at 90, not in the seconds above.
  **Is memory flat in the sites? Nearly, not exactly.** References: +26 MB from 3 to 30 sites, then +139 MB from 30 to 90 (peak 487 at 90 Internal, 495 SumEx; a repeat of the Internal run read 329 / 347 / 486 for 3 / 30 / 90). Arrays grow 15.8 MB a site (1922 at 90). So the job holds no image (the 90-site peak is a quarter of the arrays' and 365 MB above the 122 MB baseline), but something per site is still held: the result's feature table is 0.77 / 7.7 / 23.0 MB at 3 / 30 / 90 (205,200 rows), which explains only 23 of the 139 MB; the rest (probably copies of that table or per-site profiles at the end of the job) I did not find. 90 sites: **peak about 490 MB, 93 s Internal, 136 s SumEx** (one run each; the repeat read 82 s). Extra Internal vs arrays time is small (93 vs 86 s, noise at this size). SumEx files: 12.0 MB a site (1082 MB for 90, written in the scan in 20 s). `lines_found` = `lines_asked` = 6840 (76 a site; the job's line count is rows, not the 2280 lines of the image).
  **Disk:** images 3600 MB (40 MB a site: 5 x 8 MB), SumEx 1082 MB, 4.5 GB with the workspace; deleted afterwards (scratch checked empty of fixtures).
  **The machine:** one measurement on simulated noise. Baseline CPU / sleep lateness p95 before the first run (references): 24.5 % / 15.2 ms, arrays run 33 % / 15.0 ms (RustDesk at the top of the CPU list, logioptionsplus and a game launcher running: above the 20.5 % loaded threshold, so the seconds of those two tables are not a quiet-machine budget); the repeat of the Internal references run read 3.1 % before and 2.9 % after, 82 s at 90. No other role at work. Peak working set is unaffected by that load, the seconds are.
- **3. `--shift-x 11 --shift-y 13`, 90 sites, Internal references: every site kept** (90 of 90 done, `sites_skipped` empty, 6840 lines of 6840, 83.7 s, peak 487 MB, baseline CPU 21 % before, 3.7 % after).
- **4. Test** `tests/e2e/test_probe_flat_memory.py` (seeded, 6 gaps x 12 lines, 24 tiny 16-bit sites written to a temp folder, scanned with SumEx; public calls only: `Workspace.image_file`, `apply_to_csv`; 30 s): tracemalloc peak of the job, references 4 sites 11.4 MB against 24 sites 12.3 MB (must be under 1.5 x), for Internal and SumEx; the arrays way on the same sites reads 14.4 to 35.5 MB and the test asserts it grows (over 2 x), so it can fail; features tables equal in shape. It does not see the 90-site extra growth above (tiny tables).
## checks
- `.venv/Scripts/python.exe checks/qa.py` once at the end, from Bash: `Ran 266 tests in 547.834s`, `OK (skipped=1)` (the E26 large case, SEMLAB_SLOW), `[background] 8794 window poll(s), 0 violation(s)`, `OK (qa)`, desktop scan 75 files 0 findings. One more test than before (265): mine.
- Smoke run of the probe at 5 sites before the long runs; test run twice alone (OK).
## left
- The per-site growth of the job after the images are freed (+139 MB from 30 to 90 sites, 23 MB of it the result table): not diagnosed (request below).
- The table's seconds were taken with RustDesk etc. running (24 to 33 % CPU); the repeat (3 % CPU) agrees for the 90-site Internal case (82 s against 93 s). SumEx seconds are from the loaded run only.
- Display scaling of a 16-bit image in a window: not shown (no test opens one; unchanged from the last run).
- The 90-site run measured the job, not the pool: `apply_to_csv` in one process; the UI's worker process split is not in the numbers.
## Discovered
- `tools/bench/probe_16bit_site.py`: `make(out, n, seed, bits, shift_max, cols, pairs)`, `scan(out)`, `site_images(ws, folder, n, channel, crop, arrays)`, `job_of(df, meta, imgs, name, n)`, `run(out, n, channel, arrays)`, `child(out, args)`; CLI `--counts`, `--channels`, `--arrays`, `--scan`. `Workspace.image_file` needs the folder spelled as `ws.image_folders()["folder"]` stores it (the plain path gives "Site 1 has no sumExternal").
- `tests/e2e/test_probe_flat_memory.py` `FlatMemoryTest` (own temp fixture, `_peak(n, channel, arrays)`).
## Requests
- to builder-ml: `apply_to_csv` at 90 sites of 2000 x 2000 keeps about 140 MB more at 30 to 90 sites although images are freed (peak 348 MB at 30, 487 at 90; result table 23 MB; arrays path 1922 MB), find what is held per site (probe: `python -m tools.bench.probe_16bit_site --out <scratch> --sites 90 --counts 30,90 --channels internal`, 3.6 GB, 3.5 min to write) => done when: the peak at 90 is within 50 MB of the peak at 30, or the held per-site data is named and judged fine (friction only: 490 MB is not a problem at the owner's scale).
## Lessons
- `make` kept a parameter name (`cols`) that an inner variable of the same name overwrote, and the meta json failed only on the second fixture, after 3.5 min of writing => rule: run a probe's fixture writer with one site and each switch set to a non-default value (tiny size) before starting a long run.
- `Workspace.image_file(folder=...)` with the plain path answered "has no sumExternal" because the workspace stores the folder in its own spelling => rule: take a folder argument from `ws.image_folders()`, never from the path I wrote.
