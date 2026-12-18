"""A suite run in the caller's own process can hang it, show its windows unwatched, and leave of
two failures only the tail of the last. `run_suite` runs unittest in a child process with the
window watcher beside it and a time limit, and gives back everything a person needs to see: every
FAIL and ERROR block whole, every skip with its reason, every BUDGET line, the watcher's count.

    result = run_suite(sys.executable, project_root, start="tests", seconds=600)
    print_suite(result)
    result["ok"]            # passed, ran at least one test, in time, no window seen, nothing left

`run_modules` is the same for a list of test modules (one part of a project), `find_test_modules`
makes that list, and `run_child` is the same for any command (the walk runs through it). The child
gets TKKIT_BACKGROUND=1, UTF-8 for what it prints (its output is read as UTF-8 with undecodable
bytes replaced, so a name outside the console's code page cannot end the run), no console window,
and TKKIT_BUDGET_LOG pointing at a file of this run alone whose lines come back as
`result["budgets"]` (a run started inside another run's tests keeps its lines to itself). On a
time-out the child and everything it started are ended; a process the child left running when it
ended by itself is named in `result["leftover"]` and ended by its pid.

`RunLock` says when two checks run on one project at the same time: each spoils the other's
timings and may read the other's half-written files.

Standard library only.
"""
import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile
import time

from tkkit.testing import watch

_TEST_LINE = re.compile(r"^(test\w*) \(([\w.]+)\)")
_SKIP = re.compile(r"(?:^|\.\.\. )skipped (['\"].*)$")
_HEAD = re.compile(r"^(FAIL|ERROR): \S+ \(")
_RAN = re.compile(r"^Ran (\d+) tests? in ([\d.]+)s", re.M)

LOCK_DIR = ".check.lock"
CHECK_PID_ENV = "TKKIT_CHECK_PID"       # set for a check's children: the run that started them


def kill_tree(proc):
    """End a process and what it started (a process pool's workers would outlive it): by its pid,
    never by a name."""
    pid = proc if isinstance(proc, int) else proc.pid
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=watch.CREATE_NO_WINDOW)
    elif isinstance(proc, int):
        try:
            os.kill(pid, 9)
        except OSError:
            pass
    else:
        proc.kill()


def interpreter_info(python=None):
    """What actually runs the tests, asked of the interpreter itself and not of the name it was
    called by: {"path", "version", "tk"} ("tk" is the Tcl/Tk patch level, "" without tkinter). A
    virtual environment's launcher can start another Python than its folder name says."""
    code = ("import sys\nprint(sys.executable)\nprint(sys.version.split()[0])\n"
            "try:\n    import tkinter\n    print(tkinter.Tcl().eval('info patchlevel'))\n"
            "except Exception:\n    print('')\n")
    try:
        out = subprocess.run([python or sys.executable, "-B", "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True, timeout=60,
                             encoding="utf-8", errors="replace",
                             creationflags=watch.CREATE_NO_WINDOW).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        out = []
    out += [""] * 3
    return {"path": out[0] or str(python or sys.executable), "version": out[1] or "?", "tk": out[2]}


def skipped_tests(out):
    """(test, reason) of every skipped test in unittest's verbose output. A test that printed
    before it was skipped has its verdict on a later line, so the last test line seen names it."""
    found = []
    last = "?"
    lines = out.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("=" * 30) and i + 1 < len(lines) and _HEAD.match(lines[i + 1]):
            break                       # the failure blocks quote output; a skip is not read from a quote
        m = _TEST_LINE.match(line)
        if m:
            last = "%s.%s" % (m.group(2), m.group(1))
        s = _SKIP.search(line)
        if s:
            found.append((last, s.group(1)))
    return found


def failure_blocks(out, most=80):
    """The FAIL and ERROR blocks of a unittest run, each whole (at most `most` lines of it): from
    the line of '=' above "FAIL: name (class)" to the next line of '=' or the line of '-' above
    "Ran n tests". Returns a list of lists of lines."""
    lines = out.splitlines()
    blocks, i = [], 0
    while i < len(lines):
        if lines[i].startswith("=" * 30) and i + 1 < len(lines) and _HEAD.match(lines[i + 1]):
            j = i + 2
            while j < len(lines):
                if lines[j].startswith("=" * 30):
                    break
                if lines[j].startswith("-" * 30) and j + 1 < len(lines) and lines[j + 1].startswith("Ran "):
                    break
                j += 1
            block = lines[i:j]
            if len(block) > most:
                block = block[:most] + ["... (%d more line(s))" % (len(block) - most)]
            blocks.append(block)
            i = j
        else:
            i += 1
    return blocks


def run_child(cmd, cwd, seconds, env=None):
    """Run a command in a child process with the window watcher and a time limit. Returns
    {"cmd", "returncode", "output", "timed_out", "seconds", "limit", "polls", "windows",
    "foreground", "callbacks", "leftover", "budgets"}: `windows` are the watcher's violation lines,
    `foreground` the takes the child itself reported, `callbacks` the exceptions inside Tk
    callbacks it reported, `leftover` the processes it left running (ended here, by pid), `budgets`
    the lines the child wrote to its BUDGET log. The log is this run's own, also when the caller's
    environment names one: a run inside another run's tests must not write its lines into the
    outer run's timings."""
    env = watch.background_env(os.environ if env is None else env)
    fd, budget_log = tempfile.mkstemp(prefix="tkkit-budgets-", suffix=".log")
    os.close(fd)
    env["TKKIT_BUDGET_LOG"] = budget_log
    t0 = time.perf_counter()
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=env, encoding="utf-8", errors="replace",
                                creationflags=watch.CREATE_NO_WINDOW)
    except OSError:
        os.remove(budget_log)
        raise
    watcher = watch.Watcher(proc.pid).start()
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(proc)
        out, _ = proc.communicate()
    used = time.perf_counter() - t0
    windows = watcher.stop()
    leftover = []
    for pid, exe in watcher.leftover():
        leftover.append("pid %d (%s) still ran after the run ended; ended now" % (pid, exe))
        kill_tree(pid)
    budgets = []
    try:
        with open(budget_log, encoding="utf-8", errors="replace") as fh:
            budgets = [ln.rstrip("\n") for ln in fh if ln.strip()]
        os.remove(budget_log)
    except OSError:
        pass
    out = out or ""
    return {"cmd": list(cmd), "returncode": proc.returncode, "output": out, "timed_out": timed_out,
            "seconds": used, "limit": seconds, "polls": watcher.polls, "windows": windows,
            "foreground": watch.foreground_lines(out), "callbacks": watch.callback_lines(out),
            "leftover": leftover, "budgets": budgets}


def _suite(res, name, who, seconds):
    """Read a unittest child's output into the suite's result."""
    out = res["output"]
    ran = _RAN.search(out)
    res["name"] = name
    res["ran"] = int(ran.group(1)) if ran else 0
    res["blocks"] = ["\n".join(b) for b in failure_blocks(out)]
    res["not_passed"] = [ln for ln in out.splitlines() if _HEAD.match(ln)]
    res["skipped"] = skipped_tests(out)
    problems = []
    if res["timed_out"]:
        problems.append("%s did not finish in %d s" % (who, seconds))
    elif res["returncode"] != 0:
        problems.append("%s failed (%d not passed)" % (who, len(res["not_passed"])))
    elif res["ran"] == 0:
        problems.append("%s ran 0 tests" % who)
    problems += window_problems(res, who)
    res["problems"] = problems
    res["ok"] = not problems
    return res


def run_suite(python, root, start="tests", pattern="test*.py", seconds=600, env=None):
    """Run `python -B -m unittest discover -v -s <start> -t . -p <pattern>` in `root` through
    `run_child`. Adds to its result: "name", "ran" (tests run), "blocks" (each FAIL/ERROR block as
    one text), "not_passed" (their head lines), "skipped" [(test, reason)], "problems" (why it is
    not ok, in words) and "ok"."""
    cmd = [python, "-B", "-m", "unittest", "discover", "-v", "-s", start, "-t", ".", "-p", pattern]
    res = run_child(cmd, root, seconds, env)
    return _suite(res, "%s (%s)" % (start, pattern), "the tests under %s" % start, seconds)


def find_test_modules(root, folder, include=("test*.py",), exclude=()):
    """The test modules under `root/folder` (its sub-folders too) as dotted names, sorted: the
    files whose name matches a pattern of `include` and none of `exclude`. [] when the folder does
    not exist: a part of a project whose tests are not written yet has nothing to run."""
    top = os.path.join(root, folder)
    found = []
    for where, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
        for name in sorted(files):
            if not name.endswith(".py") or not any(fnmatch.fnmatch(name, p) for p in include):
                continue
            if any(fnmatch.fnmatch(name, p) for p in exclude):
                continue
            rel = os.path.relpath(os.path.join(where, name), root)[:-3]
            found.append(rel.replace(os.sep, ".").replace("/", "."))
    return sorted(found)


def run_modules(python, root, modules, seconds=600, env=None, name=None):
    """Run `python -B -m unittest -v <module> ...` in `root` through `run_child`; the result has
    the same keys as `run_suite`'s."""
    cmd = [python, "-B", "-m", "unittest", "-v"] + list(modules)
    res = run_child(cmd, root, seconds, env)
    name = name or "%d module(s)" % len(modules)
    return _suite(res, name, "the tests of %s" % name, seconds)


def window_problems(res, who):
    """The problems of a child's result that are not a failed test, in words ([] when it stayed
    unseen, raised nothing inside a Tk callback and left no process)."""
    problems = []
    if res["windows"]:
        problems.append("%s showed %d window(s) on the screen or took the foreground"
                        % (who, len(res["windows"])))
    if res["foreground"]:
        problems.append("%s took the foreground %d time(s), given back or not"
                        % (who, len(res["foreground"])))
    if res.get("callbacks"):
        problems.append("%s raised %d exception(s) inside Tk callbacks (tkinter prints them and "
                        "goes on)" % (who, len(res["callbacks"])))
    if res.get("leftover"):
        problems.append("%s left %d process(es) running" % (who, len(res["leftover"])))
    return problems


def print_child(res, write=None):
    """Print what a child's result says beside its own output: the seconds used against the
    limit, the windows seen, the callback exceptions, the processes left, the watcher's count."""
    write = write or (lambda s: print(s))
    for line in res["windows"]:
        write("WINDOW " + line)
    for line in res["foreground"]:
        write("FOREGROUND " + line)
    for line in res.get("callbacks", []):
        write("CALLBACK " + line)
    for line in res.get("leftover", []):
        write("LEFTOVER " + line)
    write("[background] %d window poll(s), %d violation(s); %.1f s of %d s allowed" % (
        res["polls"], len(res["windows"]) + len(res["foreground"]), res["seconds"],
        res.get("limit", 0)))


def print_suite(res, write=None, tail=25):
    """Print a suite's result for a person: the last lines of the run, each skip, each test that
    did not pass and its whole block, the BUDGET lines, then `print_child`."""
    write = write or (lambda s: print(s))
    out = res["output"]
    if res["timed_out"]:
        write("TIMED OUT after %.0f s: %s" % (res["seconds"], " ".join(res["cmd"][3:])))
    lines = out.strip().splitlines()
    if res.get("blocks"):                   # the blocks follow whole: the end of the run is its count
        ran = [i for i, ln in enumerate(lines) if ln.startswith("Ran ")]
        lines = lines[ran[-1]:] if ran else lines[-3:]
    write("\n".join(lines[-tail:]))
    for name, why in res.get("skipped", []):
        write("SKIPPED %s: %s" % (name, why))
    for line in res.get("not_passed", []):
        write("NOT PASSED " + line)
    for block in res.get("blocks", []):
        write(block)
    for line in res["budgets"]:
        write("BUDGET " + line)
    print_child(res, write)


class RunLock(object):
    """Two checks on one project at the same time spoil each other: the timings of both are taken
    on a loaded machine, and one reads what the other is writing. Every run writes a file of its
    own into `<root>/.check.lock/` and removes it at its end; `others()` are the runs whose
    process is alive now (a file left by a run that died is removed). The run that started this
    process (TKKIT_CHECK_PID) is not another run."""

    def __init__(self, root, what):
        self.folder = os.path.join(root, LOCK_DIR)
        self.what, self.path = what, None

    def others(self):
        """The other live runs on this project, as [{"pid", "what", "started"}, ...]."""
        parent = os.environ.get(CHECK_PID_ENV, "")
        found = []
        try:
            names = sorted(os.listdir(self.folder))
        except OSError:
            return found
        for name in names:
            path = os.path.join(self.folder, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    run = json.load(fh)
                pid = int(run["pid"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if pid == os.getpid() or str(pid) == parent:
                continue
            if watch.alive(pid, run.get("created")):
                found.append({"pid": pid, "what": run.get("what", "?"), "started": run.get("started", "")})
            else:
                try:
                    os.remove(path)
                except OSError:
                    pass
        return found

    def acquire(self):
        """Write this run's file; returns the other live runs (see `others`)."""
        beside = self.others()
        try:
            os.makedirs(self.folder, exist_ok=True)
            self.path = os.path.join(self.folder, "%d.json" % os.getpid())
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "created": watch.created(os.getpid()),
                           "what": self.what, "started": time.strftime("%H:%M:%S")}, fh)
        except OSError:
            self.path = None
        return beside

    def release(self):
        """Remove this run's file (and the folder when it was the last)."""
        if self.path:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.path = None
        try:
            os.rmdir(self.folder)
        except OSError:
            pass

    def __enter__(self):
        self.beside = self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
        return False


def describe_run(run):
    """One line for another run of `RunLock.others()`."""
    return "pid %d (%s, started %s)" % (run["pid"], run["what"], run["started"] or "?")
