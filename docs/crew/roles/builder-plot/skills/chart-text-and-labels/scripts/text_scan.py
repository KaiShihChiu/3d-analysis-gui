#!/usr/bin/env python3
"""Scans semlab/plot for chart-text mistakes that tests did not see (L-22, L-52). Opens no window.

- `.measure(` anywhere but the one cache, `Chart._text_width` in semlab/plot/core.py (L-22: 95 uncached
  measures took 14 ms of a 26 ms die-map build).
- `nametofont(`: on Python 3.8 it has no `root=` argument, and the fallback handed "TkDefaultFont" to Tk as a
  family, which drew serif text (L-52). Use `core.ui_family(widget)` or
  `tkfont.Font(root=w, name="TkDefaultFont", exists=True)`.
- a font tuple or `family=` whose family is a named font ("TkDefaultFont", "TkTextFont", ...).

  python text_scan.py [--repo <root>] [files ...]     exit 1 on a finding, one OK line otherwise

A line that must stay carries the comment `# text-ok`.
"""
import argparse
import re
import sys
from pathlib import Path

CACHE_FILE = "semlab/plot/core.py"
CACHE_DEF = "def _text_width"
NAMED = r"Tk(Default|Text|Fixed|Heading|Caption|SmallCaption|Icon|Menu|Tooltip)Font"
PATTERNS = [
    (r"\.measure\(", "font measure outside Chart._text_width (use p.text_width / self.text_width)"),
    (r"\bnametofont\(", "nametofont (no root= on Python 3.8; use core.ui_family)"),
    (r"family\s*=\s*['\"]" + NAMED + r"['\"]|(?<![\w.])\(\s*['\"]" + NAMED + r"['\"]\s*,|return\s+['\"]" + NAMED
     + r"['\"]", "a named font used as a family"),
]


def scan_file(path, rel):
    found = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_cache = False
    cache_indent = None
    for n, line in enumerate(lines, 1):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if rel == CACHE_FILE:
            if stripped.startswith(CACHE_DEF):
                in_cache, cache_indent = True, indent
            elif in_cache and stripped and indent <= cache_indent:
                in_cache = False
        if not stripped or stripped.startswith("#") or "text-ok" in line:
            continue
        if stripped.startswith(('"', "'")):
            continue          # docstring lines
        for pat, what in PATTERNS:
            if re.search(pat, line):
                if what.startswith("font measure") and in_cache:
                    continue
                found.append("%s:%d: %s: %s" % (rel, n, what, stripped[:100]))
    return found


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    if a.files:
        files = [(Path(f).resolve(), Path(f).as_posix()) for f in a.files]
    else:
        files = [(p, p.relative_to(root).as_posix()) for p in sorted((root / "semlab" / "plot").rglob("*.py"))]
    found = []
    for path, rel in files:
        found += scan_file(path, rel)
    for line in found:
        print(line)
    if found:
        print("FAIL text scan: %d file(s), %d finding(s)" % (len(files), len(found)))
        return 1
    print("OK text scan: %d file(s), no font measure outside the cache, no nametofont, no named font as a family"
          % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
