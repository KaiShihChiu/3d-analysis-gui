# Lessons behind lessons-builder-ui-process-pool-and-os-calls

## L-12 — 2026-12-14 — [crew-builder-ui] A probe script without `if __name__ == "__main__":` re-ran the
- What: [crew-builder-ui] A probe script without `if __name__ == "__main__":` re-ran the App in every spawned pool worker and hung => rule: every script that can start the pool has a main guard and runs under `timeout`.
- Why: Windows spawns pool workers by re-importing the main module, so an unguarded probe starts the App again in every worker and the process hangs with no output, holding CPU other roles need
- How to apply: every probe in the scratch folder and every test entry point that can reach `semlab/runtime/jobs.py` has `if __name__ == "__main__":`, runs as `timeout 120 python ...`, and sets the BLAS thread variables to 1 (see L-25)
- Rule: Every probe or test that can start a process pool or heavy BLAS work has a main guard, sets OPENBLAS_NUM_THREADS=1 (and OMP/MKL) for small-matrix work and runs under `timeout`; no np.linalg call per small matrix in a hot loop
- Source: handoff-rule of run 20261214-204521-b54e61#4929839368

## L-14 — 2026-12-14 — [crew-builder-ui] ctypes truncated the `GetCurrentProcess()` handle, and `SetPri
- What: [crew-builder-ui] ctypes truncated the `GetCurrentProcess()` handle, and `SetPriorityClass` failed silently until a test read the priority back => rule: declare `restype`/`argtypes` for every handle call, and test a side effect by reading it back.
- Why: ctypes assumes a C int return, so a 64-bit pseudo-handle was truncated and the Win32 call failed without raising; only reading the priority back showed it
- How to apply: go through `semlab/runtime/jobs.py` `win_kernel32()` for typed calls; a test of any OS side effect reads the state back (GetPriorityClass) instead of trusting the return
- Rule: Declare restype/argtypes for every ctypes handle call, and test a side effect by reading it back
- Source: handoff-rule of run 20261214-204521-b54e61#99edc57fa7

## L-179 — 2026-12-15 — [crew-builder-ui] The page's keep folders shared the prefix "semlab-predict-" wi
- What: [crew-builder-ui] The page's keep folders shared the prefix "semlab-predict-" with test_predict's tmp folders, so the 12-hour stale cleanup could have removed a test folder => rule: a temp prefix the product cleans up is unique to the product; grep tests for it first.
- Why: the Predict page's keep folders first used "semlab-predict-", the prefix of tests/ui/test_predict.py's tmp folders, and the 12-hour stale cleanup in `new_keep_dir` could have removed a running test's folder (run 20261215-093510-23bb8b)
- How to apply: before giving a temp folder a prefix that the product's cleanup removes, grep tests/ and semlab/ for the prefix; `predict_jobs.KEEP_PREFIX = "semlab-kept-predictions-"` is unique, and the cleanup matches only `KEEP_PREFIX`
- Rule: A temp prefix the product cleans up is unique to the product; grep the tests for it first
- Source: handoff-rule of run 20261215-093510-23bb8b#9494a21b7a

## L-382 — 2026-12-17 — [crew-builder-ui] A probe script that starts an App without `if __name__ == "__m
- What: [crew-builder-ui] A probe script that starts an App without `if __name__ == "__main__":` re-ran itself in the process pool's children => rule: every probe that makes an App has the main guard, and I check `Win32_Process` for strays before hand-back.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#b1184e1469

## L-387 — 2026-12-18 — [crew-builder-ui] Patching a dataclass the process pool pickles broke pickling =
- What: [crew-builder-ui] Patching a dataclass the process pool pickles broke pickling => rule: record the arguments by wrapping the builder function, not the dataclass.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#94a08446d9

## L-435 — 2026-12-18 — [crew-builder-ui] builder-ml's lazy images were handed to the UI as "pass functi
- What: [crew-builder-ui] builder-ml's lazy images were handed to the UI as "pass functions", but the jobs run in the process pool: a lambda over the workspace cannot be pickled => rule: an image function for a pooled job is a module-level picklable class holding only a path and the crop, resolved with one query in the thread job and read in the worker.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-211127-8df7fb#0c5a366f9c
