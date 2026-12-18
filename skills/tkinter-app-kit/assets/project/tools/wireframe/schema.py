"""wireframe.json: reading, checking and walking it. The schema is written down in the skill's
references/wireframe.md; this module is what enforces it, with a message that names the place
("tabs[1].steps[0].layout.children[2].kind: ...") for every problem found, not only the first.
"""
import json
import re

SCHEMA = 1
KINDS = ("table", "chart", "image", "form", "controls", "text", "status", "list", "placeholder")
CONTROL_TYPES = ("button", "primary", "dropdown", "entry", "check", "segmented", "slider")
STATES = ("empty", "loading", "loaded", "error")
DEFAULT_SIZES = ("1920x1080", "1280x775")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
SIZE_RE = re.compile(r"^(\d{3,5})x(\d{3,5})$")
PX_RE = re.compile(r"^(\d+(?:\.\d+)?)px$")
MAX_PROBLEMS = 25


class WireframeError(ValueError):
    """The wireframe does not follow the schema; the message lists the problems."""


def parse_size(text):
    """'1920x1080' -> (1920, 1080); ValueError when it is not of that form."""
    m = SIZE_RE.match(text) if isinstance(text, str) else None
    if not m:
        raise ValueError("%r is not a window size like '1920x1080'" % (text,))
    return int(m.group(1)), int(m.group(2))


def parse_extent(value):
    """A layout size: a number is a weight, '320px' is fixed. -> ('w', 2.0) or ('px', 320.0).
    None means weight 1. ValueError when it is neither."""
    if value is None:
        return ("w", 1.0)
    if isinstance(value, bool):
        raise ValueError("%r is neither a weight (a number above 0) nor a fixed size like '320px'" % (value,))
    if isinstance(value, (int, float)):
        if value <= 0:
            raise ValueError("a weight must be above 0 (got %r)" % (value,))
        return ("w", float(value))
    if isinstance(value, str):
        m = PX_RE.match(value)
        if m and float(m.group(1)) > 0:
            return ("px", float(m.group(1)))
    raise ValueError("%r is neither a weight (a number above 0) nor a fixed size like '320px'" % (value,))


def sizes_of(data):
    """The window sizes to preview, as (key, w, h) in the order given."""
    out = []
    for s in data.get("sizes") or DEFAULT_SIZES:
        w, h = parse_size(s)
        out.append((s, w, h))
    return out


def is_region(node):
    return isinstance(node, dict) and "children" not in node and ("kind" in node or "controls" in node)


def child_pages(node):
    """('steps' | 'pages' | None, [child nodes]) of a tab, step or page."""
    for key in ("steps", "pages"):
        if isinstance(node.get(key), list):
            return key, node[key]
    return None, []


def regions_of(layout):
    """Every region of a layout, in reading order."""
    if is_region(layout):
        yield layout
    elif isinstance(layout, dict):
        for c in layout.get("children") or []:
            for r in regions_of(c):
                yield r


def leaf_pages(data):
    """Every page that has a layout: (path, page) where path is the list of nodes from the tab down
    to the page. The navigation depth of a page is len(path)."""
    def walk(node, path):
        path = path + [node]
        kind, kids = child_pages(node)
        if kind is None:
            if "layout" in node:
                yield path, node
            return
        for k in kids:
            for item in walk(k, path):
                yield item
    for tab in data.get("tabs") or []:
        for item in walk(tab, []):
            yield item


def _check_id(value, where, seen, problems, what):
    if not isinstance(value, str) or not ID_RE.match(value):
        problems.append("%s.id: %s needs an id of letters, digits, '-', '_' or '.' (got %r)" % (where, what, value))
        return
    if value in seen:
        problems.append("%s.id: %r is used twice (also at %s); ids are unique in the whole file, "
                        "feedback refers to them" % (where, value, seen[value]))
    else:
        seen[value] = where


def _check_title(node, where, problems):
    if not isinstance(node.get("title"), str) or not node["title"].strip():
        problems.append("%s.title: needs a non-empty text" % where)


def _check_control(c, where, problems):
    if not isinstance(c, dict):
        problems.append("%s: a control is an object {\"label\": ..., \"type\": ...}" % where)
        return
    if not isinstance(c.get("label"), str) or not c["label"].strip():
        problems.append("%s.label: needs a non-empty text" % where)
    if c.get("type") not in CONTROL_TYPES:
        problems.append("%s.type: %r is not one of %s" % (where, c.get("type"), ", ".join(CONTROL_TYPES)))
    opts = c.get("options")
    if opts is not None and not (isinstance(opts, list) and all(isinstance(o, str) for o in opts)):
        problems.append("%s.options: must be a list of texts" % where)


def _check_region(r, where, seen, problems, regions):
    _check_id(r.get("id"), where, seen, problems, "a region")
    if isinstance(r.get("id"), str):
        regions[r["id"]] = r
    _check_title(r, where, problems)
    if r.get("kind") not in KINDS:
        problems.append("%s.kind: %r is not one of %s" % (where, r.get("kind"), ", ".join(KINDS)))
    controls = r.get("controls", [])
    if not isinstance(controls, list):
        problems.append("%s.controls: must be a list" % where)
    else:
        for i, c in enumerate(controls):
            _check_control(c, "%s.controls[%d]" % (where, i), problems)
    states = r.get("states")
    if states is None and r.get("kind") == "placeholder":
        pass                                    # a placeholder may leave its states for later
    elif not isinstance(states, dict):
        problems.append("%s.states: needs an object with %s, one line of text each" % (where, ", ".join(STATES)))
    else:
        for s in STATES:
            v = states.get(s)
            if not isinstance(v, str) or not v.strip():
                problems.append("%s.states.%s: needs one line of text saying what the region shows" % (where, s))
            elif "\n" in v:
                problems.append("%s.states.%s: one line, no line break" % (where, s))
        for s in states:
            if s not in STATES:
                problems.append("%s.states.%s: unknown state (the four are %s)" % (where, s, ", ".join(STATES)))
    _check_extent(r, where, problems)


def _check_extent(node, where, problems):
    try:
        parse_extent(node.get("size"))
    except ValueError as e:
        problems.append("%s.size: %s" % (where, e))


def _check_layout(node, where, seen, problems, regions, depth=0):
    if not isinstance(node, dict):
        problems.append("%s: a layout node is an object (a region or a row/col with children)" % where)
        return
    if "children" in node:
        if node.get("dir", "row") not in ("row", "col"):
            problems.append("%s.dir: %r is not 'row' or 'col'" % (where, node.get("dir")))
        kids = node["children"]
        if not isinstance(kids, list) or not kids:
            problems.append("%s.children: needs at least one region or row/col" % where)
            return
        _check_extent(node, where, problems)
        if depth > 8:
            problems.append("%s: layouts nested deeper than 8 are not a wireframe" % where)
            return
        for i, c in enumerate(kids):
            _check_layout(c, "%s.children[%d]" % (where, i), seen, problems, regions, depth + 1)
    elif "id" in node or "kind" in node:
        _check_region(node, where, seen, problems, regions)
    else:
        problems.append("%s: neither a region (id, title, kind) nor a row/col (dir, children)" % where)


def _check_node(node, where, seen, problems, depth, pages):
    if not isinstance(node, dict):
        problems.append("%s: a tab, step or page is an object" % where)
        return
    _check_id(node.get("id"), where, seen, problems, "a tab, step or page")
    _check_title(node, where, problems)
    has = [k for k in ("layout", "steps", "pages") if k in node]
    if len(has) != 1:
        problems.append("%s: needs exactly one of layout, steps, pages (has %s)" %
                        (where, ", ".join(has) if has else "none"))
        return
    if depth > 4:
        problems.append("%s: navigation nested deeper than 5 levels is not a wireframe" % where)
        return
    key = has[0]
    if key == "layout":
        regions = {}
        _check_layout(node["layout"], where + ".layout", seen, problems, regions)
        if not regions:
            problems.append("%s.layout: holds no region" % where)
        main = node.get("main")
        if main is not None and main not in regions:
            problems.append("%s.main: %r is not a region of this page (its regions: %s)" %
                            (where, main, ", ".join(sorted(regions)) or "none"))
        if isinstance(node.get("id"), str):
            pages[node["id"]] = regions
    else:
        kids = node[key]
        if not isinstance(kids, list) or not kids:
            problems.append("%s.%s: needs at least one entry" % (where, key))
            return
        if "main" in node:
            problems.append("%s.main: only a page with a layout has a main object" % where)
        for i, k in enumerate(kids):
            _check_node(k, "%s.%s[%d]" % (where, key, i), seen, problems, depth + 1, pages)


def problems_of(data):
    """The list of problems of an already parsed wireframe (empty when it is valid)."""
    problems = []
    if not isinstance(data, dict):
        return ["the file must hold one JSON object"]
    if data.get("schema", SCHEMA) != SCHEMA:
        problems.append("schema: this tool reads schema %d (got %r)" % (SCHEMA, data.get("schema")))
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        problems.append("title: needs the app's title as a non-empty text")
    sizes = data.get("sizes")
    if sizes is not None:
        if not isinstance(sizes, list) or not sizes:
            problems.append("sizes: a list like [\"1920x1080\", \"1280x775\"]")
        else:
            for i, s in enumerate(sizes):
                try:
                    parse_size(s)
                except ValueError as e:
                    problems.append("sizes[%d]: %s" % (i, e))
    for key in ("context_bar", "status_bar"):
        if key in data and not isinstance(data[key], str):
            problems.append("%s: a text (what the bar shows) or leave it out" % key)
    tabs = data.get("tabs")
    if not isinstance(tabs, list) or not tabs:
        problems.append("tabs: needs a list of at least one main tab")
    else:
        seen, pages = {}, {}
        for i, t in enumerate(tabs):
            _check_node(t, "tabs[%d]" % i, seen, problems, 0, pages)
    return problems


def validate(data):
    """Raise WireframeError listing the problems; return `data` when it is valid."""
    problems = problems_of(data)
    if problems:
        more = ["... and %d more" % (len(problems) - MAX_PROBLEMS)] if len(problems) > MAX_PROBLEMS else []
        raise WireframeError("wireframe.json does not follow the schema (%d problem%s):\n  %s" % (
            len(problems), "" if len(problems) == 1 else "s", "\n  ".join(problems[:MAX_PROBLEMS] + more)))
    return data


def load(path):
    """Read and validate a wireframe file."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as e:
        raise WireframeError("%s is not valid JSON: %s (line %d, column %d)" % (path, e.msg, e.lineno, e.colno))
    except OSError as e:
        raise WireframeError("cannot read %s: %s" % (path, e))
    return validate(data)
