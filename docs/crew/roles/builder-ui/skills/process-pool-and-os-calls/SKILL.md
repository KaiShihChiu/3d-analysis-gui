---
name: lessons-builder-ui-process-pool-and-os-calls
description: "Use when you change JobManager's pool or its worker initializer, write a probe that can start the pool, or call Win32 through ctypes: mistakes there hang or fail with no error."
---

# process-pool-and-os-calls

The pool spawns workers by re-importing the main module, and ctypes assumes every return is a C int. Mistakes in either do not raise: a probe hangs with no output while holding CPU the other roles need, or a Win32 call does nothing and returns as if it worked.

## Do first

- Every script or test entry point that can reach `semlab/runtime/jobs.py` has `if __name__ == "__main__":`.
- Run probes as `timeout 120 <python> probe.py`, never open-ended.
- BLAS threads at 1 before numpy loads (`BLAS_THREAD_VARS`); `JobManager._get_pool` sets them for workers.
- Win32 calls go through `win_kernel32()` or declare `restype` and `argtypes` for every handle call.
- Test an OS side effect by reading the state back, not by the call's return.

## Rules

### Give every script that can start the pool a main guard, BLAS threads at 1 and a timeout

The pool uses the spawn context, so each worker imports the main module again; unguarded module code runs once per worker. Small numpy solves in many workers each start a full OpenBLAS thread team unless the variables are 1.

Why: a probe without a main guard re-ran the App in every spawned pool worker and hung with no output. builder-ml measured a 41x41 solve 1.08 ms threaded against 0.01 ms with one BLAS thread, and a probe without a timeout burned 2,400 CPU-seconds beside the other roles.

Example: `semlab/runtime/jobs.py` `BLAS_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")`, set with `os.environ.setdefault(var, "1")` in `_get_pool` before `ProcessPoolExecutor(mp_context=get_context("spawn"), initializer=_init_worker)`; `App.__init__` sets them too. A probe: `if __name__ == "__main__": main()` and `timeout 120 .venv/Scripts/python.exe C:/.../probe.py`.

Lessons: L-12

### Declare restype and argtypes for every ctypes handle call and read the side effect back

A handle is 64 bits; without `restype = wintypes.HANDLE` ctypes cuts it to an int and the next call fails without an exception. Declare both sides of every call, and have the test read the state back.

Why: `GetCurrentProcess()` was truncated and `SetPriorityClass` failed silently until a test read the priority back.

Example: `semlab/runtime/jobs.py` `win_kernel32()` declares `GetCurrentProcess`, `SetPriorityClass` and `GetPriorityClass`; `_init_worker` sets `BELOW_NORMAL_PRIORITY_CLASS`, and `semlab/runtime/demo.py` `priority` reads `GetPriorityClass` back in the worker for the test. The cloak of W3-ui-cloak (`DwmSetWindowAttribute`, `DWMWA_CLOAKED`) follows the same rule: typed call, then `is_background` reads the cloaked state back.

Lessons: L-14

## Before hand-back

- Grep the run's probes and new tests for `ProcessPoolExecutor`, `JobManager(` or `multiprocessing`: each file has a main guard.
- Each new ctypes function has `restype` and `argtypes`; its test reads the effect back.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
