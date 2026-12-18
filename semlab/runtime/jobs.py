"""Background jobs: the only way work leaves the Tk thread.

Three kinds of job (see docs/spec/architecture.md section 2):

- thread job (`submit`): runs `fn(ctx, *args, **kwargs)` in one of `io_threads` daemon worker threads.
  Cancellation is cooperative through the `JobContext`.
- process job (`submit_process`): one call `fn(*args, **kwargs)` in the process pool.
- process map (`submit_map`): `fn(item)` for every item in the process pool, handed out a few at a
  time so that a cancel stops handing out new items at once.

Workers never call back into the caller. They put events on one `queue.Queue`; the thread that calls
`poll()` (the Tk thread in the application, the test itself in tests) runs every callback. `poll` keeps
to a time budget and delivers only the newest progress of a job.

The process pool is owned by a dispatcher thread, so that creating it (which spawns processes on
Windows) and feeding it never happens on the thread that calls `submit_*` or `poll`.

No tkinter here, and nothing of semlab.ui, semlab.data, semlab.ml or semlab.plot.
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
from typing import Any, Callable, Dict, List, Optional, Sequence

QUEUED = "queued"
RUNNING = "running"
DONE = "done"
ERROR = "error"
CANCELLED = "cancelled"
ACTIVE_STATES = (QUEUED, RUNNING)

KEEP_ENDED_S = 30.0          # ended jobs stay listed by jobs() this long
BLAS_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


class Cancelled(Exception):
    """Raised by `JobContext.check()` when the job has been cancelled."""


def default_cpu_processes() -> int:
    """min(4, cpu_count - 1), at least 1."""
    n = os.cpu_count() or 2
    return max(1, min(4, n - 1))


def format_exception(exc: BaseException) -> str:
    """The full traceback text of `exc`, including the remote traceback of a process pool error."""
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


def _init_worker() -> None:
    """Pool worker start: run below normal priority, so that when cores are scarce the process that
    draws the window wins over its own background work."""
    try:
        if sys.platform == "win32":
            k32 = win_kernel32()
            k32.SetPriorityClass(k32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(5)
    except Exception:  # noqa: BLE001 - priority is a nicety, never a reason to fail
        pass


BELOW_NORMAL_PRIORITY_CLASS = 0x00004000


def win_kernel32() -> Any:
    """A private kernel32 with the handle types declared: without `restype`, ctypes cuts the 64-bit
    pseudo handle of GetCurrentProcess() to an int and every call on it fails silently."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.GetCurrentProcess.argtypes = ()
    k32.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k32.SetPriorityClass.restype = wintypes.BOOL
    k32.GetPriorityClass.argtypes = (wintypes.HANDLE,)
    k32.GetPriorityClass.restype = wintypes.DWORD
    return k32


def _warm_worker(delay: float) -> int:
    """Run in a pool worker by `warm_up`: pay the heavy imports once, before the first real task."""
    import numpy  # noqa: F401
    import pandas  # noqa: F401
    import scipy  # noqa: F401
    import sklearn.linear_model  # noqa: F401
    time.sleep(delay)            # keep this worker busy a moment so the next warm task goes elsewhere
    return os.getpid()


class JobContext:
    """What a thread job's function receives as its first argument."""

    __slots__ = ("_handle", "_manager")

    def __init__(self, manager: "JobManager", handle: "JobHandle") -> None:
        self._manager = manager
        self._handle = handle

    def cancelled(self) -> bool:
        return self._handle._cancel.is_set()

    def check(self) -> None:
        """Raise `Cancelled` when the job was cancelled or superseded."""
        if self._handle._cancel.is_set():
            raise Cancelled()

    def progress(self, fraction: Optional[float], message: str = "") -> None:
        """Report progress; `None` is indeterminate. Cheap: calls are coalesced."""
        self._manager._post_progress(self._handle, fraction, message)


class _MapState:
    __slots__ = ("fn", "items", "n", "next", "in_flight", "finished", "results", "errors",
                 "failed", "futures", "tolerate")

    def __init__(self, fn: Callable[[Any], Any], items: List[Any], tolerate: bool) -> None:
        self.fn = fn
        self.items = items
        self.n = len(items)
        self.next = 0
        self.in_flight = 0
        self.finished = 0
        self.results = [None] * self.n      # type: List[Any]
        self.errors = []                    # type: List[str]
        self.failed = False
        self.futures = {}                   # type: Dict[int, concurrent.futures.Future]
        self.tolerate = tolerate


class JobHandle:
    """One submitted job. Its public fields change only inside `poll` or `cancel`."""

    def __init__(self, manager: "JobManager", job_id: int, name: str, key: Optional[str], kind: str,
                 callbacks: Dict[str, Optional[Callable[..., Any]]]) -> None:
        self.id = job_id
        self.name = name
        self.key = key
        self.kind = kind                    # 'thread' | 'process' | 'map'
        self.state = QUEUED
        self.fraction = None                # type: Optional[float]
        self.message = ""
        self.error = None                   # type: Optional[str]
        self.created_at = time.monotonic()
        self.started_at = None              # type: Optional[float]
        self.ended_at = None                # type: Optional[float]
        self._manager = manager
        self._cb = callbacks
        self._cancel = threading.Event()
        self._superseded = False            # cancelled by a newer job with the same key, or by shutdown
        self._user_cancelled = False
        self._cancel_called = False
        self._plock = threading.Lock()
        self._pending_progress = None       # type: Optional[tuple]
        self._progress_posted = False
        self._call = None                   # type: Optional[tuple]
        self._future = None                 # type: Optional[concurrent.futures.Future]
        self._map = None                    # type: Optional[_MapState]

    def cancel(self) -> None:
        """Cancel the job. Its on_done, on_error and on_progress will not be called; on_cancel will."""
        self._manager._cancel_handle(self, superseded=False)

    @property
    def active(self) -> bool:
        return self.state in ACTIVE_STATES

    @property
    def superseded(self) -> bool:
        return self._superseded

    def __repr__(self) -> str:
        return "<JobHandle #%d %s %r %s>" % (self.id, self.kind, self.name, self.state)


class JobManager:
    """Thread jobs, process jobs and process maps, delivered through `poll`."""

    def __init__(self, io_threads: int = 4, cpu_processes: Optional[int] = None) -> None:
        self.io_threads = max(1, int(io_threads))
        self.cpu_processes = max(1, int(cpu_processes)) if cpu_processes else default_cpu_processes()
        self.on_unhandled_error = None      # type: Optional[Callable[[JobHandle, BaseException, str], None]]
        self._events = queue.Queue()        # type: queue.Queue
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._handles = []                  # type: List[JobHandle]
        self._listeners = []                # type: List[Callable[[JobHandle], None]]
        self._closed = False
        self._work = queue.Queue()          # type: queue.Queue
        self._threads = []                  # type: List[threading.Thread]
        self._dispatch_q = queue.Queue()    # type: queue.Queue
        self._dispatcher = None             # type: Optional[threading.Thread]
        self._pool = None                   # type: Optional[concurrent.futures.ProcessPoolExecutor]
        self._pool_lock = threading.Lock()
        self._queued_process = []           # type: List[JobHandle]
        self._last_prune = time.monotonic()
        self._warm_requested = False

    # ------------------------------------------------------------------ submitting

    def submit(self, fn: Callable[..., Any], *args: Any, name: str, key: Optional[str] = None,
               on_done: Optional[Callable[[Any], None]] = None,
               on_error: Optional[Callable[[BaseException, str], None]] = None,
               on_progress: Optional[Callable[[Optional[float], str], None]] = None,
               on_cancel: Optional[Callable[[], None]] = None, **kwargs: Any) -> JobHandle:
        """A thread job: `fn(ctx, *args, **kwargs)` in a worker thread."""
        h = self._new_handle(name, key, "thread", dict(on_done=on_done, on_error=on_error,
                                                       on_progress=on_progress, on_cancel=on_cancel))
        h._call = (fn, args, kwargs)
        self._ensure_threads()
        self._work.put(h)
        return h

    def submit_process(self, fn: Callable[..., Any], *args: Any, name: str, key: Optional[str] = None,
                       on_done: Optional[Callable[[Any], None]] = None,
                       on_error: Optional[Callable[[BaseException, str], None]] = None,
                       on_cancel: Optional[Callable[[], None]] = None, **kwargs: Any) -> JobHandle:
        """A process job: `fn(*args, **kwargs)` in the process pool. `fn` must be module-level."""
        h = self._new_handle(name, key, "process", dict(on_done=on_done, on_error=on_error,
                                                        on_progress=None, on_cancel=on_cancel))
        h._call = (fn, args, kwargs)
        with self._lock:
            self._queued_process.append(h)
        self._dispatch(("process", h))
        return h

    def submit_map(self, fn: Callable[[Any], Any], items: Sequence[Any], *, name: str,
                   key: Optional[str] = None,
                   on_item: Optional[Callable[[int, Any], None]] = None,
                   on_done: Optional[Callable[[List[Any]], None]] = None,
                   on_error: Optional[Callable[[BaseException, str], None]] = None,
                   on_progress: Optional[Callable[[Optional[float], str], None]] = None,
                   on_cancel: Optional[Callable[[], None]] = None,
                   tolerate_errors: bool = False,
                   on_item_error: Optional[Callable[[int, str], None]] = None) -> JobHandle:
        """A process map: `fn(item)` for every item in the process pool. With `tolerate_errors` a
        failed item is None in the results and, when given, `on_item_error(index, reason)` is called
        (a thumbnail that cannot be made shows its reason; the others go on)."""
        h = self._new_handle(name, key, "map", dict(on_done=on_done, on_error=on_error,
                                                    on_progress=on_progress, on_cancel=on_cancel,
                                                    on_item=on_item, on_item_error=on_item_error))
        h._map = _MapState(fn, list(items), bool(tolerate_errors))
        h.fraction = 0.0
        self._dispatch(("map", h))
        return h

    def _new_handle(self, name: str, key: Optional[str], kind: str,
                    callbacks: Dict[str, Optional[Callable[..., Any]]]) -> JobHandle:
        with self._lock:
            if self._closed:
                raise RuntimeError("JobManager has been shut down")
            h = JobHandle(self, next(self._ids), str(name), key, kind, callbacks)
            if key is not None:
                for old in self._handles:
                    if old.key == key and old.active:
                        self._cancel_handle(old, superseded=True)
            self._handles.append(h)
            self._events.put(("added", h))
        return h

    # ------------------------------------------------------------------ cancelling

    def _cancel_handle(self, h: JobHandle, superseded: bool) -> None:
        with self._lock:
            if not h.active:
                return
            h._cancel.set()
            h._superseded = superseded
            h._user_cancelled = not superseded
            h.state = CANCELLED
            h.ended_at = time.monotonic()
            self._events.put(("cancelled_now", h))
        if h.kind in ("process", "map") and not self._closed:
            self._dispatch(("cancel", h))

    def cancel_key(self, key: str) -> int:
        """Cancel every active job holding `key`; returns how many."""
        n = 0
        for h in self.jobs():
            if h.key == key and h.active:
                h.cancel()
                n += 1
        return n

    # ------------------------------------------------------------------ worker threads

    def _ensure_threads(self) -> None:
        with self._lock:
            if self._threads:
                return
            for i in range(self.io_threads):
                t = threading.Thread(target=self._thread_main, name="semlab-io-%d" % (i + 1), daemon=True)
                t.start()
                self._threads.append(t)

    def _thread_main(self) -> None:
        while True:
            h = self._work.get()
            if h is None:
                return
            if h._cancel.is_set():
                h._call = None
                continue
            fn, args, kwargs = h._call
            h._call = None
            self._events.put(("start", h))
            ctx = JobContext(self, h)
            try:
                result = fn(ctx, *args, **kwargs)
            except BaseException as exc:  # noqa: B902 - a worker must never die of a job
                if h._cancel.is_set() or isinstance(exc, Cancelled):
                    self._events.put(("cancelled", h))
                else:
                    self._events.put(("error", h, exc, format_exception(exc)))
            else:
                if h._cancel.is_set():
                    self._events.put(("cancelled", h))
                else:
                    self._events.put(("done", h, result, None))
            finally:
                fn = args = kwargs = ctx = result = None  # noqa: F841 - drop references early

    def _post_progress(self, h: JobHandle, fraction: Optional[float], message: str) -> None:
        if fraction is not None:
            try:
                fraction = min(1.0, max(0.0, float(fraction)))
            except (TypeError, ValueError):
                fraction = None
        with h._plock:
            h._pending_progress = (fraction, str(message))
            if h._progress_posted:
                return
            h._progress_posted = True
        self._events.put(("progress", h))

    @staticmethod
    def _take_progress(h: JobHandle) -> Optional[tuple]:
        with h._plock:
            p = h._pending_progress
            h._pending_progress = None
            h._progress_posted = False
        return p

    # ------------------------------------------------------------------ the process pool

    def _dispatch(self, cmd: tuple) -> None:
        with self._lock:
            if self._dispatcher is None:
                self._dispatcher = threading.Thread(target=self._dispatch_main, name="semlab-dispatch",
                                                    daemon=True)
                self._dispatcher.start()
        self._dispatch_q.put(cmd)

    def _dispatch_main(self) -> None:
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
                    self._warm()
                elif op == "broken":
                    self._discard_pool(cmd[1])
            except BaseException as exc:  # noqa: B902
                h = cmd[1] if len(cmd) > 1 and isinstance(cmd[1], JobHandle) else None
                if h is not None:
                    if h._map is not None:
                        h._map.failed = True
                    self._events.put(("error", h, exc, format_exception(exc)))
                else:
                    sys.stderr.write("semlab.runtime dispatcher: %s" % format_exception(exc))

    def _get_pool(self) -> concurrent.futures.ProcessPoolExecutor:
        with self._pool_lock:
            if self._pool is None:
                # Spawned workers inherit the environment: one BLAS thread each (the pool already runs
                # one worker per core; builder-ml measured small solves 100 times slower without).
                for var in BLAS_THREAD_VARS:
                    os.environ.setdefault(var, "1")
                ctx = multiprocessing.get_context("spawn")
                self._pool = concurrent.futures.ProcessPoolExecutor(max_workers=self.cpu_processes,
                                                                    mp_context=ctx, initializer=_init_worker)
            return self._pool

    def _discard_pool(self, pool: Optional[concurrent.futures.ProcessPoolExecutor] = None) -> None:
        with self._pool_lock:
            if self._pool is None or (pool is not None and pool is not self._pool):
                return
            old, self._pool = self._pool, None
        try:
            old.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass

    def _pool_submit(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> concurrent.futures.Future:
        pool = self._get_pool()
        try:
            return pool.submit(fn, *args, **kwargs)
        except (BrokenProcessPool, RuntimeError):
            self._discard_pool(pool)
            return self._get_pool().submit(fn, *args, **kwargs)

    def _start_process(self, h: JobHandle) -> None:
        if h._cancel.is_set():
            h._call = None
            return
        fn, args, kwargs = h._call
        h._call = None
        fut = self._pool_submit(fn, *args, **kwargs)
        h._future = fut
        fut.add_done_callback(lambda f, h=h: self._events.put(("pdone", h, f)))

    def _start_map(self, h: JobHandle) -> None:
        m = h._map
        if h._cancel.is_set() or m is None:
            return
        self._events.put(("start", h))
        if m.n == 0:
            self._events.put(("done", h, [], "0 items"))
            return
        self._feed(h)

    def _feed(self, h: JobHandle) -> None:
        m = h._map
        limit = max(2, self.cpu_processes * 2)
        while (m.next < m.n and m.in_flight < limit and not m.failed and not h._cancel.is_set()
               and not self._closed):
            i = m.next
            m.next += 1
            item = m.items[i]
            m.items[i] = None
            fut = self._pool_submit(m.fn, item)
            m.futures[i] = fut
            m.in_flight += 1
            fut.add_done_callback(lambda f, h=h, i=i: self._dispatch_q.put(("item", h, i, f)))

    def _map_item(self, h: JobHandle, i: int, fut: concurrent.futures.Future) -> None:
        m = h._map
        if m is None:
            return
        m.in_flight -= 1
        m.futures.pop(i, None)
        if h._cancel.is_set() or m.failed or fut.cancelled():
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
                self._events.put(("error", h, exc, text))
                h._map = None
                return
            m.results[i] = None
            m.errors.append("item %d: %s: %s" % (i, type(exc).__name__, exc))
            if h._cb.get("on_item_error") is not None:
                self._events.put(("item_error", h, i, str(exc) or type(exc).__name__))
        else:
            result = fut.result()
            m.results[i] = result
            self._events.put(("item", h, i, result))
        m.finished += 1
        msg = self._map_message(m)
        if m.finished >= m.n:
            self._events.put(("done", h, m.results, msg))
            h._map = None
            return
        self._post_progress(h, m.finished / float(m.n), msg)
        self._feed(h)

    @staticmethod
    def _map_message(m: _MapState) -> str:
        text = "%d of %d" % (m.finished, m.n)
        if m.errors:
            text += ", %d failed\n%s" % (len(m.errors), "\n".join(m.errors))
        return text

    def _dispatch_cancel(self, h: JobHandle) -> None:
        if h._future is not None:
            h._future.cancel()
        m = h._map
        if m is not None:
            for fut in list(m.futures.values()):
                fut.cancel()

    def _warm(self) -> None:
        pool = self._get_pool()
        for _ in range(self.cpu_processes):
            pool.submit(_warm_worker, 0.3)

    def _pool_shutdown(self) -> None:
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
    def _pool_busy(pool: concurrent.futures.ProcessPoolExecutor) -> bool:
        items = getattr(pool, "_pending_work_items", None)
        if items is None:
            return True     # unknown: treat as busy
        try:
            return any(not w.future.done() for w in list(items.values()))
        except Exception:  # noqa: BLE001
            return True

    def warm_up(self) -> None:
        """Start the process pool and have each worker import numpy, pandas, scipy and sklearn.
        Returns at once."""
        with self._lock:
            if self._warm_requested or self._closed:
                return
            self._warm_requested = True
        self._dispatch(("warm",))

    # ------------------------------------------------------------------ delivering

    def poll(self, budget_ms: float = 8.0) -> int:
        """Run callbacks for the events that arrived, until the queue is empty or `budget_ms` is
        spent. Returns the number of callbacks run (job callbacks and listener calls)."""
        now = time.perf_counter()
        deadline = now + max(0.0, float(budget_ms)) / 1000.0
        count = 0
        if self._queued_process:
            count += self._check_process_started()
        while time.perf_counter() < deadline:
            try:
                ev = self._events.get_nowait()
            except queue.Empty:
                break
            count += self._handle(ev)
        mono = time.monotonic()
        if mono - self._last_prune > 1.0:
            self._last_prune = mono
            self._prune(mono)
        return count

    def pending_events(self) -> int:
        """Events waiting for `poll` (approximate)."""
        return self._events.qsize()

    def wait_event(self, timeout_s: float) -> bool:
        """Wait up to `timeout_s` until an event waits for `poll` (it stays queued); True when one does. A waiter wakes
        when the event is put, not at the next tick of the system timer (15.6 ms on Windows, where a sleep of 5 ms
        lasts that long): `App.wait_idle` sees a job end at once (E-503)."""
        q = self._events
        with q.not_empty:
            if not len(q.queue):
                q.not_empty.wait(max(0.0, float(timeout_s)))
            return len(q.queue) > 0

    def _check_process_started(self) -> int:
        count = 0
        with self._lock:
            waiting = list(self._queued_process)
        gone = set()
        for h in waiting:
            if h.state != QUEUED:
                gone.add(h.id)
                continue
            fut = h._future
            if fut is not None and (fut.running() or fut.done()):
                h.state = RUNNING
                h.started_at = time.monotonic()
                gone.add(h.id)
                count += self._notify(h)
        if gone:
            with self._lock:
                self._queued_process = [h for h in self._queued_process if h.id not in gone]
        return count

    def _handle(self, ev: tuple) -> int:
        kind, h = ev[0], ev[1]
        if kind == "added":
            return self._notify(h)
        if kind == "cancelled_now":
            n = 0
            if h._user_cancelled and not h._cancel_called:
                h._cancel_called = True
                n += self._call(h, h._cb.get("on_cancel"))
            return n + self._notify(h)
        if kind == "start":
            if h.state == QUEUED:
                h.state = RUNNING
                h.started_at = time.monotonic()
                return self._notify(h)
            return 0
        if not h.active or h._cancel.is_set():
            return 0                          # a cancelled or superseded job calls nothing
        if kind == "progress":
            p = self._take_progress(h)
            if p is None:
                return 0
            h.fraction, h.message = p
            if h.state == QUEUED:
                h.state = RUNNING
            return self._call(h, h._cb.get("on_progress"), p[0], p[1]) + self._notify(h)
        if kind == "item":
            return self._call(h, h._cb.get("on_item"), ev[2], ev[3])
        if kind == "item_error":
            return self._call(h, h._cb.get("on_item_error"), ev[2], ev[3])
        if kind == "done":
            return self._finish_done(h, ev[2], ev[3])
        if kind == "error":
            return self._finish_error(h, ev[2], ev[3])
        if kind == "cancelled":
            h.state = CANCELLED
            h.ended_at = time.monotonic()
            h._cancel.set()
            n = 0
            if not h._cancel_called:
                h._cancel_called = True
                n += self._call(h, h._cb.get("on_cancel"))
            return n + self._notify(h)
        if kind == "pdone":
            fut = ev[2]
            if fut.cancelled():
                return self._handle(("cancelled", h))
            exc = fut.exception()
            if exc is not None:
                if isinstance(exc, BrokenProcessPool):
                    self._dispatch(("broken", None))
                return self._finish_error(h, exc, format_exception(exc))
            return self._finish_done(h, fut.result(), None)
        return 0

    def _finish_done(self, h: JobHandle, result: Any, message: Optional[str]) -> int:
        h.state = DONE
        h.ended_at = time.monotonic()
        h.fraction = 1.0
        if message is not None:
            h.message = message
        self._take_progress(h)
        n = self._call(h, h._cb.get("on_done"), result)
        return n + self._notify(h)

    def _finish_error(self, h: JobHandle, exc: BaseException, text: str) -> int:
        h.state = ERROR
        h.ended_at = time.monotonic()
        h.error = text
        line = str(exc).strip().splitlines()
        h.message = "%s: %s" % (type(exc).__name__, line[0]) if line else type(exc).__name__
        self._take_progress(h)
        on_error = h._cb.get("on_error")
        if on_error is not None:
            n = self._call(h, on_error, exc, text)
        else:
            self._report_unhandled(h, exc, text)
            n = 1
        return n + self._notify(h)

    def _call(self, h: JobHandle, fn: Optional[Callable[..., Any]], *args: Any) -> int:
        if fn is None:
            return 0
        try:
            fn(*args)
        except Exception as exc:  # noqa: BLE001 - a callback must never stop the loop
            self._report_unhandled(h, exc, format_exception(exc))
        return 1

    def _report_unhandled(self, h: JobHandle, exc: BaseException, text: str) -> None:
        hook = self.on_unhandled_error
        if hook is not None:
            try:
                hook(h, exc, text)
                return
            except Exception:  # noqa: BLE001
                sys.stderr.write("semlab.runtime: on_unhandled_error raised:\n" + traceback.format_exc())
        sys.stderr.write("semlab.runtime: unhandled error in job #%d %r:\n%s" % (h.id, h.name, text))

    def _notify(self, h: JobHandle) -> int:
        with self._lock:
            listeners = list(self._listeners)
        for fn in listeners:
            self._call(h, fn, h)
        return len(listeners)

    def _prune(self, now: float) -> None:
        with self._lock:
            self._handles = [h for h in self._handles
                             if h.active or h.ended_at is None or now - h.ended_at <= KEEP_ENDED_S]

    # ------------------------------------------------------------------ queries

    def jobs(self) -> List[JobHandle]:
        """Active jobs and those that ended in the last 30 seconds, oldest first."""
        now = time.monotonic()
        with self._lock:
            return [h for h in self._handles
                    if h.active or h.ended_at is None or now - h.ended_at <= KEEP_ENDED_S]

    def active_jobs(self) -> List[JobHandle]:
        with self._lock:
            return [h for h in self._handles if h.active]

    def subscribe(self, listener: Callable[[JobHandle], None]) -> Callable[[], None]:
        """`listener(handle)` is called from `poll` whenever a job is added, changes state or
        reports progress. Returns the function that unsubscribes."""
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)
        return unsubscribe

    @property
    def closed(self) -> bool:
        return self._closed

    # ------------------------------------------------------------------ shutting down

    def shutdown(self, wait: bool = False) -> None:
        """Cancel everything (no callback is called for it) and stop the workers. With `wait=False`
        it returns at once; with `wait=True` it returns when the threads and worker processes are
        gone (a thread job that never checks its context is given 2 s). Safe to call twice."""
        with self._lock:
            first = not self._closed
            self._closed = True
            for h in self._handles:
                if h.active:
                    h._cancel.set()
                    h._superseded = True
                    h.state = CANCELLED
                    h.ended_at = time.monotonic()
            threads = list(self._threads)
            dispatcher = self._dispatcher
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
