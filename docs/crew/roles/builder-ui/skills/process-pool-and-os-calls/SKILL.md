---
name: lessons-builder-ui-process-pool-and-os-calls
description: "Use when you change JobManager's pool, hand a function or image reader to a pooled job, start the pool from a probe, call Win32 via ctypes or name a cleaned-up temp folder: a slip hangs the machine, fails to pickle or deletes files."
---

# process-pool-and-os-calls

The pool spawns workers by re-importing the main module. ctypes assumes every return is a C int. A cleanup of `%TEMP%` removes whatever matches its prefix. A mistake in any of these raises no error: a probe hangs with no output while holding CPU the other roles need, a Win32 call does nothing and returns as if it worked, or a cleanup deletes a running test's folder. No test points at the cause, so open this skill before the first run of such code, not after it misbehaves.

## Do first

- Every script or test entry point that can reach `semlab/runtime/jobs.py` has `if __name__ == "__main__":`.
- Run probes as `timeout 120 <python> probe.py`, never open-ended.
- BLAS threads at 1 before numpy loads (`BLAS_THREAD_VARS`); `JobManager._get_pool` sets them for workers.
- Win32 calls go through `win_kernel32()` or declare `restype` and `argtypes` for every handle call.
- Test an OS side effect by reading the state back, not by the call's return.
- A temp folder the product cleans up gets a prefix of its own: grep tests/ and semlab/ for it first.

## Rules

### Give every script that can start the pool a main guard, BLAS threads at 1 and a timeout, and look for stray processes before hand-back

The pool uses the spawn context, so each worker imports the main module again; unguarded module code runs once per worker. Small numpy solves in many workers each start a full OpenBLAS thread team unless the variables are 1.

Why: a probe without a main guard re-ran the App in every spawned pool worker and hung with no output. builder-ml measured a 41x41 solve 1.08 ms threaded against 0.01 ms with one BLAS thread, and a probe without a timeout burned 2,400 CPU-seconds beside the other roles.

Example: `semlab/runtime/jobs.py` `BLAS_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")`, set with `os.environ.setdefault(var, "1")` in `_get_pool` before `ProcessPoolExecutor(mp_context=get_context("spawn"), initializer=_init_worker)`; `App.__init__` sets them too. A probe: `if __name__ == "__main__": main()` and `timeout 120 .venv/Scripts/python.exe C:/.../probe.py`.

Before hand-back list the machine's processes (`Get-CimInstance Win32_Process`, by the interpreter's name) for strays your probes left.

Why (L-382): a probe script that started an App without `if __name__ == "__main__":` re-ran itself in the process pool's children.

Lessons: L-12, L-382

### Record what a pool job receives by wrapping the builder function, never by patching a dataclass the pool pickles

The pool pickles a job's function and arguments, so a dataclass replaced or patched in the parent no longer matches by name in the worker. To learn what a job was given, wrap the builder function that makes it and record the arguments there.

Why: patching a dataclass the process pool pickles broke pickling.

Example: in a test of `semlab/runtime/jobs.py` submit a job whose function is a module-level wrapper that stores its arguments and calls the real builder; leave the dataclass as it is.

Lessons: L-387

### An image function for a pooled job is a module-level picklable class holding only a path and the crop

Builder-ml's lazy images reach the UI as functions, but the jobs run in the process pool, and a lambda over the workspace cannot be pickled. Make the reader a module-level class that holds only a path and the crop, resolve the path with one query in the thread job, and read the image in the worker.

Why: a "pass function" over the workspace failed to pickle in the pool (L-435; a stub lesson, written from its What).

Example: `semlab/ui/siteimage.py` `SiteImages` and `size_of(img, crop)` are the UI's side of the site images; a pooled job gets a small class like that, never a closure over `ws`.

Lessons: L-435

### Declare restype and argtypes for every ctypes handle call and read the side effect back

A handle is 64 bits; without `restype = wintypes.HANDLE` ctypes cuts it to an int and the next call fails without an exception. Declare both sides of every call, and have the test read the state back.

Why: `GetCurrentProcess()` was truncated and `SetPriorityClass` failed silently until a test read the priority back.

Example: `semlab/runtime/jobs.py` `win_kernel32()` declares `GetCurrentProcess`, `SetPriorityClass` and `GetPriorityClass`; `_init_worker` sets `BELOW_NORMAL_PRIORITY_CLASS`, and `semlab/runtime/demo.py` `priority` reads `GetPriorityClass` back in the worker for the test. The cloak of W3-ui-cloak (`DwmSetWindowAttribute`, `DWMWA_CLOAKED`) follows the same rule: typed call, then `is_background` reads the cloaked state back.

Lessons: L-14

### Give a temp folder the product cleans up a prefix of its own, grepped in the tests first

When the product makes folders in `%TEMP%` and removes stale ones by prefix, the prefix must belong to that product feature alone. Before choosing it, grep tests/ and semlab/ for every `mkdtemp(prefix=...)` and folder name that starts the same way. The cleanup matches only that constant.

Why: the Predict page's keep folders first used "semlab-predict-", the prefix of tests/ui/test_predict.py's class folders, so the 12-hour stale cleanup in `new_keep_dir` could have removed a running test's folder (W3-ui-predict-per-csv).

Example: `semlab/ui/predict_jobs.py` `KEEP_PREFIX = "semlab-kept-predictions-"` with `KEEP_STALE_S = 12 * 3600`; `new_keep_dir` removes only `n.startswith(KEEP_PREFIX)` folders older than that, while tests/ui/test_predict.py uses `mkdtemp(prefix="semlab-predict-")` and `"semlab-predict-data-"`. `grep -rn "semlab-kept" tests semlab` finds only the constant.

Lessons: L-179

## Before hand-back

- Grep the run's probes and new tests for `ProcessPoolExecutor`, `JobManager(` or `multiprocessing`: each file has a main guard.
- No stray python process of yours remains; no test patches a class the pool pickles.
- Each new ctypes function has `restype` and `argtypes`; its test reads the effect back.
- Each new temp prefix that a cleanup matches appears nowhere in tests/ (`grep -rn "<prefix>" tests`).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
