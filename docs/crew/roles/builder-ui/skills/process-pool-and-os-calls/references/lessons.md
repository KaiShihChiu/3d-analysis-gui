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
