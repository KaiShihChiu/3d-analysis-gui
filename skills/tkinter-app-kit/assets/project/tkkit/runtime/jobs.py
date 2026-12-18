"""Work run on the Tk thread freezes the window, and a result handed to a widget from a worker thread
corrupts Tk. A JobManager is the only way work leaves the Tk thread and the only way it comes back.

    jobs = JobManager(root)
    jobs.start()                                   # poll(8) from an after(15) loop of the root

    def load(ctx, path):                           # a thread job: its first argument is the context
        rows = []
        for i, line in enumerate(open(path)):
            ctx.check()                            # raises Cancelled when cancelled or superseded
            rows.append(line)
            if i % 1000 == 0:
                ctx.progress(None, "%d lines" % i)
        return rows

    jobs.submit(load, path, key="table.load", on_done=table.set_rows, on_progress=status.progress)
    jobs.submit(fit_model, data, kind="process", on_done=show)      # fit_model(data): top level

Three kinds of job:

- thread job (`submit`, kind="thread"): `fn(ctx, *args, **kwargs)` in one of `workers` daemon
  threads; for reading files and anything that waits. Cancelling is cooperative through `ctx`.
- process job (`submit`, kind="process"): one call `fn(*args, **kwargs)` in the process pool; for
  work that holds the CPU. `fn` and its arguments must be picklable (a top-level function).
- process map (`map`): `fn(item)` for every item in the pool, handed out a few at a time, so that a
  cancel stops handing out new items at once.

Workers never call back into the caller. They put events on one queue; the thread that calls
`poll()` (the Tk thread) runs every callback. `poll` keeps to a time budget, so a burst of results
is spread over several turns of the loop, and it delivers only the newest progress of a job.

A job submitted with a `key` cancels the older active job of that key: the latest request wins and
the older one calls nothing back, so a slow answer never overwrites a newer one.

The process pool is owned by a dispatcher thread, so that creating it (which spawns processes) and
feeding it never happens on the thread that calls `submit` or `poll`.

No tkinter is imported here: the root is used only through `after` and `after_cancel`.
"""
import concurrent.futures
import itertools
import multiprocessing
import os
import queue
import sys
import threading
import time
import traceback
from concurrent.futures.process import BrokenProcessPool

__all__ = ["JobManager", "Job", "JobContext", "Cancelled", "QUEUED", "RUNNING", "DONE", "ERROR",
           "CANCELLED", "ACTIVE_STATES", "fast_switch_interval", "GIL_SWITCH_INTERVAL_S",
           "default_processes", "format_exception", "KEEP_ENDED_S", "BLAS_THREAD_VARS",
           "POLL_MS", "POLL_BUDGET_MS"]

QUEUED = "queued"
RUNNING = "running"
DONE = "done"
ERROR = "error"
CANCELLED = "cancelled"
ACTIVE_STATES = (QUEUED, RUNNING)

POLL_MS = 15                 # the loop `start` runs
POLL_BUDGET_MS = 8.0         # the most one poll may spend in callbacks
KEEP_ENDED_S = 30.0          # ended jobs stay listed by jobs() this long
BLAS_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000

# The Tk thread takes the GIL back around every Tcl call. With the default 5 ms switch interval
# (about 15 ms on Windows, whose waits round to the timer tick) a worker thread running Python code
# makes each of those waits a full interval, and a 10 ms timer arrives 100 to 200 ms late. Below
# 1 ms the wait rounds to 0 on Windows: the Tk thread asks for the GIL at once and gets it at the
# worker's next bytecode boundary. Measured on a filter over 1,000,000 rows in a thread job: p99
# lateness 190 ms -> 7 ms, the job about 8 % slower.
GIL_SWITCH_INTERVAL_S = 0.0005


class Cancelled(Exception):
    """Raised by `JobContext.check()` when the job has been cancelled or superseded."""


class _SwitchInterval(object):
    """What `fast_switch_interval` returns: `restore()` puts the old interval back (once); also a
    context manager."""

    def __init__(self, seconds):
        self.old = sys.getswitchinterval()
        self.seconds = seconds
        self._restored = False
        sys.setswitchinterval(seconds)

    def restore(self):
        """Put back the interval that was set before; safe to call twice."""
        if not self._restored:
            self._restored = True
            sys.setswitchinterval(self.old)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.restore()
        return False


def fast_switch_interval(seconds=GIL_SWITCH_INTERVAL_S):
    """Set the interpreter's GIL switch interval to 0.5 ms, so the Tk thread never waits a full
    default interval behind a worker thread that runs Python code. Returns an object whose
    `restore()` puts the old value back; usable as `with fast_switch_interval(): ...`. The
    application shell holds one for the life of the window."""
    return _SwitchInterval(seconds)


def default_processes():
    """How many pool processes a JobManager uses when not told: min(4, cpu_count - 1), at least 1."""
    n = os.cpu_count() or 2
    return max(1, min(4, n - 1))


def format_exception(exc):
    """The full traceback text of `exc`, including the remote traceback of a process pool error."""
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


def _win_kernel32():
    # A private kernel32 with the handle types declared: without `restype`, ctypes cuts the 64-bit
    # pseudo handle of GetCurrentProcess() to an int and every call on it fails silently.
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.GetCurrentProcess.argtypes = ()
    k32.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k32.SetPriorityClass.restype = wintypes.BOOL
    return k32


def _init_worker():
    """Pool worker start: run below normal priority, so that when cores are scarce the process that
    draws the window wins over its own background work."""
    try:
        if sys.platform == "win32":
            k32 = _win_kernel32()
            k32.SetPriorityClass(k32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(5)
    except Exception:  # noqa: BLE001 - priority is a nicety, never a reason to fail
        pass


def _warm_worker(modules, delay):
    """Run in a pool worker by `warm_up`: pay the named imports once, before the first real task."""
    import importlib
    for name in modules:
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 - a module that is not installed is not this call's matter
            pass
    time.sleep(delay)            # keep this worker busy a moment so the next warm task goes elsewhere
    return os.getpid()


class JobContext(object):
    """What a thread job's function receives as its first argument: the way to stop early and to
    report progress. Every method is safe to call from the worker thread and is cheap."""

    __slots__ = ("_job", "_manager")

    def __init__(self, manager, job):
        self._manager = manager
        self._job = job

    def cancelled(self):
        """True once the job was cancelled, superseded by a newer job of its key, or shut down."""
        return self._job._cancel.is_set()

    def check(self):
        """Raise `Cancelled` when the job was cancelled or superseded; call it in every loop."""
        if self._job._cancel.is_set():
            raise Cancelled()

    def progress(self, fraction, message=""):
        """Report progress: a fraction in 0..1, or None for "working, amount unknown". Calls are
        coalesced: however often it is called, the Tk thread sees at most the newest one per poll."""
        self._manager._post_progress(self._job, fraction, message)


class _MapState(object):
    __slots__ = ("fn", "items", "n", "next", "in_flight", "finished", "results", "errors",
                 "failed", "futures", "tolerate")

    def __init__(self, fn, items, tolerate):
        self.fn = fn
        self.items = items
        self.n = len(items)
        self.next = 0
        self.in_flight = 0
        self.finished = 0
        self.results = [None] * self.n
        self.errors = []
        self.failed = False
        self.futures = {}
        self.tolerate = tolerate


class Job(object):
    """One submitted job. Its public fields change only inside `poll` or `cancel`, that is on the
    thread that polls, so a widget may read them at any time without a lock.

    Fields: `id`, `name`, `key`, `kind` ("thread", "process" or "map"), `state` (queued, running,
    done, error, cancelled), `fraction` (0..1 or None), `message`, `error` (the traceback text of a
    failed job), `result` (set when done), `created_at`, `started_at`, `ended_at` (monotonic
    seconds)."""

    def __init__(self, manager, job_id, name, key, kind, callbacks):
        self.id = job_id
        self.name = name
        self.key = key
        self.kind = kind
        self.state = QUEUED
        self.fraction = None
        self.message = ""
        self.error = None
        self.result = None
        self.created_at = time.monotonic()
        self.started_at = None
        self.ended_at = None
        self._manager = manager
        self._cb = callbacks
        self._cancel = threading.Event()
        self._superseded = False            # cancelled by a newer job with the same key, or by shutdown
        self._user_cancelled = False
        self._cancel_called = False
        self._plock = threading.Lock()
        self._pending_progress = None
        self._progress_posted = False
        self._call = None
        self._future = None
        self._map = None

    def cancel(self):
        """Cancel the job. Its on_done, on_error and on_progress will not be called; on_cancel will,
        in the next poll. A thread job stops at its next `ctx.check()`."""
        self._manager._cancel_job(self, superseded=False)

    @property
    def active(self):
        """True while the job is queued or running."""
        return self.state in ACTIVE_STATES

    @property
    def superseded(self):
        """True when a newer job with the same key (or a shutdown) cancelled this one."""
        return self._superseded

    def __repr__(self):
        return "<Job #%d %s %r %s>" % (self.id, self.kind, self.name, self.state)


class JobManager(object):
    """Thread jobs, process jobs and process maps, delivered through `poll`.

    Guarantees: every callback runs on the thread that calls `poll`; a job superseded by its key or
    cancelled never calls on_done, on_error or on_progress; one `poll` spends at most its budget
    (plus the callback that was running when the budget ran out); an exception in a job or in a
    callback never stops the workers or the loop.

    `root` is the Tk root, or None when the caller polls by itself (tests, a command-line tool).
    `workers` is the number of threads for thread jobs, `processes` the size of the process pool
    (default: min(4, cpu_count - 1)); threads and the pool start with the first job that needs them.

    `blas_threads` (default 1) is how many threads the numeric library of each pool process may
    use: the pool already runs one process per core, and N processes of N threads each were
    measured 100 times slower on small solves. It is written to the variables of BLAS_THREAD_VARS
    in this process's environment just before the pool starts (the workers inherit it), and only
    where the variable is not set yet: a value the user or the application set wins. The
    application's own process is touched only if it first loads its numeric library after that.
    None leaves the environment alone.
    """

    def __init__(self, root=None, workers=4, processes=None, blas_threads=1):
        self.root = root
        self.workers = max(1, int(workers))
        self.processes = max(1, int(processes)) if processes else default_processes()
        self.blas_threads = None if blas_threads is None else max(1, int(blas_threads))
        self.on_unhandled_error = None      # fn(job, exc, text) for an error nobody handles
        self._events = queue.Queue()
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._jobs = []
        self._listeners = []
        self._closed = False
        self._work = queue.Queue()
        self._threads = []
        self._dispatch_q = queue.Queue()
        self._dispatcher = None
        self._pool = None
        self._pool_lock = threading.Lock()
        self._queued_process = []
        self._last_prune = time.monotonic()
        self._warm_requested = False
        self._loop_id = None
        self._loop_ms = 0

    # ------------------------------------------------------------------ submitting

    def submit(self, fn, *args, kind="thread", name=None, key=None, on_done=None, on_error=None,
               on_progress=None, on_cancel=None, **kwargs):
        """Run `fn` off the calling thread and return its Job at once.

        kind="thread": `fn(ctx, *args, **kwargs)` in a worker thread (`ctx` is a JobContext).
        kind="process": `fn(*args, **kwargs)` in the process pool; `fn` must be a picklable
        top-level function; it has no context, so no progress and no cooperative cancel (a cancel
        drops its result).

        `key`: a new job cancels the older active job with the same key (the latest wins).
        Callbacks, all run by `poll`: `on_done(result)`, `on_error(exc, traceback_text)`,
        `on_progress(fraction, message)` (thread jobs), `on_cancel()` (a cancel asked through
        `Job.cancel`, not a supersede). Raises RuntimeError after `shutdown`."""
        if kind not in ("thread", "process"):
            raise ValueError("kind must be 'thread' or 'process', not %r" % (kind,))
        name = name if name is not None else getattr(fn, "__name__", "job")
        if kind == "process":
            job = self._new_job(name, key, "process", dict(on_done=on_done, on_error=on_error,
                                                           on_progress=None, on_cancel=on_cancel))
            job._call = (fn, args, kwargs)
            with self._lock:
                self._queued_process.append(job)
            self._dispatch(("process", job))
            return job
        job = self._new_job(name, key, "thread", dict(on_done=on_done, on_error=on_error,
                                                      on_progress=on_progress, on_cancel=on_cancel))
        job._call = (fn, args, kwargs)
        self._ensure_threads()
        self._work.put(job)
        return job

    def map(self, fn, items, name=None, key=None, on_item=None, on_done=None, on_error=None,
            on_progress=None, on_cancel=None, tolerate_errors=False, on_item_error=None):
        """A process map: `fn(item)` for every item in the process pool. `on_item(index, result)`
        as each one ends, `on_progress(fraction, "3 of 24")`, `on_done(results)` with the results
        in the items' order. The first failed item fails the job, unless `tolerate_errors`: then
        that item is None in the results and `on_item_error(index, reason)` is called. A cancel
        stops handing out items at once."""
        name = name if name is not None else getattr(fn, "__name__", "map")
        job = self._new_job(name, key, "map", dict(on_done=on_done, on_error=on_error,
                                                   on_progress=on_progress, on_cancel=on_cancel,
                                                   on_item=on_item, on_item_error=on_item_error))
        job._map = _MapState(fn, list(items), bool(tolerate_errors))
        job.fraction = 0.0
        self._dispatch(("map", job))
        return job

    def _new_job(self, name, key, kind, callbacks):
        with self._lock:
            if self._closed:
                raise RuntimeError("JobManager has been shut down")
            job = Job(self, next(self._ids), str(name), key, kind, callbacks)
            if key is not None:
                for old in self._jobs:
                    if old.key == key and old.active:
                        self._cancel_job(old, superseded=True)
            self._jobs.append(job)
            self._events.put(("added", job))
        return job

    # ------------------------------------------------------------------ cancelling

    def _cancel_job(self, job, superseded):
        with self._lock:
            if not job.active:
                return
            job._cancel.set()
            job._superseded = superseded
            job._user_cancelled = not superseded
            job.state = CANCELLED
            job.ended_at = time.monotonic()
            self._events.put(("cancelled_now", job))
        if job.kind in ("process", "map") and not self._closed:
            self._dispatch(("cancel", job))

    def cancel_key(self, key):
        """Cancel every active job holding `key`; returns how many."""
        n = 0
        for job in self.jobs():
            if job.key == key and job.active:
                job.cancel()
                n += 1
        return n

    # ------------------------------------------------------------------ worker threads

    def _ensure_threads(self):
        with self._lock:
            if self._threads:
                return
            for i in range(self.workers):
                t = threading.Thread(target=self._thread_main, name="tkkit-io-%d" % (i + 1), daemon=True)
                t.start()
                self._threads.append(t)

    def _thread_main(self):
        while True:
            job = self._work.get()
            if job is None:
                return
            if job._cancel.is_set():
                job._call = None
                continue
            fn, args, kwargs = job._call
            job._call = None
            self._events.put(("start", job))
            ctx = JobContext(self, job)
            try:
                result = fn(ctx, *args, **kwargs)
            except BaseException as exc:  # noqa: B902 - no job may end a worker thread
                if job._cancel.is_set() or isinstance(exc, Cancelled):
                    self._events.put(("cancelled", job))
                else:
                    self._events.put(("error", job, exc, format_exception(exc)))
            else:
                if job._cancel.is_set():
                    self._events.put(("cancelled", job))
                else:
                    self._events.put(("done", job, result, None))
            finally:
                fn = args = kwargs = ctx = result = None  # noqa: F841 - drop references early

    def _post_progress(self, job, fraction, message):
        if fraction is not None:
            try:
                fraction = min(1.0, max(0.0, float(fraction)))
            except (TypeError, ValueError):
                fraction = None
        with job._plock:
            job._pending_progress = (fraction, str(message))
            if job._progress_posted:
                return
            job._progress_posted = True
        self._events.put(("progress", job))

    @staticmethod
    def _take_progress(job):
        with job._plock:
            p = job._pending_progress
            job._pending_progress = None
            job._progress_posted = False
        return p

    # ------------------------------------------------------------------ the process pool

    def _dispatch(self, cmd):
        with self._lock:
            if self._dispatcher is None:
                self._dispatcher = threading.Thread(target=self._dispatch_main, name="tkkit-dispatch",
                                                    daemon=True)
                self._dispatcher.start()
        self._dispatch_q.put(cmd)

    def _dispatch_main(self):
        while True:
            cmd = self._dispatch_q.get()
            op = cmd[0]
            try:
                if op == "shutdown":
                    self._pool_shutdown()
                    return
                if self._closed:
                    continue
                if op == "process":
                    self._start_process(cmd[1])
                elif op == "map":
                    self._start_map(cmd[1])
                elif op == "item":
                    self._map_item(cmd[1], cmd[2], cmd[3])
                elif op == "cancel":
                    self._dispatch_cancel(cmd[1])
                elif op == "warm":
                    self._warm(cmd[1])
                elif op == "broken":
                    self._discard_pool(cmd[1])
            except BaseException as exc:  # noqa: B902
                job = cmd[1] if len(cmd) > 1 and isinstance(cmd[1], Job) else None
                if job is not None:
                    if job._map is not None:
                        job._map.failed = True
                    self._events.put(("error", job, exc, format_exception(exc)))
                else:
                    sys.stderr.write("tkkit.runtime dispatcher: %s" % format_exception(exc))

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None:
                # Spawned workers inherit the environment: `blas_threads` BLAS threads each (the
                # pool already runs one worker per core; see the class text).
                if self.blas_threads is not None:
                    for var in BLAS_THREAD_VARS:
                        os.environ.setdefault(var, str(self.blas_threads))
                ctx = multiprocessing.get_context("spawn")
                self._pool = concurrent.futures.ProcessPoolExecutor(max_workers=self.processes,
                                                                    mp_context=ctx, initializer=_init_worker)
            return self._pool

    def _discard_pool(self, pool=None):
        with self._pool_lock:
            if self._pool is None or (pool is not None and pool is not self._pool):
                return
            old, self._pool = self._pool, None
        try:
            old.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass

    def _pool_submit(self, fn, *args, **kwargs):
        pool = self._get_pool()
        try:
            return pool.submit(fn, *args, **kwargs)
        except (BrokenProcessPool, RuntimeError):
            self._discard_pool(pool)
            return self._get_pool().submit(fn, *args, **kwargs)

    def _start_process(self, job):
        if job._cancel.is_set():
            job._call = None
            return
        fn, args, kwargs = job._call
        job._call = None
        fut = self._pool_submit(fn, *args, **kwargs)
        job._future = fut
        fut.add_done_callback(lambda f, job=job: self._events.put(("pdone", job, f)))

    def _start_map(self, job):
        m = job._map
        if job._cancel.is_set() or m is None:
            return
        self._events.put(("start", job))
        if m.n == 0:
            self._events.put(("done", job, [], "0 items"))
            return
        self._feed(job)

    def _feed(self, job):
        m = job._map
        limit = max(2, self.processes * 2)
        while (m.next < m.n and m.in_flight < limit and not m.failed and not job._cancel.is_set()
               and not self._closed):
            i = m.next
            m.next += 1
            item = m.items[i]
            m.items[i] = None
            fut = self._pool_submit(m.fn, item)
            m.futures[i] = fut
            m.in_flight += 1
            fut.add_done_callback(lambda f, job=job, i=i: self._dispatch_q.put(("item", job, i, f)))

    def _map_item(self, job, i, fut):
        m = job._map
        if m is None:
            return
        m.in_flight -= 1
        m.futures.pop(i, None)
        if job._cancel.is_set() or m.failed or fut.cancelled():
            return
        exc = fut.exception()
        if exc is not None:
            if isinstance(exc, BrokenProcessPool):
                self._discard_pool()
            if not m.tolerate:
                m.failed = True
                for other in list(m.futures.values()):
                    other.cancel()
                text = "Item %d of %d failed.\n%s" % (i, m.n, format_exception(exc))
                self._events.put(("error", job, exc, text))
                job._map = None
                return
            m.results[i] = None
            m.errors.append("item %d: %s: %s" % (i, type(exc).__name__, exc))
            if job._cb.get("on_item_error") is not None:
                self._events.put(("item_error", job, i, str(exc) or type(exc).__name__))
        else:
            result = fut.result()
            m.results[i] = result
            self._events.put(("item", job, i, result))
        m.finished += 1
        msg = self._map_message(m)
        if m.finished >= m.n:
            self._events.put(("done", job, m.results, msg))
            job._map = None
            return
        self._post_progress(job, m.finished / float(m.n), msg)
        self._feed(job)

    @staticmethod
    def _map_message(m):
        text = "%d of %d" % (m.finished, m.n)
        if m.errors:
            text += ", %d failed\n%s" % (len(m.errors), "\n".join(m.errors))
        return text

    def _dispatch_cancel(self, job):
        if job._future is not None:
            job._future.cancel()
        m = job._map
        if m is not None:
            for fut in list(m.futures.values()):
                fut.cancel()

    def _warm(self, modules):
        pool = self._get_pool()
        for _ in range(self.processes):
            pool.submit(_warm_worker, tuple(modules), 0.3)

    def _pool_shutdown(self):
        with self._pool_lock:
            pool, self._pool = self._pool, None
        if pool is None:
            return
        procs = list((getattr(pool, "_processes", None) or {}).values())
        if not self._pool_busy(pool):
            # Idle workers: the normal way out, quick.
            try:
                pool.shutdown(wait=True)
            except Exception:  # noqa: BLE001
                pass
            return
        # Everything is cancelled at this point: a worker still busy computes a result nobody will
        # read, so it is stopped instead of being waited for. Terminating before shutdown() lets the
        # pool's own management thread see a broken pool and wind down by its designed path. Python
        # 3.8's management thread raises InvalidStateError when it fails a future that is already
        # cancelled, so those work items are dropped first.
        items = getattr(pool, "_pending_work_items", None)
        if isinstance(items, dict):
            for k, w in list(items.items()):
                try:
                    if w.future.cancelled():
                        items.pop(k, None)
                except Exception:  # noqa: BLE001
                    pass
        for p in procs:
            try:
                if p.is_alive():
                    p.terminate()
            except Exception:  # noqa: BLE001
                pass
        for p in procs:
            try:
                p.join(5.0)
            except Exception:  # noqa: BLE001
                pass
        mgmt = getattr(pool, "_queue_management_thread", None)
        if mgmt is not None:
            mgmt.join(5.0)
        try:
            pool.shutdown(wait=True)
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _pool_busy(pool):
        items = getattr(pool, "_pending_work_items", None)
        if items is None:
            return True     # unknown: treat as busy
        try:
            return any(not w.future.done() for w in list(items.values()))
        except Exception:  # noqa: BLE001
            return True

    def warm_up(self, modules=()):
        """Start the process pool now and have each worker import the named modules (the heavy
        libraries the process jobs will need), so the first real process job does not pay for
        them. Returns at once; asked twice it does nothing more."""
        with self._lock:
            if self._warm_requested or self._closed:
                return
            self._warm_requested = True
        self._dispatch(("warm", tuple(modules)))

    # ------------------------------------------------------------------ delivering

    def poll(self, budget_ms=POLL_BUDGET_MS):
        """Run the callbacks of the events that arrived, on the calling thread, until the queue is
        empty or `budget_ms` is spent; what is left waits for the next poll. With a root, the calls
        queued by `call_in_tk` for it run first (inside the same budget). Returns the number of
        callbacks run (job callbacks, listener calls and queued calls)."""
        start = time.perf_counter()
        deadline = start + max(0.0, float(budget_ms)) / 1000.0
        count = 0
        if self.root is not None:
            from tkkit.runtime import tkthread
            count += tkthread.drain(self.root, budget_ms=max(0.5, float(budget_ms) / 2.0))
        if self._queued_process:
            count += self._check_process_started()
        while True:
            try:
                ev = self._events.get_nowait()
            except queue.Empty:
                break
            count += self._handle(ev)
            if time.perf_counter() >= deadline:
                break
        mono = time.monotonic()
        if mono - self._last_prune > 1.0:
            self._last_prune = mono
            self._prune(mono)
        return count

    def start(self, interval_ms=POLL_MS):
        """Poll from an `after` loop of the root every `interval_ms` (15 by default: one look per
        frame), until `stop` or `shutdown`. Needs a root; calling it again does nothing."""
        if self.root is None:
            raise RuntimeError("JobManager.start needs a root; without one, call poll() yourself")
        if self._loop_id is not None or self._closed:
            return
        self._loop_ms = max(1, int(interval_ms))
        self._loop_id = self.root.after(self._loop_ms, self._turn)

    def _turn(self):
        self._loop_id = None
        if self._closed:
            return
        try:
            self.poll(POLL_BUDGET_MS)
        except Exception as exc:  # noqa: BLE001 - the loop must go on
            sys.stderr.write("tkkit.runtime: poll failed: %s" % format_exception(exc))
        if self._closed or not self._loop_ms:
            return
        try:
            self._loop_id = self.root.after(self._loop_ms, self._turn)
        except Exception:  # noqa: BLE001 - the window is gone
            self._loop_id = None

    def stop(self):
        """Stop the loop `start` began (the jobs go on; `poll` still works). Safe to call twice."""
        self._loop_ms = 0
        loop_id, self._loop_id = self._loop_id, None
        if loop_id is not None and self.root is not None:
            try:
                self.root.after_cancel(loop_id)
            except Exception:  # noqa: BLE001 - the window is gone
                pass

    @property
    def polling(self):
        """True while the loop of `start` runs."""
        return self._loop_id is not None

    def pending_events(self):
        """Events waiting for `poll` (approximate)."""
        return self._events.qsize()

    def idle(self):
        """True when no job is active and no event waits: everything asked for has been answered."""
        if self._events.qsize() > 0:
            return False
        with self._lock:
            return not any(job.active for job in self._jobs)

    def _check_process_started(self):
        count = 0
        with self._lock:
            waiting = list(self._queued_process)
        gone = set()
        for job in waiting:
            if job.state != QUEUED:
                gone.add(job.id)
                continue
            fut = job._future
            if fut is not None and (fut.running() or fut.done()):
                job.state = RUNNING
                job.started_at = time.monotonic()
                gone.add(job.id)
                count += self._notify(job)
        if gone:
            with self._lock:
                self._queued_process = [j for j in self._queued_process if j.id not in gone]
        return count

    def _handle(self, ev):
        kind, job = ev[0], ev[1]
        if kind == "added":
            return self._notify(job)
        if kind == "cancelled_now":
            n = 0
            if job._user_cancelled and not job._cancel_called:
                job._cancel_called = True
                n += self._call(job, job._cb.get("on_cancel"))
            return n + self._notify(job)
        if kind == "start":
            if job.state == QUEUED:
                job.state = RUNNING
                job.started_at = time.monotonic()
                return self._notify(job)
            return 0
        if not job.active or job._cancel.is_set():
            return 0                          # a cancelled or superseded job calls nothing
        if kind == "progress":
            p = self._take_progress(job)
            if p is None:
                return 0
            job.fraction, job.message = p
            if job.state == QUEUED:
                job.state = RUNNING
            return self._call(job, job._cb.get("on_progress"), p[0], p[1]) + self._notify(job)
        if kind == "item":
            return self._call(job, job._cb.get("on_item"), ev[2], ev[3])
        if kind == "item_error":
            return self._call(job, job._cb.get("on_item_error"), ev[2], ev[3])
        if kind == "done":
            return self._finish_done(job, ev[2], ev[3])
        if kind == "error":
            return self._finish_error(job, ev[2], ev[3])
        if kind == "cancelled":
            job.state = CANCELLED
            job.ended_at = time.monotonic()
            job._cancel.set()
            n = 0
            if not job._cancel_called:
                job._cancel_called = True
                n += self._call(job, job._cb.get("on_cancel"))
            return n + self._notify(job)
        if kind == "pdone":
            fut = ev[2]
            if fut.cancelled():
                return self._handle(("cancelled", job))
            exc = fut.exception()
            if exc is not None:
                if isinstance(exc, BrokenProcessPool):
                    self._dispatch(("broken", None))
                return self._finish_error(job, exc, format_exception(exc))
            return self._finish_done(job, fut.result(), None)
        return 0

    def _finish_done(self, job, result, message):
        job.state = DONE
        job.ended_at = time.monotonic()
        job.fraction = 1.0
        job.result = result
        if message is not None:
            job.message = message
        self._take_progress(job)
        n = self._call(job, job._cb.get("on_done"), result)
        return n + self._notify(job)

    def _finish_error(self, job, exc, text):
        job.state = ERROR
        job.ended_at = time.monotonic()
        job.error = text
        line = str(exc).strip().splitlines()
        job.message = "%s: %s" % (type(exc).__name__, line[0]) if line else type(exc).__name__
        self._take_progress(job)
        on_error = job._cb.get("on_error")
        if on_error is not None:
            n = self._call(job, on_error, exc, text)
        else:
            self._report_unhandled(job, exc, text)
            n = 1
        return n + self._notify(job)

    def _call(self, job, fn, *args):
        if fn is None:
            return 0
        try:
            fn(*args)
        except Exception as exc:  # noqa: BLE001 - a callback must never stop the loop
            self._report_unhandled(job, exc, format_exception(exc))
        return 1

    def _report_unhandled(self, job, exc, text):
        hook = self.on_unhandled_error
        if hook is not None:
            try:
                hook(job, exc, text)
                return
            except Exception:  # noqa: BLE001
                sys.stderr.write("tkkit.runtime: on_unhandled_error raised:\n" + traceback.format_exc())
        sys.stderr.write("tkkit.runtime: unhandled error in job #%d %r:\n%s" % (job.id, job.name, text))

    def _notify(self, job):
        with self._lock:
            listeners = list(self._listeners)
        for fn in listeners:
            self._call(job, fn, job)
        return len(listeners)

    def _prune(self, now):
        with self._lock:
            self._jobs = [j for j in self._jobs
                          if j.active or j.ended_at is None or now - j.ended_at <= KEEP_ENDED_S]

    # ------------------------------------------------------------------ queries

    def jobs(self):
        """Active jobs and those that ended in the last 30 seconds, oldest first."""
        now = time.monotonic()
        with self._lock:
            return [j for j in self._jobs
                    if j.active or j.ended_at is None or now - j.ended_at <= KEEP_ENDED_S]

    def active_jobs(self):
        """The jobs that are queued or running, oldest first."""
        with self._lock:
            return [j for j in self._jobs if j.active]

    def subscribe(self, listener):
        """`listener(job)` is called from `poll` whenever a job is added, changes state or reports
        progress (what a job indicator listens to). Returns the function that unsubscribes."""
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe():
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)
        return unsubscribe

    @property
    def closed(self):
        """True after `shutdown`."""
        return self._closed

    # ------------------------------------------------------------------ shutting down

    def shutdown(self, wait=False):
        """Cancel everything (no callback is called for it), stop the loop and the workers. With
        `wait=False` it returns at once; with `wait=True` it returns when the threads and the worker
        processes are gone (a thread job that never checks its context is given 2 s). Safe to call
        twice."""
        self.stop()
        with self._lock:
            first = not self._closed
            self._closed = True
            for job in self._jobs:
                if job.active:
                    job._cancel.set()
                    job._superseded = True
                    job.state = CANCELLED
                    job.ended_at = time.monotonic()
            threads = list(self._threads)
            dispatcher = self._dispatcher
            # the manager lives on in its ending threads for a moment: it must not hold the window
            # (the root, the widgets that listen, the application's error hook) meanwhile
            del self._listeners[:]
        self.root = None
        self.on_unhandled_error = None
        if first:
            for _ in threads:
                self._work.put(None)
            if dispatcher is not None:
                self._dispatch_q.put(("shutdown",))
        if wait:
            if dispatcher is not None:
                dispatcher.join(15.0)
            for t in threads:
                t.join(2.0)
