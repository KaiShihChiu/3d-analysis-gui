"""From an approved wireframe.json to a skeleton of docs/spec/ui.md sections: the tabs, their regions with
size rule and controls, the four states of each region, and the main object. Not a finished spec: the
purpose lines, budgets and blocks are left for a person.

    python -m tools.wireframe.to_spec <approved wireframe.json> [--out docs/spec/ui.wireframe.md] [--force]

The default output file never replaces ui.md; copy the sections across. `--out -` prints.
"""
import argparse
import os
import sys

from tools.wireframe import density, rounds, schema


def _size_rule(node):
    kind, v = schema.parse_extent(node.get("size"))
    return "fixed %d px" % v if kind == "px" else ("takes the rest" if v == 1 else "weight %g" % v)


def _controls(region):
    cs = region.get("controls") or []
    return "; ".join("%s (%s)" % (c["label"], c["type"]) for c in cs) or "-"


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ")


def _page_section(path, page, number, lines, data):
    titles = " > ".join(n["title"] for n in path)
    lines += ["### %s %s" % (number, titles), "",
              "Purpose: TODO one sentence, what the user decides or does here.", ""]
    regions = list(schema.regions_of(page["layout"]))
    main = page.get("main")
    lines += ["Main object: %s" % (
        "**%s** (`%s`)" % ({r["id"]: r["title"] for r in regions}[main], main) if main else "TODO: not named in the wireframe"), ""]
    row = {r["id"]: r for r in density.measure(data)}[page["id"]]
    shares = ", ".join("%.0f%% at %s" % (v * 100, k) for k, v in ((k, row["shares"][k]) for k, _, _ in schema.sizes_of(data)) if v is not None)
    lines += ["Controls on the page: %d (most %d)" % (row["controls"], density.MAX_CONTROLS), "",
              "Main object share of the window: %s (least %d%%)" % (shares or "not named",
                                                                   round(density.MIN_MAIN_SHARE * 100)), ""]
    lines += ["| region | id | kind | size rule | controls |", "|---|---|---|---|---|"]
    for r in regions:
        lines.append("| %s | `%s` | %s | %s | %s |" % (_cell(r["title"]), r["id"], r["kind"], _size_rule(r), _cell(_controls(r))))
    lines += ["", "States. The regions keep their place and size in every one of them.", "",
              "| region | empty | loading | loaded | error |", "|---|---|---|---|---|"]
    for r in regions:
        st = r.get("states") or {}
        lines.append("| %s | %s |" % (_cell(r["title"]), " | ".join(_cell(st.get(s, "TODO")) for s in schema.STATES)))
    lines += ["", "As built: (date; what differs from the above and why)", ""]


def build(data):
    """The markdown text."""
    lines = ["# UI specification skeleton from the approved wireframe: %s" % data["title"], "",
             "Window sizes checked: %s." % ", ".join(k for k, _, _ in schema.sizes_of(data)), ""]
    if data.get("context_bar"):
        lines += ["Context bar: %s" % data["context_bar"], ""]
    lines += ["Tabs, in order: %s." % ", ".join(t["title"] for t in data["tabs"]), "", "## 3. Tabs", ""]
    index = 0
    last_tab = None
    pages = list(schema.leaf_pages(data))
    for path, page in pages:
        if path[0]["id"] != last_tab:
            index += 1
            sub = 0
            last_tab = path[0]["id"]
        sub += 1
        _page_section(path, page, "3.%d.%d" % (index, sub) if len(path) > 1 else "3.%d" % index, lines, data)
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.wireframe.to_spec", description=__doc__.split("\n")[0])
    p.add_argument("wireframe")
    p.add_argument("--out", default=os.path.join("docs", "spec", "ui.wireframe.md"))
    p.add_argument("--force", action="store_true", help="replace an existing output file")
    a = p.parse_args(argv)
    try:
        text = build(schema.load(a.wireframe))
    except schema.WireframeError as e:
        print("to_spec: %s" % e)
        return 2
    if a.out == "-":
        sys.stdout.write(text)
        return 0
    if os.path.exists(a.out) and not a.force:
        print("to_spec: %s exists (use --force to replace it)" % a.out)
        return 2
    folder = os.path.dirname(os.path.abspath(a.out))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    rounds.write_text(a.out, text)
    print("wrote %s" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
