#!/usr/bin/env python3
"""Scans tests/ui (and any extra files given, such as the run's probes) for code that would reach the owner's
desktop (L-45, L-15, L-44): a Tk root or Toplevel made outside the background helpers, focus or stacking calls,
screen grabs, reads of the system clipboard, and process kills by pattern. It opens no window and imports nothing
from semlab.

  python desktop_scan.py [--repo <root>] [extra.py ...]     exit 1 when a line is found

A line that must stay (a test that asserts the call is refused, say) carries the comment `# desktop-ok`.
"""
import argparse
import re
import sys
from pathlib import Path

EXEMPT = {"tests/ui/helpers.py"}   # background_root lives here
PATTERNS = [
    (r"\bTk\(\s*\)|tk\.Tk\(", "a Tk root outside background_root"),
    (r"\bToplevel\(", "a Toplevel outside background.follow / place_window"),
    (r"focus_force\(|\.lift\(|-topmost|grab_set\(", "focus or stacking call"),
    (r"ImageGrab|pyautogui|mss\(", "screen grab instead of background.capture"),
    (r"clipboard_get\(", "reads the owner's clipboard"),
    (r"taskkill\s+/FI|cmdline\(\)", "kill by pattern instead of by a PID you started"),
]


def scan(files, root):
    found = []
    for f in files:
        rel = f.relative_to(root).as_posix() if f.is_absolute() and root in f.parents else str(f)
        if rel in EXEMPT:
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if "desktop-ok" in line or line.lstrip().startswith("#"):
                continue
            for pat, what in PATTERNS:
                if re.search(pat, line):
                    found.append("%s:%d: %s: %s" % (rel, n, what, line.strip()[:100]))
    return found


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("extra", nargs="*")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    files = sorted((root / "tests" / "ui").glob("*.py")) + [Path(p).resolve() for p in a.extra]
    found = scan(files, root)
    for line in found:
        print(line)
    print("%s desktop scan: %d file(s), %d finding(s)" % ("FAIL" if found else "OK", len(files), len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
