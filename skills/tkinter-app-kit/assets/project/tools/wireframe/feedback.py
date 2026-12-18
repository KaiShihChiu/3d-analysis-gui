"""feedback.json: what the page submits. Checking it, and writing it with a readable feedback.md.

    {"schema": 1, "round": 2, "approved": false, "title": "...", "submitted": "2026-12-18T10:00:00Z",
     "comments": [{"id": "c1", "scope": "region" | "page" | "whole", "region": "recipe-list",
                   "page": "recipe", "verdict": "keep" | "change" | "remove" | "", "text": "...",
                   "view": {"size": "1920x1080", "tab": "...", "step": "...", "path": [...], "state": "loaded"}}],
     "marks": [{"id": "m1", "shape": "rect" | "free", "points": [[x, y], ...], "view": {...},
                "region": "id under the centre or ''", "text": "..."}]}

Points are window pixels at the size named in the view; a rect has two (opposite corners).
"""
import io
import json
import os

from tools.wireframe import rounds

SCHEMA = 1
VERDICTS = ("keep", "change", "remove", "")
SCOPES = ("region", "page", "whole")
SHAPES = ("rect", "free")
MAX_POINTS = 2000
MAX_TEXT = 20000


class FeedbackError(ValueError):
    """The feedback does not follow the schema."""


def _view_problems(v, where, out):
    if not isinstance(v, dict):
        out.append("%s: the view is an object {size, tab, step, path, state}" % where)
        return
    for key in ("size", "tab", "state"):
        if not isinstance(v.get(key), str) or not v[key]:
            out.append("%s.%s: needs a text" % (where, key))
    if not isinstance(v.get("step", ""), str):
        out.append("%s.step: a text (empty when the tab has no steps)" % where)
    if not (isinstance(v.get("path"), list) and all(isinstance(p, str) for p in v["path"])):
        out.append("%s.path: a list of ids from the tab down" % where)


def _text_problems(item, where, out):
    t = item.get("text", "")
    if not isinstance(t, str):
        out.append("%s.text: must be a text" % where)
    elif len(t) > MAX_TEXT:
        out.append("%s.text: longer than %d characters" % (where, MAX_TEXT))


def problems_of(data):
    out = []
    if not isinstance(data, dict):
        return ["the feedback must be one JSON object"]
    if data.get("schema", SCHEMA) != SCHEMA:
        out.append("schema: this tool reads schema %d (got %r)" % (SCHEMA, data.get("schema")))
    r = data.get("round")
    if isinstance(r, bool) or not isinstance(r, int) or r < 1:
        out.append("round: needs the round number (1, 2, ...)")
    if not isinstance(data.get("approved"), bool):
        out.append("approved: needs true or false")
    for key in ("title", "submitted"):
        if key in data and not isinstance(data[key], str):
            out.append("%s: must be a text" % key)
    comments = data.get("comments", [])
    marks = data.get("marks", [])
    if not isinstance(comments, list):
        out.append("comments: must be a list")
        comments = []
    if not isinstance(marks, list):
        out.append("marks: must be a list")
        marks = []
    ids = set()
    for i, c in enumerate(comments):
        w = "comments[%d]" % i
        if not isinstance(c, dict):
            out.append("%s: an object" % w)
            continue
        if not isinstance(c.get("id"), str) or not c["id"] or c["id"] in ids:
            out.append("%s.id: needs a text id, unique in the file" % w)
        ids.add(c.get("id"))
        if c.get("scope") not in SCOPES:
            out.append("%s.scope: %r is not one of %s" % (w, c.get("scope"), ", ".join(SCOPES)))
        if c.get("scope") == "region" and not (isinstance(c.get("region"), str) and c["region"]):
            out.append("%s.region: a region comment names its region id" % w)
        if c.get("verdict", "") not in VERDICTS:
            out.append("%s.verdict: %r is not one of keep, change, remove (or empty)" % (w, c.get("verdict")))
        _text_problems(c, w, out)
        _view_problems(c.get("view"), w + ".view", out)
    for i, m in enumerate(marks):
        w = "marks[%d]" % i
        if not isinstance(m, dict):
            out.append("%s: an object" % w)
            continue
        if not isinstance(m.get("id"), str) or not m["id"] or m["id"] in ids:
            out.append("%s.id: needs a text id, unique in the file" % w)
        ids.add(m.get("id"))
        pts = m.get("points")
        if m.get("shape") not in SHAPES:
            out.append("%s.shape: %r is not one of rect, free" % (w, m.get("shape")))
        ok = (isinstance(pts, list) and all(isinstance(p, list) and len(p) == 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in p) for p in pts))
        if not ok:
            out.append("%s.points: a list of [x, y] numbers (window pixels)" % w)
        elif m.get("shape") == "rect" and len(pts) != 2:
            out.append("%s.points: a rect has two points (opposite corners), got %d" % (w, len(pts)))
        elif m.get("shape") == "free" and not 2 <= len(pts) <= MAX_POINTS:
            out.append("%s.points: a freehand mark has 2 to %d points, got %d" % (w, MAX_POINTS, len(pts)))
        if not isinstance(m.get("region", ""), str):
            out.append("%s.region: a region id or an empty text" % w)
        _text_problems(m, w, out)
        _view_problems(m.get("view"), w + ".view", out)
    return out


def validate(data):
    problems = problems_of(data)
    if problems:
        raise FeedbackError("feedback does not follow the schema (%d problem%s):\n  %s" % (
            len(problems), "" if len(problems) == 1 else "s", "\n  ".join(problems[:25])))
    return data


def view_text(v):
    bits = [v.get("size", ""), v.get("tab", "")]
    if v.get("step"):
        bits.append(v["step"])
    bits.append(v.get("state", ""))
    return " / ".join(bits)


def to_markdown(fb):
    """A summary a person can read."""
    lines = ["# Feedback on round %d: %s" % (fb["round"], fb.get("title", "")), "",
             "Decision: **%s**" % ("approved" if fb["approved"] else "changes wanted")]
    if fb.get("submitted"):
        lines.append("Submitted: %s" % fb["submitted"])
    comments, marks = fb.get("comments", []), fb.get("marks", [])
    lines += ["", "%d comment(s), %d mark(s)." % (len(comments), len(marks))]
    for scope, head in (("whole", "Whole app"), ("page", "Pages"), ("region", "Regions")):
        mine = [c for c in comments if c["scope"] == scope]
        if not mine:
            continue
        lines += ["", "## " + head, ""]
        for c in mine:
            label = {"whole": "whole app", "page": "page " + c.get("page", ""),
                     "region": "region " + c.get("region", "")}[scope]
            verdict = " [%s]" % c["verdict"] if c.get("verdict") else ""
            lines.append("- **%s** (%s)%s: %s" % (c["id"], label, verdict, c.get("text", "").replace("\n", "\n  ")))
            lines.append("  view: %s" % view_text(c["view"]))
    if marks:
        lines += ["", "## Marks", ""]
        for m in marks:
            xs = [p[0] for p in m["points"]]
            ys = [p[1] for p in m["points"]]
            box = "x %d-%d, y %d-%d px" % (min(xs), max(xs), min(ys), max(ys))
            lines.append("- **%s** (%s, %s, region %s): %s" % (
                m["id"], m["shape"], box, m.get("region") or "none under its centre", m.get("text", "").replace("\n", "\n  ")))
            lines.append("  view: %s" % view_text(m["view"]))
    return "\n".join(lines) + "\n"


def write(folder, fb):
    """Write feedback.json and feedback.md into a round folder; returns the two paths."""
    validate(fb)
    pj, pm = os.path.join(folder, "feedback.json"), os.path.join(folder, "feedback.md")
    rounds.write_text(pj, json.dumps(fb, ensure_ascii=False, indent=2) + "\n")
    rounds.write_text(pm, to_markdown(fb))
    return pj, pm
