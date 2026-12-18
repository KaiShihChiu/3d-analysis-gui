"""Five commands that each prove a part are run in part, and the part skipped is the one that
broke. This is the one command: it runs everything unattended and unseen, prints what a person
needs to act on, writes the report, and exits 0 or 1.

    python checks/check.py                  # tests + scans + walk (layout, charts, captures) + report
    python checks/check.py --quick          # tests with TKKIT_QUICK=1; the walk at its first size and dpi
    python checks/check.py --only tests     # one part: tests | layout | scans | walk
    python checks/check.py --only layout    # the walk without captures: geometry and chart rules only
    python checks/check.py --stage N        # the exit gates of stage N and every stage before it (checks/stage.py);
                                            # --windows also runs the gates that open (invisible) windows

The first line printed is the interpreter that runs the children, asked of the interpreter itself
(path, Python version, Tk version): a suite that passed on another Python has proved nothing.

What each part does:
    tests   `python -B -m unittest discover -v -s tests -t .` in a child process, the window watcher
            beside it and a time limit. Printed: the end of the run, every skip with its reason,
            every FAIL and ERROR block whole, every BUDGET line (timing verdicts, met ones too),
            the windows seen, exceptions inside Tk callbacks, processes left running,
            `[background] N window poll(s), M violation(s); S s of LIMIT s allowed`.
    scans   the source scans of tkkit.testing.scans over the product, the tests and the tools.
    walk    tools/walk/walk.py in a child process, watched the same way: every tab and state at
            every window size and dpi; its lines and the layout result are printed.
    layout  the same walk without captures.
Then `report/index.html` is written from all of it and its path printed.

Exit 0 only when every suite passed, no window was seen, no exception was raised inside a Tk
callback, no process was left, no scan finding, no widget moved, no chart rule broken, no timing
outlier. A part that has nothing to run (no tests folder, no steps file) says so and does not
fail. A timing line that was not measured is counted and printed apart; it is never "met".

Two checks on one project at the same time spoil each other's timings: this command refuses to
start (exit 2) while another check or walk runs on the project, and names it. `--beside` runs
anyway. Children read and write UTF-8, and their output is read with undecodable bytes replaced.

The parts of a project built by several people have a command each, for their own suites only:
`checks/data.py`, `compute.py`, `charts.py`, `interface.py`, `test.py` (see PART_SUITES). They
print their duration and one summary line, exit 0 or 1, pass with "no tests yet in <folder>" when
a folder they name does not exist, and only warn when another run is under way.

`checks/config.json` (optional) overrides what is found by convention:
    {"product": ["myapp", "tkkit"], "tests": ["tests"], "support": ["tools", "checks", "tkkit/testing"],
     "no_tk": ["myapp/data", "myapp/core"], "allowed_imports": ["numpy", "PIL"],
     "token_modules": ["myapp/ui/look.py"], "python": "3.8",
     "test_seconds": 900, "walk_seconds": 600, "steps": "tools/walk/steps.py", "report": "report",
     "parts": {"data": {"suites": [["tests/data", ["test*.py"], []]]}}, "prove_watcher": true}
With "python" set, a run by another Python version fails. "token_modules" names the product's
own modules that define tokens: literal sizes and colours are not findings there.

Other options: `--root DIR` (the project to check; default: the folder above this file),
`--timeout S` (for the tests), `--report DIR`, `--python EXE`. Standard library only; no window is
ever opened by this process.
"""
import sys

sys.dont_write_bytecode = True      # before the kit is imported: a check leaves no __pycache__ behind

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
if KIT not in sys.path:
    sys.path.insert(0, KIT)

from tkkit.testing import report, runner, scans, timing, watch  # noqa: E402

PARTS = ("tests", "layout", "scans", "walk")
NOT_PRODUCT = ("tests", "tools", "checks", "docs", "report", "sample_data", "scripts")

# The suites of each part's own command: (folder, file patterns taken, file patterns left out).
PART_SUITES = {
    "data": {"suites": [("tests/data", ("test*.py",), ())]},
    "compute": {"suites": [("tests/core", ("test*.py",), ())]},
    "charts": {"suites": [("tests/kit", ("test_plot_*.py",), ()),
                          ("tests/ui", ("test_charts.py",), ())]},
    "interface": {"suites": [("tests/kit", ("test*.py",), ("test_plot_*.py", "test_testing_*.py")),
                             ("tests/ui", ("test*.py",), ("test_charts.py",))]},
    "test": {"suites": [("tests/kit", ("test_testing_*.py",), ()),
                        ("tests/e2e", ("test*.py",), ())], "scans": True, "walk": True},
}


def load_config(root):
    """The project's conventions, overridden by `checks/config.json` when it exists."""
    product = []
    for name in sorted(os.listdir(root)):
        if name.startswith(".") or name in NOT_PRODUCT:
            continue
        if os.path.isfile(os.path.join(root, name, "__init__.py")):
            product.append(name)
    no_tk = [p + "/" + sub for p in product for sub in ("data", "core")
             if os.path.isdir(os.path.join(root, p, sub))]
    cfg = {"product": product, "tests": ["tests"], "support": ["tools", "checks", "tkkit/testing"],
           "no_tk": no_tk, "allowed_imports": list(scans.DEFAULT_ALLOWED_IMPORTS), "token_modules": [],
           "python": "",
           "test_seconds": 900, "walk_seconds": 600, "steps": "tools/walk/steps.py", "report": "report",
           "parts": {}}
    path = os.path.join(root, "checks", "config.json")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            cfg.update(json.load(fh))
    return cfg


def has_tests(root, folder):
    """Whether a tests folder holds any test file."""
    return bool(runner.find_test_modules(root, folder))


def new_results(root, command):
    """The empty results of a run (the data of `tkkit.testing.report`)."""
    return {"title": "Check report", "project": os.path.basename(root), "command": command,
            "tests": [], "timing": [], "walks": [], "windows": {"polls": 0, "violations": []}}


def child_env(a):
    """The environment of this run's children."""
    env = dict(os.environ)
    env[runner.CHECK_PID_ENV] = str(os.getpid())
    if a.quick:
        env["TKKIT_QUICK"] = "1"
    return env


def say_interpreter(a, cfg, results, problems):
    """Print, first of all, what runs the children; a version other than the configured one is a
    problem."""
    info = runner.interpreter_info(a.python)
    text = "Python %s%s" % (info["version"], ", Tk %s" % info["tk"] if info["tk"] else ", no tkinter")
    print("python: %s (%s)" % (info["path"], text), flush=True)
    results["interpreter"] = "%s (%s)" % (text, info["path"])
    want = str(cfg.get("python") or "")
    if want and not (info["version"] == want or info["version"].startswith(want + ".")):
        problems.append("the tests ran with Python %s; checks/config.json asks for %s"
                        % (info["version"], want))


def prove_watcher(cfg, results, problems):
    """A count of 0 windows seen proves nothing until the watcher was seen to report one. Before
    anything runs, a probe child shows a window of 4 x 4 pixels, 1/255 opaque, under every other
    window, for half a second, and the watcher must report it and nothing else. A run started by
    another check (TKKIT_CHECK_PID) leaves the proof to that one. `"prove_watcher": false` in the
    config turns it off."""
    if os.environ.get(runner.CHECK_PID_ENV):
        print("watcher: proved by the run that started this one")
        return
    if not cfg.get("prove_watcher", True):
        print("watcher: NOT PROVED (turned off in checks/config.json)")
        return
    got = watch.self_check()
    results["windows"]["proved"] = got["ok"]
    if got["ok"] is None:
        print("watcher: NOT CHECKED: %s; windows are not watched in this run" % got["why"])
    elif got["ok"]:
        print("watcher: OK, it reported the probe window on the screen and no other (%d polls)" % got["polls"])
    else:
        print("watcher: FAIL, %s" % got["why"])
        for line in got["seen"]:
            print("  seen: " + line)
        problems.append("the window watcher is not proved (%s): its count of windows seen means "
                        "nothing" % got["why"])


def take_suite(res, results, problems):
    """Print one suite's result and add it to the results and the problems."""
    runner.print_suite(res)
    problems += res["problems"]
    results["tests"].append({k: res[k] for k in ("name", "ok", "ran", "seconds", "not_passed", "blocks",
                                                  "skipped", "problems")})
    for line in res["budgets"]:
        parsed = timing.parse_budget_line(line)
        if parsed:
            results["timing"].append(parsed)
            if parsed["verdict"] == "outlier" and res["ok"]:
                problems.append("a timing outlier: %s" % parsed["test"])
    results["windows"]["polls"] += res["polls"]
    results["windows"]["violations"] += res["windows"] + res["foreground"]


def part_tests(root, cfg, a, results, problems):
    """Run the suites; print them; add them to the results."""
    for folder in cfg["tests"]:
        if not has_tests(root, folder):
            print("tests: no test file under %s (nothing to run)" % folder)
            continue
        res = runner.run_suite(a.python, root, start=folder, seconds=a.timeout or cfg["test_seconds"],
                               env=child_env(a))
        take_suite(res, results, problems)


def part_suites(root, cfg, a, suites, results, problems):
    """Run the listed suites of one part, each as its modules; a folder that is not there yet, or
    holds none of the files asked, says so and passes."""
    for folder, include, exclude in suites:
        modules = runner.find_test_modules(root, folder, tuple(include), tuple(exclude))
        what = folder if tuple(include) == ("test*.py",) else "%s (%s)" % (folder, ", ".join(include))
        if not modules:
            print("no tests yet in %s" % what)
            continue
        res = runner.run_modules(a.python, root, modules, seconds=a.timeout or cfg["test_seconds"],
                                 env=child_env(a), name=what)
        take_suite(res, results, problems)


def part_scans(root, cfg, results, problems):
    """Scan the sources; print each finding; add them to the results."""
    found, n = scans.scan_tree(root, product=cfg["product"], tests=cfg["tests"], support=cfg["support"],
                               no_tk=cfg["no_tk"], allowed_imports=cfg["allowed_imports"],
                               token_modules=cfg.get("token_modules", ()))
    for f in found:
        print("SCAN " + scans.format_finding(f))
    print("scanned %d file(s) with Python %s: %d finding(s)" % (n, sys.version.split()[0], len(found)))
    results["scans"] = {"files": n, "findings": [f._asdict() for f in found]}
    if found:
        problems.append("%d scan finding(s)" % len(found))


def part_walk(root, cfg, a, results, problems, captures, out_dir):
    """Run the walk in a child process; print its lines; add its steps to the results."""
    steps = os.path.join(root, cfg["steps"])
    if not os.path.isfile(steps):
        print("walk: no %s (nothing to walk)" % cfg["steps"])
        return
    cmd = [a.python, "-B", os.path.join(KIT, "tools", "walk", "walk.py"), "--steps", steps, "--out", out_dir]
    if a.quick:
        cmd.append("--quick")
    if not captures:
        cmd.append("--no-capture")
    res = runner.run_child(cmd, root, cfg["walk_seconds"], env=child_env(a))
    print(res["output"].rstrip())
    runner.print_child(res)
    results["windows"]["polls"] += res["polls"]
    results["windows"]["violations"] += res["windows"] + res["foreground"]
    problems += runner.window_problems(res, "the walk")
    if res["timed_out"]:
        problems.append("the walk did not finish in %d s" % cfg["walk_seconds"])
        return
    try:
        with open(os.path.join(out_dir, "walk.json"), encoding="utf-8", errors="replace") as fh:
            walked = json.load(fh)
    except (OSError, ValueError) as e:
        problems.append("the walk left no result (%s); it ended with exit code %s" % (e, res["returncode"]))
        return
    results["walks"] = walked.get("walks", [])
    if walked.get("title"):
        results["title"] = walked["title"]
    if res["returncode"] != 0:
        problems.append("the walk failed (see its lines above and the report)")


def finish(results, problems, out_dir, what, t0):
    """Write the report, print the summary lines and the verdict; returns the exit code."""
    print("== result ==")
    path = report.build_report(results, out_dir)
    c = report.summarize(results)
    if c["steps"]:
        print("layout: %d step(s), %d widget(s) moved, %d outside their parent, %d text(s) cut, "
              "%d chart rule violation(s)" % (c["steps"], c["moved"], c["overflow"], c["cut"],
                                              c["chart_violations"]))
    print("timing: %d met, %d noted, %d outlier(s), %d not shown, %d not measured" % (
        c["met"], c["noted"], c["outliers"], c["not_shown"], c["not_measured"]))
    print("windows: %d poll(s), %d seen" % (results["windows"]["polls"], c["windows"]))
    print("report: %s" % path)
    if not c["ok"] and not problems:
        problems.append("the report's summary is FAIL")
    seconds = time.perf_counter() - t0
    if problems:
        print("FAIL (%s, %.1f s):" % (what, seconds))
        for line in problems:
            print("  - " + line)
        return 1
    if not c["tests_ran"] and not c["steps"] and "scans" not in results:
        print("OK (%s, %.1f s): no tests yet" % (what, seconds))
        return 0
    watched = "no window seen" if results["windows"]["polls"] else "no window watched"
    print("OK (%s, %.1f s): %d test(s), %d step(s), %s%s" % (
        what, seconds, c["tests_ran"], c["steps"], watched,
        "; %d timing(s) not measured" % c["not_measured"] if c["not_measured"] else ""))
    return 0


def _stdout_safe():
    """A child's line with a character the console cannot show must not end the check."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _options(prog, description):
    p = argparse.ArgumentParser(prog=prog, description=description)
    p.add_argument("--quick", action="store_true", help="TKKIT_QUICK=1 for the tests; the walk at one size")
    p.add_argument("--root", default=KIT, help="the project to check (default: the folder above checks/)")
    p.add_argument("--timeout", type=int, default=0, help="seconds a suite may take (default 900)")
    p.add_argument("--report", default=None, help="the report folder (default report)")
    p.add_argument("--python", default=sys.executable, help="the interpreter the children run with")
    return p


def run_stage_gates(args):
    """`check.py --stage N [--windows] [--root DIR]`: the exit gates of the stages (checks/stage.py,
    which opens no window unless --windows is given; its window gates call the parts of this script)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("tkkit_stage", os.path.join(HERE, "stage.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.main(args)


def main(argv=None):
    """The command line of the whole check; returns the exit code (0 passed, 1 failed, 2 refused
    because another run is under way on the project)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if any(x == "--stage" or x.startswith("--stage=") for x in args):
        return run_stage_gates(args)
    p = _options("python checks/check.py", "Run the tests, the scans and the walk unseen; write the report.")
    p.add_argument("--only", choices=PARTS, help="one part only")
    p.add_argument("--beside", action="store_true", help="run although another check runs on the project")
    a = p.parse_args(argv)
    _stdout_safe()
    root = os.path.abspath(a.root)
    cfg = load_config(root)
    out_dir = os.path.abspath(os.path.join(root, a.report or cfg["report"]))
    t0 = time.perf_counter()
    results = new_results(root, "python checks/check.py " + " ".join(argv if argv is not None else sys.argv[1:]))
    problems = []
    say_interpreter(a, cfg, results, problems)
    parts = [a.only] if a.only else ["tests", "scans", "walk"]
    with runner.RunLock(root, "check.py " + ", ".join(parts)) as lock:
        if lock.beside and not a.beside:
            print("REFUSED: another check runs on this project: %s. Two runs at once spoil each "
                  "other's timings. Wait for it, or pass --beside."
                  % "; ".join(runner.describe_run(r) for r in lock.beside))
            return 2
        for run in lock.beside:
            print("BESIDE %s: timings of this run are taken on a machine that is not quiet"
                  % runner.describe_run(run))
        if parts != ["scans"]:
            prove_watcher(cfg, results, problems)
        for part in parts:
            print("== %s ==" % part, flush=True)
            if part == "tests":
                part_tests(root, cfg, a, results, problems)
            elif part == "scans":
                part_scans(root, cfg, results, problems)
            else:
                part_walk(root, cfg, a, results, problems, captures=(part == "walk"), out_dir=out_dir)
        return finish(results, problems, out_dir, ", ".join(parts), t0)


def part_main(name, argv=None):
    """The command line of one part's own check (`checks/<name>.py`): that part's suites only,
    then its duration and one summary line; returns 0 or 1."""
    p = _options("python checks/%s.py" % name, "Run the %s part's own suites unseen." % name)
    a = p.parse_args(argv)
    _stdout_safe()
    root = os.path.abspath(a.root)
    cfg = load_config(root)
    spec = dict(PART_SUITES.get(name, {}))
    spec.update(cfg.get("parts", {}).get(name, {}))
    out_dir = os.path.abspath(os.path.join(root, a.report or cfg["report"], "parts", name))
    t0 = time.perf_counter()
    results = new_results(root, "python checks/%s.py %s" % (name, " ".join(argv if argv is not None else sys.argv[1:])))
    results["title"] = "Check report: %s" % name
    problems = []
    say_interpreter(a, cfg, results, problems)
    with runner.RunLock(root, "%s.py" % name) as lock:
        for run in lock.beside:
            print("BESIDE %s: timings of this run are taken on a machine that is not quiet"
                  % runner.describe_run(run))
        prove_watcher(cfg, results, problems)
        print("== %s: tests ==" % name, flush=True)
        part_suites(root, cfg, a, spec.get("suites", []), results, problems)
        if spec.get("scans"):
            print("== %s: scans ==" % name, flush=True)
            part_scans(root, cfg, results, problems)
        if spec.get("walk"):
            print("== %s: walk ==" % name, flush=True)
            part_walk(root, cfg, a, results, problems, captures=True, out_dir=out_dir)
        return finish(results, problems, out_dir, name, t0)


if __name__ == "__main__":
    sys.exit(main())
