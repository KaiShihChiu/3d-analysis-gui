"""Wait for the next thing the owner sends from the sketchpad, print it, and end.

    python -m sketchpad.watch [--for SECONDS] [--base FOLDER]
    python -m sketchpad.watch --seen FILE [FILE ...]      mark notifications as read

While it waits it touches outbox/.watching every few seconds, which is how the window knows to
say "Claude is waiting for it". It ends with the notifications as lines on stdout (one per file,
then what each holds) as soon as there is one, or with "nothing sent" when the time is over.
"""
import argparse
import json
import sys
import time

from . import render, simulate, store

POLL_S = 2.0


def report(base, paths) -> None:
    for path in paths:
        with open(path, encoding="utf-8") as f:
            note = json.load(f)
        print("SKETCHPAD %s: case %s \"%s\" rev %s; planes %s" % (
            note["kind"], note["case"], note["title"], note["rev"], ", ".join(note["planes"]) or "none"))
        print("  notification: " + path)
        for file in note["files"]:
            print("  picture: " + file)
        if note["comment"]:
            print("  comment: " + note["comment"])
        try:
            case = store.load_case(base, note["case"])
        except (OSError, ValueError):
            continue
        if case.get("nm_per_grid"):
            print("  scale: 1 grid square (%d sheet units) = %s nm" % (store.GRID, case["nm_per_grid"]))
        if "XY" in note["planes"]:
            print("  as a SEM image (SEM.png, sem_raw.png): " + simulate.words(case))
        if case.get("note"):
            print("  owner's words: " + case["note"].replace("\n", " / "))
        for plane in note["planes"]:
            for line in render.describe(case, plane):
                print("  %s: %s" % (plane, line))
        print("  answer in: " + store.reply_path(base, note["case"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m sketchpad.watch")
    ap.add_argument("--for", dest="seconds", type=float, default=7000.0)
    ap.add_argument("--base", default=store.BASE)
    ap.add_argument("--seen", nargs="+", default=None)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.seen:
        for path in args.seen:
            print("seen: " + store.mark_seen(path))
        return 0
    end = time.time() + args.seconds
    while True:
        store.heartbeat(args.base)
        paths = store.pending(args.base)
        if paths:
            report(args.base, paths)
            return 0
        if time.time() >= end:
            print("nothing sent in %d s" % args.seconds)
            return 0
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main())
