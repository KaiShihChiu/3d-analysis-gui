"""Render a screen set's rounds as ONE self-contained index.html: gray-box wireframes at true pixel
proportions, scaled to fit the browser, with switches for window size, tab, step and state; the
review tools (comments, marks, verdicts, approve, submit); and the history of every round with its
feedback and the answers the next round gave.

    python -m tools.wireframe.render docs/wireframes/recipe              all rounds of one set
    python -m tools.wireframe.render wireframe.json --out docs/wireframes/recipe/round-1
                                                    copy the file into that round folder, then render

The file holds everything inline (style, script, data); no request of any kind, no absolute path.
Render again after a new round or new feedback: the file is rebuilt from the round folders.
"""
import argparse
import json
import os
import shutil
import sys
import time

from tools.wireframe import layout, rounds, schema

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "page.html")
MARK = "/*__WIREFRAME_DATA__*/"


def _tree(node):
    kind, kids = schema.child_pages(node)
    return {"id": node["id"], "title": node["title"], "nav": kind or "",
            "children": [_tree(k) for k in kids]}


def _controls(region):
    out = []
    for c in region.get("controls") or []:
        item = {"label": c["label"], "type": c["type"]}
        if c.get("options"):
            item["options"] = list(c["options"])
        out.append(item)
    return out


def round_data(n, folder, data, fb, answers):
    """The embedded record of one round."""
    sizes = schema.sizes_of(data)
    regions, rects = {}, {}
    for path, page in schema.leaf_pages(data):
        pid = page["id"]
        for r in schema.regions_of(page["layout"]):
            regions[r["id"]] = {"id": r["id"], "title": r["title"], "kind": r["kind"], "page": pid,
                                "main": r["id"] == page.get("main"), "controls": _controls(r),
                                "states": dict(r.get("states") or {})}
        rects[pid] = {}
        for key, w, h in sizes:
            rects[pid][key] = {rid: list(box) for rid, box in layout.page_rects(data, path, page, w, h).items()}
    stamp = time.strftime("%Y-%m-%d", time.gmtime(os.path.getmtime(os.path.join(folder, "wireframe.json"))))
    return {"n": n, "date": (fb or {}).get("submitted", "")[:10] or stamp,
            "state": rounds.round_state(fb), "title": data["title"],
            "sizes": [{"key": k, "w": w, "h": h} for k, w, h in sizes],
            "context_bar": data.get("context_bar", ""), "status_bar": data.get("status_bar", ""),
            "tree": [_tree(t) for t in data["tabs"]], "regions": regions, "rects": rects,
            "feedback": ({"approved": fb["approved"], "submitted": fb.get("submitted", ""),
                          "comments": fb.get("comments", []), "marks": fb.get("marks", [])} if fb else None),
            "answers": answers}


def build_data(set_dir):
    """The whole embedded record of a screen set, and the notes to print (unanswered comments)."""
    found = rounds.list_rounds(set_dir)
    if not found:
        raise schema.WireframeError("no round-N/wireframe.json under %s" % set_dir)
    out, notes = [], []
    for i, (n, folder) in enumerate(found):
        data = schema.load(os.path.join(folder, "wireframe.json"))
        fb = rounds.read_feedback(folder)
        if fb is not None and fb["round"] != n:
            notes.append("round-%d/feedback.json says round %d" % (n, fb["round"]))
        # round n's comments are answered by round n+1's changes.md
        has_next = i + 1 < len(found)
        answers = rounds.read_changes(found[i + 1][1]) if has_next else {}
        out.append(round_data(n, folder, data, fb, answers))
        if fb and has_next:
            ids = [c["id"] for c in fb.get("comments", []) + fb.get("marks", [])]
            open_ = [x for x in ids if not (answers.get(x) or {}).get("answer")]
            if open_:
                notes.append("round %d: %d of %d comment(s) not answered in round-%d/changes.md"
                             % (n, len(open_), len(ids), found[i + 1][0]))
    latest = out[-1]
    return {"title": latest["title"], "latest": latest["n"], "rounds": out,
            "set": os.path.basename(os.path.abspath(set_dir)),
            "chrome": {"context": layout.CONTEXT_H, "tabs": layout.TABS_H, "switch": layout.SWITCH_H,
                       "status": layout.STATUS_H}}, notes


def _esc(text):
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.encode("ascii", "xmlcharrefreplace").decode("ascii")      # the file stays plain ASCII


def to_html(payload):
    with open(TEMPLATE, "r", encoding="utf-8") as fh:
        html = fh.read()
    blob = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    blob = blob.replace("<", "\\u003c").replace(">", "\\u003e")
    if MARK not in html:
        raise RuntimeError("page.html lost its data marker")
    return html.replace("__TITLE__", _esc(payload["title"])).replace(MARK, blob, 1)


def render(set_dir):
    """Write <set_dir>/index.html from all rounds; returns (path, notes)."""
    set_dir = os.path.abspath(set_dir)
    payload, notes = build_data(set_dir)
    path = os.path.join(set_dir, "index.html")
    rounds.write_text(path, to_html(payload))
    return path, notes


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.wireframe.render", description=__doc__.split("\n")[0])
    p.add_argument("source", help="a screen-set folder (round-1, round-2, ...) or one wireframe.json")
    p.add_argument("--out", help="with a wireframe.json: the round folder to put it in (round-N)")
    a = p.parse_args(argv)
    try:
        src = os.path.abspath(a.source)
        if os.path.isfile(src):
            if not a.out:
                p.error("a wireframe.json needs --out <round folder> (for example docs/wireframes/recipe/round-1)")
            schema.load(src)
            out = os.path.abspath(a.out)
            if rounds.round_number(out) is None:
                p.error("--out must be a round folder named round-N (got %s)" % os.path.basename(out))
            if not os.path.isdir(out):
                os.makedirs(out)
            dest = os.path.join(out, "wireframe.json")
            if src != dest:
                shutil.copyfile(src, dest)
            set_dir = os.path.dirname(out)
        else:
            if a.out:
                p.error("--out is for a wireframe.json file; a set folder is rendered in place")
            set_dir = rounds.set_folder(src)
        path, notes = render(set_dir)
    except (schema.WireframeError, ValueError) as e:
        print("render: %s" % e)
        return 2
    print("wrote %s (%d round(s))" % (path, len(rounds.list_rounds(set_dir))))
    for n in notes:
        print("note: " + n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
