"""Density of the built app's spec, not only of its wireframe. A wireframe is crowded or not at the
time it is drawn; the spec (`docs/spec/ui.md`) is what gets built, and it grows controls on the way.
This checks the spec against the approved wireframe:

- every page of the wireframe has its section in the spec (the `to_spec` output merged in);
- every region of the page is named in that section by its id, in backticks;
- the section names the page's main object and states the page's number of controls and the
  main object's share of the window;
- the number of controls stated is the number listed in the section's table (a control added to the
  table and not to the count, or the other way, is found);
- the same thresholds as `density`: controls, navigation depth, the main object's share, labels used twice.

    python -m tools.wireframe.spec_density <approved wireframe.json> [docs/spec/ui.md] [--strict]

Pure text; no window. Returns one problem sentence per finding, each naming the page.
"""
import argparse
import re
import sys

from tools.wireframe import density, rounds, schema

CONTROL_RE = re.compile(r"\((?:%s)\)" % "|".join(schema.CONTROL_TYPES))
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
CONTROLS_RE = re.compile(r"(?mi)^\s*Controls on the page:\s*(\d+)")
SHARE_RE = re.compile(r"(?mi)^\s*Main object share of the window:\s*(\S.*)$")
MAIN_RE = re.compile(r"(?mi)^\s*Main object:\s*(\S.*)$")


def sections(text):
    """[(level, heading text, body text)] of a markdown text, in order; a body ends at the next
    heading of the same or a higher level."""
    lines = text.splitlines()
    heads = []
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    out = []
    for k, (i, level, title) in enumerate(heads):
        end = len(lines)
        for j, lv, _ in heads[k + 1:]:
            if lv <= level:
                end = j
                break
        out.append((level, title, "\n".join(lines[i + 1:end])))
    return out


def page_section(spec_sections, path):
    """The body of the spec section of the page at `path` (the nodes from the tab down), or None."""
    want = " > ".join(n["title"] for n in path)
    for level, title, body in spec_sections:
        if level >= 3 and re.sub(r"^[\d.]+\s+", "", title).strip() == want:
            return body
    return None


def check(data, spec_text):
    """[problem sentences] for the wireframe `data` against the spec's text; an empty list is a pass."""
    problems = []
    secs = sections(spec_text)
    rows = {r["id"]: r for r in density.measure(data)}
    for path, page in schema.leaf_pages(data):
        name = " > ".join(n["title"] for n in path)
        row = rows[page["id"]]
        body = page_section(secs, path)
        if body is None:
            problems.append("page '%s' has no section in the UI spec (merge `python -m tools.wireframe.to_spec` "
                            "into docs/spec/ui.md)" % name)
            continue
        for r in schema.regions_of(page["layout"]):
            if "`%s`" % r["id"] not in body:
                problems.append("page '%s': the region `%s` (%s) of the approved wireframe is not in the spec"
                                % (name, r["id"], r["title"]))
        m = MAIN_RE.search(body)
        if not page.get("main"):
            problems.append("page '%s': the wireframe names no main object" % name)
        elif not m or "TODO" in m.group(1) or "`%s`" % page["main"] not in m.group(1):
            problems.append("page '%s': the spec does not name the main object `%s`" % (name, page["main"]))
        c = CONTROLS_RE.search(body)
        listed = len(CONTROL_RE.findall(body))
        if not c:
            problems.append("page '%s': the spec does not state 'Controls on the page: N'" % name)
        elif int(c.group(1)) != listed:
            problems.append("page '%s': the spec states %s controls and lists %d" % (name, c.group(1), listed))
        stated = int(c.group(1)) if c else listed
        if stated > density.MAX_CONTROLS or listed > density.MAX_CONTROLS:
            problems.append("page '%s': %d controls, over %d" % (name, max(stated, listed), density.MAX_CONTROLS))
        if not SHARE_RE.search(body):
            problems.append("page '%s': the spec does not state 'Main object share of the window'" % name)
        for flag in row["flags"]:
            if flag.startswith("over %d controls" % density.MAX_CONTROLS) or flag == "no main object named":
                continue                                      # said above, from the spec's own numbers
            problems.append("page '%s': %s" % (name, flag))
    return problems


def check_files(wireframe_path, spec_path):
    data = schema.load(wireframe_path)
    return check(data, rounds.read_text(spec_path))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.wireframe.spec_density", description=__doc__.split("\n")[0])
    p.add_argument("wireframe")
    p.add_argument("spec", nargs="?", default="docs/spec/ui.md")
    p.add_argument("--strict", action="store_true", help="exit 1 when anything is flagged")
    a = p.parse_args(argv)
    try:
        found = check_files(a.wireframe, a.spec)
    except (schema.WireframeError, OSError) as e:
        print("spec_density: %s" % e)
        return 2
    for line in found:
        print("  - " + line)
    print("spec density: %s" % ("%d finding(s)" % len(found) if found else "OK"))
    return 1 if (found and a.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
