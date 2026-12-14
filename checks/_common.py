"""Shared body of the role checks. Run by `crew check` / `crew integrate` with the crew's own
Python in isolated mode, so everything about the product is done through the project's Python 3.8
(.venv), never through the interpreter that runs this file."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))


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
        r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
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
        try:
            r = subprocess.run([py, "-B", "-m", "unittest", "discover", "-s", d, "-t", ".", "-p", "test*.py"],
                               cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               universal_newlines=True, timeout=test_seconds)
        except subprocess.TimeoutExpired:
            problems.append("tests under %s did not finish in %d s" % (d, test_seconds))
            continue
        tail = r.stdout.strip().splitlines()[-25:]
        print("\n".join(tail))
        if r.returncode != 0:
            problems.append("tests under " + d + " failed")
        elif "Ran 0 tests" in r.stdout:
            problems.append("tests under " + d + " ran 0 tests")

    if problems:
        print("FAIL (%s):" % role)
        for p in problems:
            print("  - " + p)
        return 1
    print("OK (%s)" % role)
    return 0
