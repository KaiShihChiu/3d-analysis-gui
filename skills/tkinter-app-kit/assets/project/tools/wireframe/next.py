"""Start round N+1: a new round folder with a copy of the latest wireframe.json and a changes.md
that lists every comment and mark of round N, to be answered one by one.

    python -m tools.wireframe.next docs/wireframes/recipe          (or its latest round-N folder)

A round that was approved gets no next round (use to_spec); a round without feedback.json is refused
(drop the downloaded feedback.json into its folder first). Then index.html is rebuilt.
"""
import argparse
import os
import shutil
import sys

from tools.wireframe import feedback, render, rounds


def skeleton(fb, n):
    """The text of changes.md for the comments of round `n`."""
    lines = ["# Changes in round %d, answering the comments of round %d" % (n + 1, n), "",
             "Answer every entry below: `Answer: done` or `Answer: not done`, then `Note:` with what changed",
             "or why not. The page shows these answers beside each comment. Edit wireframe.json to match.", ""]
    for c in fb.get("comments", []):
        where = {"whole": "whole app", "page": "page " + c.get("page", ""), "region": "region " + c.get("region", "")}[c["scope"]]
        verdict = c["verdict"] or "no verdict"
        lines += ["## %s | %s | %s" % (c["id"], where, verdict), "> " + c.get("text", "").replace("\n", "\n> "),
                  "View: " + feedback.view_text(c["view"]), "Answer:", "Note:", ""]
    for m in fb.get("marks", []):
        lines += ["## %s | mark (%s) on region %s" % (m["id"], m["shape"], m.get("region") or "none"),
                  "> " + m.get("text", "").replace("\n", "\n> "), "View: " + feedback.view_text(m["view"]),
                  "Answer:", "Note:", ""]
    if not fb.get("comments") and not fb.get("marks"):
        lines += ["(round %d had no comments)" % n, ""]
    return "\n".join(lines)


def make_next(folder, force=False):
    """Create the next round; returns its folder."""
    set_dir = rounds.set_folder(folder)
    found = rounds.list_rounds(set_dir)
    if not found:
        raise ValueError("no round-N/wireframe.json under %s" % set_dir)
    n, latest = found[-1]
    if rounds.round_number(folder) is not None and rounds.round_number(folder) != n:
        raise ValueError("%s is not the latest round (round-%d is)" % (os.path.basename(os.path.normpath(folder)), n))
    fb = rounds.read_feedback(latest)
    if fb is None:
        raise ValueError("round-%d has no feedback.json yet: submit from the page, or put the downloaded file in %s"
                         % (n, os.path.join(os.path.basename(set_dir), "round-%d" % n)))
    if fb["approved"] and not force:
        raise ValueError("round-%d is approved: there is no next round; run tools.wireframe.to_spec on its "
                         "wireframe.json (or use --force to start one anyway)" % n)
    dest = rounds.round_dir(set_dir, n + 1)
    if os.path.exists(dest):
        raise ValueError("%s exists already" % dest)
    os.makedirs(dest)
    shutil.copyfile(os.path.join(latest, "wireframe.json"), os.path.join(dest, "wireframe.json"))
    rounds.write_text(os.path.join(dest, "changes.md"), skeleton(fb, n))
    return dest


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.wireframe.next", description=__doc__.split("\n")[0])
    p.add_argument("folder", help="the screen-set folder (or its latest round folder)")
    p.add_argument("--force", action="store_true", help="start a round after an approved one")
    a = p.parse_args(argv)
    try:
        dest = make_next(a.folder, a.force)
        render.render(rounds.set_folder(a.folder))
    except (ValueError, OSError) as e:
        print("next: %s" % e)
        return 2
    print("created %s with wireframe.json and changes.md" % dest)
    print("edit wireframe.json, answer every entry of changes.md, then: python -m tools.wireframe.render %s"
          % rounds.set_folder(a.folder))
    return 0


if __name__ == "__main__":
    sys.exit(main())
