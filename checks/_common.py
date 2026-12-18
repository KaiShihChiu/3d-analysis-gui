"""Shared body of the role checks. Run by `crew check` / `crew integrate` with the crew's own
Python in isolated mode, so everything about the product is done through the project's Python 3.8
(.venv), never through the interpreter that runs this file."""
import os
import re
import subprocess
import tempfile
import sys

ROOT =os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import _watch  # noqa: E402  (beside this file; the crew runs checks in isolated mode)


def _kill_tree(proc):
    """Ends a test process and what it started (a process pool's workers would outlive it)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        proc.kill()


_TEST_LINE = re.compile(r"^(test\w*) \(([\w.]+)\)")
_SKIP = re.compile(r"(?:^|\.\.\. )skipped (['\"].*)$")


def skipped_tests(out):
    """(test, reason) of every skipped test in the verbose output of unittest. A test that printed
    before it was skipped has its verdict on a later line, so the last test line seen names it."""
    found = []
    last = "?"
    for line in out.splitlines():
        m = _TEST_LINE.match(line)
        if m:
            last = "%s.%s" % (m.group(2), m.group(1))
        s = _SKIP.search(line)
        if s:
            found.append((last, s.group(1)))
    return found


def failure_blocks(out, most=60):
    """The FAIL and ERROR blocks of a unittest run, each whole (at most `most` lines of it): from the
    line of '=' above "FAIL: name (class)" to the next line of '=' or the line of '-' above "Ran n tests"."""
    lines = out.splitlines()
    blocks, i = [], 0
    while i < len(lines):
        if (lines[i].startswith("=" * 30) and i + 1 < len(lines)
                and re.match(r"^(FAIL|ERROR): \S+ \(", lines[i + 1])):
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


def venv_python():
    for rel in (os.path.join(".venv", "Scripts", "python.exe"), os.path.join(".venv", "bin", "python")):
        p = os.path.join(ROOT, rel)
        if os.path.isfile(p):
            return p
    return None


def _py_files(rel_dir):
    top = os.path.join(ROOT, rel_dir)
    out = []
    for folder, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        out += [os.path.join(folder, f) for f in files if f.endswith(".py")]
    return out


def run(role, src_dirs=(), test_dirs=(), no_tk_dirs=(), required_files=(), test_seconds=240):
    """Exit 0 when the role's area passes, 1 with the reasons otherwise."""
    # A test's output may hold a character the console's code page has not (a traceback quoting a
    # file, a sign in a message): the check must still say its verdict.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    problems = []
    py = venv_python()
    if py is None:
        print("FAIL: no .venv with Python 3.8 in the repository root")
        return 1

    for rel in required_files:
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p) or os.path.getsize(p) < 400:
            problems.append("missing or nearly empty: " + rel)

    scan_dirs = [d for d in list(src_dirs) + list(test_dirs) if os.path.isdir(os.path.join(ROOT, d))]
    if scan_dirs:
        cmd = [py, "-B", os.path.join(HERE, "_scan.py")]
        for d in no_tk_dirs:
            cmd += ["--no-tk", d]
        cmd += scan_dirs
        r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                           errors="replace")
        print(r.stdout.rstrip())
        if r.returncode != 0:
            problems.append("static scan failed (Python 3.8 syntax, allowed imports, layering)")

    has_code = any(_py_files(d) for d in src_dirs)
    for d in test_dirs:
        tests = [f for f in _py_files(d) if os.path.basename(f).startswith("test")]
        if not tests:
            if has_code:
                problems.append("no test files under " + d + " although the role has code")
            continue
        # Decision D-18: the tests run in the background. A window of theirs that is seen on the
        # screen or takes the foreground fails the check, whatever the tests themselves say.
        # Every verdict of a timing budget, met ones too, is written by the tests to this file
        # (tests/ui/helpers.py `_budget_log`) and printed below: a passing timing test leaves its numbers
        # (builder-ui's request after W6-ui-after-scope). A caller's own SEMLAB_BUDGET_LOG is kept.
        env = dict(os.environ)
        budget_log, own_log = env.get("SEMLAB_BUDGET_LOG"), False
        if not budget_log:
            fd, budget_log = tempfile.mkstemp(prefix="semlab-budgets-", suffix=".log")
            os.close(fd)
            own_log = True
            env["SEMLAB_BUDGET_LOG"] = budget_log
        proc = subprocess.Popen([py, "-B", "-m", "unittest", "discover", "-v", "-s", d, "-t", ".", "-p", "test*.py"],
                                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, encoding="utf-8", errors="replace",
                                env=_watch.background_env(env),
                                creationflags=_watch.CREATE_NO_WINDOW)
        watcher = _watch.Watcher(proc.pid).start()
        timed_out = False
        try:
            out, _ = proc.communicate(timeout=test_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc)
            out, _ = proc.communicate()
        seen = watcher.stop()
        if seen:
            problems.append("tests under %s showed %d window(s) to the owner (decision D-18: tests run "
                            "in the background)" % (d, len(seen)))
            for line in seen[:10]:
                print("WINDOW " + line)
        if timed_out:
            problems.append("tests under %s did not finish in %d s" % (d, test_seconds))
            continue
        tail = out.strip().splitlines()[-25:]
        print("\n".join(tail))
        # The tail does not name a skip (a budget not taken on a loaded machine is one): name each.
        for name, why in skipped_tests(out):
            print("SKIPPED %s: %s" % (name, why))
        # ... and every test that did not pass, which the tail holds only for the last of them.
        for line in out.splitlines():
            if re.match(r"^(FAIL|ERROR): \S+ \(", line):
                print("NOT PASSED " + line)
        # ... each with its whole message: two failures cut each other's out of the tail.
        for block in failure_blocks(out):
            print("\n".join(block))
        if own_log:
            try:
                with open(budget_log, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        print("BUDGET " + line.rstrip("\n"))
                os.remove(budget_log)
            except OSError:
                pass
        print("[background] %d window poll(s), %d violation(s)" % (watcher.polls, len(seen)))
        # The watcher polls every 40 ms: a take of the foreground that is given back within a few
        # ms passes between two polls. The background mode itself writes a line when it gave one
        # back (semlab/ui/background.py, tests/plot/paint_probe.py): that line fails the check too
        # (builder-ui's request after W3-ui-train-facts; the owner's work must not lose the focus).
        took = [ln for ln in out.splitlines()
                if ln.startswith("[background]") and "took the foreground" in ln]
        if took:
            problems.append("tests under %s took the foreground from the owner's window %d time(s), "
                            "given back or not (decision D-18)" % (d, len(took)))
            for line in took[:10]:
                print("FOREGROUND " + line)
        if proc.returncode != 0:
            problems.append("tests under " + d + " failed")
        elif "Ran 0 tests" in out:
            problems.append("tests under " + d + " ran 0 tests")

    if problems:
        print("FAIL (%s):" % role)
        for p in problems:
            print("  - " + p)
        return 1
    print("OK (%s)" % role)
    return 0


def run_steps(role, steps):
    """Extra steps of a role's check: scripts the steward wrote from the role's lessons (decision D-19).

    `steps` is a list of (rule, path relative to the repository, extra arguments). Each runs with the
    crew's Python and `--repo <root>`; a script that is not there is skipped and said. Returns the
    number of steps that failed."""
    root = os.path.dirname(HERE)
    failed = 0
    for rule, rel, args in steps:
        path = os.path.join(root, *rel.split("/"))
        if not os.path.isfile(path):
            print("%s: no script at %s (skipped)" % (rule, rel))
            continue
        done = subprocess.run([sys.executable, "-I", path, "--repo", root] + list(args),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True, errors="replace", timeout=120)
        print(done.stdout.strip())
        if done.returncode:
            failed += 1
            print("FAIL (%s): %s, %s" % (role, rule, rel))
    return failed
