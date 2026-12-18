"""How crowded is the wireframe? Per page: controls, navigation depth, the main object's share of the
window at each size, labels used twice. A table, and flags where a first-guess threshold is crossed.

    python -m tools.wireframe.density <wireframe.json> [--strict]

The thresholds are first guesses (see references/wireframe.md), not findings: they point at pages to
look at again. --strict exits 1 when any page is flagged.
"""
import argparse
import sys

from tools.wireframe import layout, schema

MAX_CONTROLS = 30
MAX_DEPTH = 3
MIN_MAIN_SHARE = 0.35


def measure(data):
    """One dict per page: id, path (titles), controls, depth, shares {size: share}, duplicates, flags."""
    sizes = schema.sizes_of(data)
    out = []
    for path, page in schema.leaf_pages(data):
        regions = list(schema.regions_of(page["layout"]))
        labels = {}
        for r in regions:
            for c in r.get("controls") or []:
                key = c["label"].strip().lower()
                labels[key] = labels.get(key, 0) + 1
        dups = sorted(k for k, v in labels.items() if v > 1)
        main = page.get("main")
        shares = {}
        for key, w, h in sizes:
            rect = layout.page_rects(data, path, page, w, h).get(main) if main else None
            shares[key] = (rect[2] * rect[3]) / float(w * h) if rect else None
        row = {"id": page["id"], "path": " > ".join(n["title"] for n in path),
               "controls": sum(labels.values()), "depth": len(path), "shares": shares,
               "duplicates": dups, "main": main, "flags": []}
        if row["controls"] > MAX_CONTROLS:
            row["flags"].append("over %d controls" % MAX_CONTROLS)
        if row["depth"] > MAX_DEPTH:
            row["flags"].append("navigation deeper than %d levels" % MAX_DEPTH)
        if not main:
            row["flags"].append("no main object named")
        else:
            for key, share in shares.items():
                if share is not None and share < MIN_MAIN_SHARE:
                    row["flags"].append("main object under %d%% at %s" % (round(MIN_MAIN_SHARE * 100), key))
        if dups:
            row["flags"].append("duplicate labels: " + ", ".join(dups))
        out.append(row)
    return out


def table(data, rows=None):
    """The printed table as text."""
    rows = measure(data) if rows is None else rows
    keys = [k for k, _, _ in schema.sizes_of(data)]
    head = ["page", "controls", "depth"] + ["main@" + k for k in keys] + ["flags"]
    body = []
    for r in rows:
        body.append([r["path"], str(r["controls"]), str(r["depth"])] +
                    [("%.0f%%" % (r["shares"][k] * 100)) if r["shares"][k] is not None else "-" for k in keys] +
                    ["; ".join(r["flags"]) or "ok"])
    widths = [max(len(x[i]) for x in [head] + body) for i in range(len(head))]
    fmt = lambda cells: "  ".join(c.ljust(widths[i]) for i, c in enumerate(cells)).rstrip()
    lines = [fmt(head), fmt(["-" * w for w in widths])] + [fmt(b) for b in body]
    flagged = sum(1 for r in rows if r["flags"])
    lines.append("")
    lines.append("%d page(s), %d flagged. Thresholds (first guesses): over %d controls, depth over %d, main object "
                 "under %d%% of the window, duplicate labels." % (len(rows), flagged, MAX_CONTROLS, MAX_DEPTH,
                                                                  round(MIN_MAIN_SHARE * 100)))
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.wireframe.density", description=__doc__.split("\n")[0])
    p.add_argument("wireframe")
    p.add_argument("--strict", action="store_true")
    a = p.parse_args(argv)
    try:
        data = schema.load(a.wireframe)
    except schema.WireframeError as e:
        print("density: %s" % e)
        return 2
    rows = measure(data)
    print(table(data, rows))
    return 1 if a.strict and any(r["flags"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
