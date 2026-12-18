"""The scaffold's example application (the tabs Data, Explore, Fit, Batch, their jobs, their tests and
their walk steps) is there to be read and then replaced. Left in place beside the product's own tab
it is what a reviewer meets first: four tabs nobody asked for, and a context bar saying "No data
yet - choose a folder in the Data tab". This script takes the example's parts away together, so that
`python checks/check.py` stays green after it.

    python tools/scaffold/strip_example.py              # what it would do (nothing is changed)
    python tools/scaffold/strip_example.py --apply      # do it
    python tools/scaffold/strip_example.py --seal       # (re)write the seal: done by scaffold.py

How it knows what is the example's: every such part carries a marker comment.

    # tkkit-example: file                         first lines of a file that is the example's as a whole
    # tkkit-example: begin [tab <name>] ... # tkkit-example: end      a block inside a file of yours
    # tkkit-example: instead [if no own tab]      inside a block: lines "#| text" that take its place

A whole file is deleted only while it is byte for byte what the scaffold wrote (`example.seal.json`
beside this script holds the hashes): a file you changed is left alone and named. A block is removed
with its markers; its "instead" lines are written in its place (`if no own tab`: only when no tab of
the project's own is left, so that the window still has one).

When the project has no tab of its own yet, a skeleton `<package>/ui/tabs/main.py` is written (one
card, one message place, the four states in one room), registered and walked, so that the window,
`check.py` and the walk still have a tab. Replace it by your first tab.

Kept on purpose: an example part that is the product's own now (the Data tab adapted, say) is named in
`checks/config.json` with the reason, and the stage-5 gate `example-stripped` accepts it:

    {"keep_example": {"data": "the product's table of runs is the Data tab, adapted",
                      "app/ui/jobs/loading.py": "the Data tab's load job"}}

A key is a tab name (it keeps that tab's module and its registration and walk-step blocks) or a path
relative to the project. The reason must say something (three words at least).

What is not removed: the example's data format (`<package>/data`, `<package>/core`, `tools/synth`,
`tests/data`, `tests/core`): that is replaced by the product's own, in the order of the list in
references/stages.md ("Replacing the example"). Standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SEAL = os.path.join("tools", "scaffold", "example.seal.json")
MARK = re.compile(r"^\s*#\s*tkkit-example:\s*(.*?)\s*$")
SKIP_DIRS = {".git", ".venv", "__pycache__", "report", "sample_data", "tkkit", "docs", "node_modules"}
SKIP_PATHS = ("tools/scaffold", "tests/kit")         # the tool itself and the kit's own tests quote the markers
MIN_REASON_WORDS = 3

LEAN_APP = '''"""The application window: `build_app(root, data=None)` returns the AppShell, ready to walk.

    shell = build_app(root)
    shell.run()

The window is the kit's AppShell with the tabs of `{package}/ui/tabs/__init__.py`. The scaffold's
example (a session of loaded csv tables, a context bar with a group, a File menu) was removed by
tools/scaffold/strip_example.py: add the product's own context fields, menu and state here.
"""
from {package} import APP_TITLE
from {package}.ui.tabs import tab_specs
from tkkit.blocks.shell import AppShell


def build_app(root, data=None, jobs=None):
    """Build the application into `root` and return its AppShell. `data` is what the entry point's
    `--data` gave (unused until the product has data to open). `jobs`: a JobManager to use instead of
    the shell's own (a test suite shares one process pool between its windows)."""
    return AppShell(root, APP_TITLE, tabs=tab_specs(None), jobs=jobs)
'''

SKELETON = '''"""Main: the product's first tab, a skeleton to replace.

One card with one message place that has its room from the start, and the four states every panel
is specified in (empty, loading, loaded, error) shown in that same room. Replace the card with the
panels of `tkkit/blocks/panels.py` (`references/modules.md`), keep `probe_widgets()` naming the
regions whose geometry must not move, and keep a state that a test and the walk can reach by name:
`test_action("state", name=...)`.
"""
from tkkit import theme
from tkkit.blocks.tab import TabBase
from tkkit.widgets.card import Card
from tkkit.widgets.slot import Slot

STATES = {{
    "empty": ("No data yet: say what the first action is", "info"),
    "loading": ("Loading: say what is being read", "busy"),
    "loaded": ("Loaded: say what is shown", "ok"),
    "error": ("Something went wrong: say what to do about it", "error"),
}}


class MainTab(TabBase):
    name, title = "main", "Main"

    def build(self):
        frame = self.frame
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.card = Card(frame, "Main")
        self.card.grid(row=0, column=0, sticky="nsew", padx=theme.S("m"), pady=theme.S("m"))
        self.card.body.columnconfigure(0, weight=1)
        self.message = Slot(self.card.body, lines=2)
        self.message.grid(row=0, column=0, sticky="ew")
        self.panel = "empty"
        self.show_state("empty")

    def show_state(self, name):
        text, kind = STATES[name]
        self.panel = name
        self.message.show(text, kind)

    def probe_widgets(self):
        return {{"frame": self.frame, "card": self.card, "message": self.message}}

    # ------------------------------------------------------------------ actions for tests and walks

    def act_state(self, name):
        """Put the tab into one of STATES."""
        self.show_state(name)

    def test_state(self):
        state = TabBase.test_state(self)
        state["panel"] = self.panel
        return state
'''


# ----------------------------------------------------------------------------- reading the tree

def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


def write_text(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def digest(path):
    """The SHA-256 of a text file with its line ends read as \\n (a checkout may change them)."""
    return hashlib.sha256(read_text(path).encode("utf-8")).hexdigest()


def rel_of(root, path):
    return os.path.relpath(path, root).replace("\\", "/")


def python_files(root):
    """Every .py file of the project that may carry a marker: not the kit, not the tool itself."""
    for folder, dirs, files in os.walk(root):
        rel = rel_of(root, folder)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        if rel != "." and any(rel == s or rel.startswith(s + "/") for s in SKIP_PATHS):
            dirs[:] = []
            continue
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(folder, name)


def markers(text):
    """[(line number from 1, word, rest)] of the marker comments of a text."""
    found = []
    for i, line in enumerate(text.split("\n"), 1):
        m = MARK.match(line)
        if m:
            word, _, rest = m.group(1).partition(" ")
            found.append((i, word, rest.strip()))
    return found


def blocks(text):
    """The blocks of a text: [{"name", "begin", "end", "instead", "if_no_own"}] (line numbers from 1,
    both marker lines included). `instead` is the list of the replacement lines. Raises ValueError for
    a block that does not close."""
    out, cur = [], None
    lines = text.split("\n")
    for i, word, rest in markers(text):
        if word == "begin":
            if cur is not None:
                raise ValueError("line %d: a block begins inside the block of line %d" % (i, cur["begin"]))
            cur = {"name": rest, "begin": i, "end": None, "instead": [], "if_no_own": False, "_in": False}
        elif word == "instead" and cur is not None:
            cur["_in"] = True
            cur["if_no_own"] = rest.startswith("if no own tab")
        elif word == "end":
            if cur is None:
                raise ValueError("line %d: an end without a begin" % i)
            cur["end"] = i
            for j in range(cur["begin"], i - 1):
                line = lines[j]
                if cur["_in"] and line.lstrip().startswith("#|"):
                    cur["instead"].append(re.sub(r"^(\s*)#\| ?", r"\1", line))
            out.append(cur)
            cur = None
    if cur is not None:
        raise ValueError("line %d: the block does not end" % cur["begin"])
    return out


def file_marked(text):
    return any(word == "file" for _, word, _ in markers(text))


class Tree(object):
    """What the project holds of the example: its marked files, blocks and tabs."""

    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.files, self.blocks, self.errors = {}, {}, []
        for path in python_files(self.root):
            rel = rel_of(self.root, path)
            text = read_text(path)
            if "tkkit-example:" not in text:
                continue
            if file_marked(text):
                self.files[rel] = text
            try:
                found = blocks(text)
            except ValueError as exc:
                self.errors.append("%s: %s" % (rel, exc))
                found = []
            if found:
                self.blocks[rel] = (text, found)
        self.tabs_dir = self._tabs_dir()
        self.package = self.tabs_dir.split("/")[0] if self.tabs_dir else None

    def _tabs_dir(self):
        for name in sorted(os.listdir(self.root)):
            if os.path.isfile(os.path.join(self.root, name, "ui", "tabs", "__init__.py")):
                return "%s/ui/tabs" % name
        return None

    def tab_modules(self):
        """{stem: relative path} of the tab modules (not __init__, not the shared common)."""
        if not self.tabs_dir:
            return {}
        folder = os.path.join(self.root, *self.tabs_dir.split("/"))
        return dict((n[:-3], "%s/%s" % (self.tabs_dir, n)) for n in sorted(os.listdir(folder))
                    if n.endswith(".py") and n not in ("__init__.py", "common.py"))

    def own_tabs(self):
        """The tab modules that are not the example's: no whole-file marker."""
        return sorted(stem for stem, rel in self.tab_modules().items() if rel not in self.files)


# ----------------------------------------------------------------------------- the seal and the keep list

def write_seal(root):
    """Write example.seal.json: the hash of every marked whole file as it is now. Returns how many."""
    tree = Tree(root)
    seal = {"schema": 1, "files": dict((rel, digest(os.path.join(tree.root, *rel.split("/"))))
                                       for rel in sorted(tree.files))}
    write_text(os.path.join(tree.root, SEAL), json.dumps(seal, indent=1, sort_keys=True) + "\n")
    return len(seal["files"])


def read_seal(root):
    path = os.path.join(root, SEAL)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("files", {})


def keep_list(root):
    """{key: reason} of `keep_example` in checks/config.json ({} when there is none)."""
    path = os.path.join(root, "checks", "config.json")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        keep = json.load(fh).get("keep_example") or {}
    if not isinstance(keep, dict):
        raise ValueError("keep_example in checks/config.json is {name or path: reason}")
    return keep


def bad_reasons(keep):
    return ["%s: the reason is missing or too short (say why it stays, in %d words or more)" % (k, MIN_REASON_WORDS)
            for k, why in sorted(keep.items()) if len(str(why).split()) < MIN_REASON_WORDS]


def is_kept(rel, keep, name=""):
    """Whether a marked file or block is named in `keep_example`: by its path, by its module's name
    (a tab's file) or by its tab (a `tab <name>` block)."""
    stem = os.path.splitext(os.path.basename(rel))[0]
    tab = name[4:].strip() if name.startswith("tab ") else ""
    return bool(rel in keep or (stem in keep and "/ui/tabs/" in rel) or (tab and tab in keep))


def tab_part(rel, name=""):
    """Whether a marked file or block is one tab's own (its module, its registration, its steps)."""
    return "/ui/tabs/" in rel or name.startswith("tab ")


def leftovers(root):
    """The example's parts still there and not kept on purpose: [(relative path, what)]. A part that
    only serves a tab that is kept (the shared session, jobs, words, tests) is kept with it."""
    tree, keep = Tree(root), keep_list(root)
    shared_held = any(is_kept(rel, keep) for rel in tree.files if "/ui/tabs/" in rel)
    out = []
    for rel in sorted(tree.files):
        if not is_kept(rel, keep) and not (shared_held and "/ui/tabs/" not in rel):
            out.append((rel, "the example's file"))
    for rel in sorted(tree.blocks):
        for b in tree.blocks[rel][1]:
            if not is_kept(rel, keep, b["name"]) and not (shared_held and not b["name"].startswith("tab ")):
                out.append((rel, "the example's block" + (" (%s)" % b["name"] if b["name"] else "")))
    return out


# ----------------------------------------------------------------------------- the plan

def make_plan(root):
    """What `--apply` would do: a dict with "delete", "replace_app", "kept", "left", "blocks"
    ((path, block, "remove" or "kept")), "skeleton", "own" (a tab of the project is left) and "notes"."""
    tree, keep, seal = Tree(root), keep_list(root), read_seal(root)
    plan = {"delete": [], "left": [], "kept": [], "blocks": [], "replace_app": None, "skeleton": None, "notes": []}
    plan["notes"] += tree.errors
    if not tree.files and not tree.blocks and not tree.errors:
        plan["notes"].append("no example marker in this project: nothing to remove")
    modules = tree.tab_modules()
    app_rel = "%s/ui/app.py" % tree.package

    def verdict(rel):
        """"kept", "left" (changed or unsealed) or "go" for a marked whole file."""
        if is_kept(rel, keep):
            return "kept", ""
        if rel not in seal:
            return "left", "not in the seal (written by scaffold.py; `--seal` on an unchanged copy writes it)"
        if digest(os.path.join(tree.root, *rel.split("/"))) != seal[rel]:
            return "left", "changed since the scaffold: it may be yours now; name it in keep_example or remove it by hand"
        return "go", ""

    decided = {}
    for rel in sorted(tree.files):
        decided[rel] = verdict(rel)
    tab_files = [rel for rel in tree.files if rel in modules.values()]
    shared_held = any(decided[rel][0] != "go" for rel in tab_files)
    if shared_held:
        plan["notes"].append("a tab of the example stays: the parts it shares (session, jobs, words, tests) stay with it; "
                             "the tests of the tabs removed may need an edit by hand")
    for rel in sorted(tree.files):
        what, why = decided[rel]
        if what == "go" and shared_held and rel not in tab_files:
            what, why = "kept", ""
        if what == "kept":
            plan["kept"].append(rel)
        elif what == "left":
            plan["left"].append((rel, why))
        elif rel == app_rel:
            plan["replace_app"] = rel
        else:
            plan["delete"].append(rel)
    gone = set(plan["delete"])
    plan["own"] = any(rel not in gone for rel in modules.values())
    for rel in sorted(tree.blocks):
        for b in tree.blocks[rel][1]:
            tab = b["name"][4:].strip() if b["name"].startswith("tab ") else ""
            mod = modules.get(tab)
            if tab:
                held = is_kept(rel, keep, b["name"]) or (mod is not None and mod not in gone)
            else:
                held = shared_held and not b["instead"]
            plan["blocks"].append((rel, b, "kept" if held else "remove"))
    if not plan["own"] and tree.package:
        plan["skeleton"] = "%s/ui/tabs/main.py" % tree.package
    return plan


def apply_plan(root, plan):
    """Do the plan. Returns the lines to print."""
    tree = Tree(root)
    said = []
    own = plan["own"]
    by_file = {}
    for rel, b, what in plan["blocks"]:
        if what == "remove":
            by_file.setdefault(rel, []).append(b)
    for rel, bs in sorted(by_file.items()):
        text = read_text(os.path.join(tree.root, *rel.split("/")))
        lines = text.split("\n")
        for b in sorted(bs, key=lambda x: -x["begin"]):
            fresh = [l for l in b["instead"]] if (own is False or not b["if_no_own"]) else []
            lines[b["begin"] - 1:b["end"]] = fresh
            said.append("block   %s lines %d-%d%s" % (rel, b["begin"], b["end"], " (replaced)" if fresh else ""))
        write_text(os.path.join(tree.root, *rel.split("/")), "\n".join(lines))
    for rel in plan["delete"]:
        os.remove(os.path.join(tree.root, *rel.split("/")))
        said.append("deleted %s" % rel)
    if plan["replace_app"]:
        write_text(os.path.join(tree.root, *plan["replace_app"].split("/")), LEAN_APP.format(package=tree.package))
        said.append("rewrote %s (no session, no group field, no folder menu)" % plan["replace_app"])
    if plan["skeleton"]:
        write_text(os.path.join(tree.root, *plan["skeleton"].split("/")), SKELETON.format())
        said.append("wrote   %s (a skeleton tab: replace it by the first tab of the product)" % plan["skeleton"])
    return said


def report(root, plan, applied=None):
    out = []
    for rel in plan["kept"]:
        out.append("kept    %s (keep_example)" % rel)
    for rel, why in plan["left"]:
        out.append("LEFT    %s: %s" % (rel, why))
    if applied is None:
        for rel in plan["delete"]:
            out.append("delete  %s" % rel)
        if plan["replace_app"]:
            out.append("rewrite %s" % plan["replace_app"])
        for rel, b, what in plan["blocks"]:
            out.append("%-7s %s lines %d-%d %s" % ("block" if what == "remove" else "kept", rel, b["begin"], b["end"], b["name"]))
        if plan["skeleton"]:
            out.append("write   %s (no tab of the product's own is left)" % plan["skeleton"])
    else:
        out += applied
    out += plan["notes"]
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="python tools/scaffold/strip_example.py", description=__doc__.split("\n")[0])
    p.add_argument("--apply", action="store_true", help="do it (without it: say what would be done)")
    p.add_argument("--seal", action="store_true", help="write the seal of the marked files (scaffold.py does)")
    p.add_argument("--root", default=ROOT, help="the project (default: this one)")
    a = p.parse_args(argv)
    root = os.path.abspath(a.root)
    if a.seal:
        print("sealed %d example file(s) in %s" % (write_seal(root), SEAL))
        return 0
    keep = keep_list(root)
    problems = bad_reasons(keep)
    if problems:
        print("\n".join(problems))
        return 2
    plan = make_plan(root)
    applied = apply_plan(root, plan) if a.apply else None
    for line in report(root, plan, applied):
        print(line)
    if not a.apply:
        print("this was a look only; --apply does it")
        return 0
    left = leftovers(root)
    if left:
        print("not removed: %d part(s) of the example remain (kept on purpose, or yours now): %s" % (
            len(left), ", ".join(sorted(set(rel for rel, _ in left)))))
        return 1
    print("the example's tabs, jobs, tests and walk steps are gone; next: python checks/check.py --quick")
    return 0


if __name__ == "__main__":
    sys.exit(main())
