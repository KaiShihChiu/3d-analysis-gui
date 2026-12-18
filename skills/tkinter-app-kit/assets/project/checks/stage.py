"""Stages with exit gates: where the project is, what stops it from going on, what a person must say.

The stages and their gates are written once, in `docs/stages.json` (read `references/stages.md` of
the skill for the method). This script runs them.

    python checks/stage.py --status              the table of all stages (done / current / not started);
                                                 writes docs/progress.json
    python checks/stage.py --stage 3             the gates of stage 3 and of every stage before it: one
                                                 line per gate, PASS / FAIL / SKIP and why; exit 1 on a FAIL
    python checks/stage.py --confirm 3 "words"   record what a person said (their words, dated)
    python checks/check.py --stage 3             the same, through the one command
    python checks/stage.py --markdown            docs/stages.json as markdown (the body of references/stages.md)

    --windows    also run the gates that need a window (they call the existing check parts, which open
                 invisible Tk windows and take minutes). Without it they are SKIP: printed, not run,
                 and the stage is not "done" until they have passed once.
    --root DIR   the project (default: the folder above this file)

A gate is one of the types listed in stages.json under "gate_types". A FAIL says in words what is
wrong and what to do. A gate that needs a person is "confirmed": it passes only when a person's words
were recorded with --confirm; an agent records what it was told, in the person's words, never its own.

Standard library only. No window is opened by this script unless --windows is given.
"""
import sys

sys.dont_write_bytecode = True

import argparse  # noqa: E402
import datetime  # noqa: E402
import glob  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)                         # the tools this script imports are the project's own
STAGES = "docs/stages.json"
PROGRESS = "docs/progress.json"
SEAL = "docs/.seal.json"
NOT_PRODUCT = ("tkkit", "tests", "tools", "checks", "docs", "report", "scripts", "sample_data")
PLACEHOLDER = re.compile(r"TODO|YYYY-MM-DD|Paste the first request here|\(list them\)|\(the owner's display|<fill")
PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
COMMAND_SECONDS = 600
WINDOW_SECONDS = 3600


# ----------------------------------------------------------------------------- reading and writing

def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def write_json(path, data):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)


def load_stages(root):
    path = os.path.join(root, STAGES)
    if not os.path.isfile(path):
        raise SystemExit("stage: no %s in %s (scaffold the project with the skill's scripts/scaffold.py)" % (STAGES, root))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_progress(root):
    path = os.path.join(root, PROGRESS)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and isinstance(data.get("stages"), dict):
                return data
        except ValueError:
            pass
    return {"schema": 1, "stages": {}}


def package_names(root):
    """The product's package folders: those with an __init__.py that are not the kit's or the tools'."""
    out = []
    for name in sorted(os.listdir(root)):
        if name.startswith(".") or name in NOT_PRODUCT:
            continue
        if os.path.isfile(os.path.join(root, name, "__init__.py")):
            out.append(name)
    return out


# ----------------------------------------------------------------------------- markdown helpers

def strip_hidden(text):
    """The text without HTML comments and fenced code blocks (templates keep guidance in them)."""
    text = re.sub(r"(?s)<!--.*?-->", "", text)
    out, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append(line)
    return "\n".join(out)


def md_sections(text):
    """[(level, heading, body)] in order; a body runs to the next heading of the same or a higher level."""
    lines = strip_hidden(text).splitlines()
    heads = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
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


def find_section(text, pattern):
    """(heading, body) of the first section whose heading (number taken off) matches `pattern`, or None."""
    for _, title, body in md_sections(text):
        plain = re.sub(r"^[A-Z0-9][0-9.]*[.)]?\s+", "", title)
        if re.search(pattern, plain, re.I) or re.search(pattern, title, re.I):
            return title, body
    return None


def normal(text):
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()


def digest(text):
    return hashlib.sha256(normal(text).encode("utf-8")).hexdigest()


def words_in(body):
    """The words of a section body: table rules and headings are not words."""
    kept = [ln for ln in body.splitlines() if not re.match(r"^\s*\|?[\s:|-]+\|?\s*$", ln)]
    return len(re.findall(r"[^\W_]+", "\n".join(kept)))


def placeholder_lines(text):
    return [ln.strip() for ln in strip_hidden(text).splitlines() if PLACEHOLDER.search(ln)]


# ----------------------------------------------------------------------------- the seal

def make_seal(root):
    """What the docs said when the project was made: a hash of each markdown file under docs/ and of
    each of its sections. A file or a section whose hash is still the seal's is the untouched template."""
    seal = {"schema": 1, "files": {}}
    base = os.path.join(root, "docs")
    for where, dirs, files in os.walk(base):
        dirs.sort()
        for f in sorted(files):
            if f.endswith(".md"):
                path = os.path.join(where, f)
                text = read_text(path)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                seal["files"][rel] = {"file": digest(text),
                                      "sections": dict((t, digest(b)) for _, t, b in md_sections(text))}
    return seal


def write_seal(root):
    """Write docs/.seal.json (the scaffold does it once, after copying)."""
    seal = make_seal(root)
    write_json(os.path.join(root, SEAL), seal)
    return len(seal["files"])


def load_seal(root):
    path = os.path.join(root, SEAL)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh).get("files", {})
        except ValueError:
            return {}
    return {}


# ----------------------------------------------------------------------------- the context of a run

class Context(object):
    def __init__(self, root, allow_windows=False, python=None, today=None, progress=None):
        self.root = os.path.abspath(root)
        self.allow_windows = allow_windows
        self.python = python or sys.executable
        self.today = today or datetime.date.today().isoformat()
        self.progress = progress if progress is not None else load_progress(self.root)
        self.seal = load_seal(self.root)
        self.packages = package_names(self.root)
        self.tmp = None
        self.stage = 0
        if KIT not in sys.path:
            sys.path.insert(0, KIT)

    def temp(self):
        if self.tmp is None:
            self.tmp = tempfile.mkdtemp(prefix="stage-")
        return self.tmp

    def close(self):
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None

    def expand(self, text):
        """{package}, {python}, {tmp} and {root} in a path, a pattern or a command word."""
        if "{package}" in text:
            text = text.replace("{package}", self.packages[0] if self.packages else "<package>")
        if "{python}" in text:
            text = text.replace("{python}", self.python)
        if "{tmp}" in text:
            text = text.replace("{tmp}", self.temp().replace("\\", "/"))
        return text.replace("{root}", self.root)

    def path(self, rel):
        return os.path.join(self.root, *self.expand(rel).split("/"))

    def matches(self, rel):
        got = glob.glob(self.path(rel), recursive=True)
        return sorted(p for p in got if os.path.basename(p) != "__init__.py" or "__init__" in rel)

    def confirmations(self, n):
        return (self.progress.get("stages", {}).get(str(n)) or {}).get("confirmed", [])

    def waiver(self, n):
        """The words of the latest confirmation of stage n, or None."""
        got = self.confirmations(n)
        return got[-1]["words"] if got else None


# ----------------------------------------------------------------------------- gate types
# Each takes (context, gate) and returns (PASS | FAIL | SKIP, reason in words).

def _names(items, limit=6):
    items = list(items)
    more = " and %d more" % (len(items) - limit) if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


def gate_exists(ctx, g):
    missing = []
    for rel in g["paths"]:
        if not ctx.matches(rel):
            missing.append(ctx.expand(rel))
    if missing:
        return FAIL, "missing: %s" % _names(missing)
    return PASS, "%d path(s) exist" % len(g["paths"])


def _filled_one(ctx, g, path):
    rel = os.path.relpath(path, ctx.root).replace(os.sep, "/")
    text = read_text(path)
    sealed = ctx.seal.get(rel)
    if sealed and sealed["file"] == digest(text):
        return "%s is still the untouched template" % rel
    sections = g.get("sections")
    if not sections:
        hits = placeholder_lines(text)
        if hits:
            return "%s still has placeholder text: %s" % (rel, _names(["'%s'" % h[:50] for h in hits], 3))
        need = g.get("min_words", 0)
        if words_in(strip_hidden(text)) < need:
            return "%s has fewer than %d words" % (rel, need)
        return None
    for pat in sections:
        found = find_section(text, pat)
        if not found:
            return "%s has no section named like '%s'" % (rel, pat)
        title, body = found
        if sealed and sealed["sections"].get(title) == digest(body):
            return "%s: the section '%s' is still the template's text" % (rel, title)
        hits = placeholder_lines(body)
        if hits:
            return "%s: the section '%s' still has placeholder text: %s" % (rel, title, _names(["'%s'" % h[:50] for h in hits], 3))
        if words_in(body) < g.get("min_words", 8):
            return "%s: the section '%s' has fewer than %d words" % (rel, title, g.get("min_words", 8))
    return None


def gate_filled(ctx, g):
    paths = ctx.matches(g["path"])
    if not paths:
        return FAIL, "%s does not exist" % ctx.expand(g["path"])
    first = None
    for p in paths:
        why = _filled_one(ctx, g, p)
        if why is None:
            return PASS, "%s is filled" % os.path.relpath(p, ctx.root).replace(os.sep, "/")
        first = first or why
    return FAIL, first


def _table_rows(body):
    rows = []
    for ln in body.splitlines():
        if ln.strip().startswith("|") and not re.match(r"^\s*\|?[\s:|-]+\|?\s*$", ln):
            rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
    return rows[1:]                                              # the first row is the header


def gate_table_rows(ctx, g):
    path = ctx.path(g["path"])
    if not os.path.isfile(path):
        return FAIL, "%s does not exist" % g["path"]
    found = find_section(read_text(path), g["section"])
    if not found:
        return FAIL, "%s has no section named like '%s'" % (g["path"], g["section"])
    col = g.get("column", 0)
    rows = [r for r in _table_rows(found[1]) if len(r) > col and r[col] and not PLACEHOLDER.search(r[col])]
    if len(rows) < g.get("min_rows", 1):
        return FAIL, "the table of '%s' has %d filled row(s), %d needed" % (found[0], len(rows), g.get("min_rows", 1))
    return PASS, "%d row(s) filled" % len(rows)


def gate_json_file(ctx, g):
    path = ctx.path(g["path"])
    if not os.path.isfile(path):
        return FAIL, "%s does not exist" % g["path"]
    try:
        data = json.loads(read_text(path))
    except ValueError as e:
        return FAIL, "%s is not valid JSON: %s" % (g["path"], e)
    missing = [k for k in g.get("keys", []) if k not in data]
    return (FAIL, "%s lacks the keys %s" % (g["path"], _names(missing))) if missing else (PASS, "valid")


def gate_grep(ctx, g):
    pattern = re.compile(ctx.expand(g["pattern"]), re.M)
    files = []
    for rel in g["paths"]:
        files += ctx.matches(rel)
    files = [f for f in dict.fromkeys(files) if os.path.isfile(f)]
    hit = []
    for f in files:
        try:
            if pattern.search(read_text(f)):
                hit.append(os.path.relpath(f, ctx.root).replace(os.sep, "/"))
        except OSError:
            continue
    if g.get("absent"):
        if hit:
            return FAIL, "found '%s' in %s" % (g["pattern"], _names(hit))
        return PASS, "not found in %d file(s)" % len(files)
    if not files:
        return FAIL, "no file matches %s" % _names(g["paths"])
    if not hit:
        return FAIL, "'%s' is not in any of %d file(s) (%s)" % (g["pattern"], len(files), _names(g["paths"]))
    return PASS, "found in %s" % _names(hit, 3)


def run_command(ctx, argv, seconds):
    argv = [ctx.expand(a) for a in argv]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        res = subprocess.run(argv, cwd=ctx.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             timeout=seconds)
    except subprocess.TimeoutExpired:
        return FAIL, "`%s` did not finish in %d s" % (" ".join(argv[1:]), seconds)
    except OSError as e:
        return FAIL, "`%s` could not start: %s" % (" ".join(argv[1:]), e)
    out = res.stdout.decode("utf-8", "replace").strip().splitlines()
    if res.returncode == 0:
        return PASS, "`%s` exited 0%s" % (" ".join(argv[1:]), (": " + out[-1][:100]) if out else "")
    return FAIL, "`%s` exited %d: %s" % (" ".join(argv[1:]), res.returncode, " / ".join(x[:120] for x in out[-3:]))


def gate_command(ctx, g):
    return run_command(ctx, g["command"], g.get("seconds", COMMAND_SECONDS))


def gate_window(ctx, g):
    """A gate that needs a window is delegated to the existing check parts (checks/check.py --only layout,
    checks/interface.py, ...). They open invisible Tk windows and take minutes, so they run only when asked."""
    shown = "`%s`" % " ".join(g["command"][1:])
    if not ctx.allow_windows:
        return SKIP, "needs a window, not run: %s (give --windows to run it)" % shown
    return run_command(ctx, g["command"], g.get("seconds", WINDOW_SECONDS))


def gate_confirmed(ctx, g):
    got = ctx.confirmations(ctx.stage)
    if got:
        return PASS, "a person said: \"%s\" (%s)" % (got[-1]["words"][:100], got[-1]["date"])
    return FAIL, "no person's words are recorded for stage %d" % ctx.stage


def wireframe_sets(ctx):
    """[(set folder, latest round folder, round number)] of the screen sets under docs/wireframes."""
    from tools.wireframe import rounds
    out = []
    base = ctx.path("docs/wireframes")
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            found = rounds.list_rounds(os.path.join(base, name))
            if found:
                out.append((os.path.join(base, name), found[-1][1], found[-1][0]))
    return out


def _no_sets(ctx, g):
    said = ctx.waiver(2)
    if g.get("or_confirmed") and said:
        return PASS, "no wireframe; a person said: \"%s\"" % said[:100]
    return FAIL, "no wireframe set under docs/wireframes (a round-1/wireframe.json), and no person's words to go on without one"


def gate_wireframe_valid(ctx, g):
    from tools.wireframe import schema
    sets = wireframe_sets(ctx)
    if not sets:
        return _no_sets(ctx, g)
    for _, folder, n in sets:
        try:
            schema.load(os.path.join(folder, "wireframe.json"))
        except schema.WireframeError as e:
            return FAIL, "round-%d of %s: %s" % (n, os.path.basename(os.path.dirname(folder)), str(e).replace("\n", " "))
    return PASS, "%d screen set(s) valid" % len(sets)


def gate_wireframe_answered(ctx, g):
    from tools.wireframe import rounds
    sets = wireframe_sets(ctx)
    if not sets:
        return PASS, "no wireframe set, nothing to answer"
    for set_dir, _, _ in sets:
        found = rounds.list_rounds(set_dir)
        for i, (n, folder) in enumerate(found[:-1]):
            try:
                fb = rounds.read_feedback(folder)
            except ValueError as e:
                return FAIL, str(e)
            if not fb:
                continue
            answers = rounds.read_changes(found[i + 1][1])
            ids = [c["id"] for c in fb.get("comments", []) + fb.get("marks", [])]
            open_ = [x for x in ids if not (answers.get(x) or {}).get("answer")]
            if open_:
                return FAIL, "round %d of %s: %d of %d comment(s) are not answered in round-%d/changes.md (%s)" % (
                    n, os.path.basename(set_dir), len(open_), len(ids), found[i + 1][0], _names(open_, 4))
    return PASS, "every comment of an earlier round is answered"


def gate_wireframe_density(ctx, g):
    from tools.wireframe import density, schema
    sets = wireframe_sets(ctx)
    if not sets:
        return _no_sets(ctx, g)
    flags = []
    for _, folder, _ in sets:
        try:
            data = schema.load(os.path.join(folder, "wireframe.json"))
        except schema.WireframeError as e:
            return FAIL, str(e).replace("\n", " ")
        for row in density.measure(data):
            for f in row["flags"]:
                flags.append("%s: %s" % (row["path"], f))
    if flags:
        said = ctx.waiver(2)
        if g.get("or_confirmed") and said:
            return PASS, "%d density flag(s) accepted; a person said: \"%s\"" % (len(flags), said[:80])
        return FAIL, "%d density flag(s): %s" % (len(flags), _names(flags, 3))
    return PASS, "no page is over the thresholds"


def gate_wireframe_approved(ctx, g):
    from tools.wireframe import rounds
    sets = wireframe_sets(ctx)
    if not sets:
        return _no_sets(ctx, g)
    for set_dir, folder, n in sets:
        try:
            state = rounds.round_state(rounds.read_feedback(folder))
        except ValueError as e:
            return FAIL, str(e)
        if state != "approved":
            said = ctx.waiver(2)
            if g.get("or_confirmed") and said:
                return PASS, "round %d of %s is %s; a person said to go on: \"%s\"" % (
                    n, os.path.basename(set_dir), state, said[:80])
            return FAIL, "round %d of %s is %s, not approved" % (n, os.path.basename(set_dir), state)
    return PASS, "the latest round of every set is approved"


def gate_spec_density(ctx, g):
    from tools.wireframe import schema, spec_density
    sets = wireframe_sets(ctx)
    spec = ctx.path("docs/spec/ui.md")
    if not os.path.isfile(spec):
        return FAIL, "docs/spec/ui.md does not exist"
    if not sets:
        said = ctx.waiver(2)
        if said:
            return PASS, "no wireframe to merge; a person said: \"%s\"" % said[:80]
        return FAIL, "no approved wireframe to merge into the spec"
    problems = []
    for _, folder, _ in sets:
        try:
            data = schema.load(os.path.join(folder, "wireframe.json"))
        except schema.WireframeError as e:
            return FAIL, str(e).replace("\n", " ")
        problems += spec_density.check(data, read_text(spec))
    if problems:
        return FAIL, "%d finding(s): %s" % (len(problems), _names(problems, 3))
    return PASS, "the spec carries every page and region and stays under the thresholds"


def acceptance_rows(ctx):
    path = ctx.path("docs/spec/acceptance.md")
    if not os.path.isfile(path):
        return None
    out = []
    for ln in strip_hidden(read_text(path)).splitlines():
        if ln.strip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 4 and re.match(r"^[A-Z]\d+$", cells[0]):
                out.append(cells)
    return out


def gate_acceptance_proofs(ctx, g):
    rows = acceptance_rows(ctx)
    if rows is None:
        return FAIL, "docs/spec/acceptance.md does not exist"
    if not rows:
        return FAIL, "docs/spec/acceptance.md has no numbered line"
    bad = []
    for cells in rows:
        proof = cells[2]
        files = re.findall(r"[\w./-]+\.py", proof)
        if not proof:
            bad.append("%s names no proof" % cells[0])
        elif files:
            for f in files:
                if not os.path.isfile(ctx.path(f)):
                    bad.append("%s names %s, which does not exist" % (cells[0], f))
        elif "walk step" not in proof.lower():
            bad.append("%s names neither a test file nor a walk step" % cells[0])
    if bad:
        return FAIL, "%d line(s): %s" % (len(bad), _names(bad, 3))
    return PASS, "%d acceptance line(s), each with a proof that exists" % len(rows)


def gate_acceptance_closed(ctx, g):
    rows = acceptance_rows(ctx)
    if not rows:
        return FAIL, "docs/spec/acceptance.md has no numbered line"
    open_ = [c[0] for c in rows if c[3].lower().startswith("open") or not c[3]]
    if open_:
        return FAIL, "%d acceptance line(s) still open: %s" % (len(open_), _names(open_))
    return PASS, "no acceptance line is open"


def gate_example_stripped(ctx, g):
    """No part of the scaffold's example (its tabs, their jobs, tests and walk steps, its context
    sentences) is left beside the product's own tabs, unless `keep_example` in checks/config.json says
    why it stays. A scan of marker comments (tools/scaffold/strip_example.py): no window."""
    import importlib.util
    path = ctx.path("tools/scaffold/strip_example.py")
    if not os.path.isfile(path):
        return PASS, "this project has no tools/scaffold/strip_example.py: no example markers to look for"
    spec = importlib.util.spec_from_file_location("tkkit_strip_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    keep = module.keep_list(ctx.root)
    bad = module.bad_reasons(keep)
    if bad:
        return FAIL, "keep_example in checks/config.json: " + "; ".join(bad)
    left = module.leftovers(ctx.root)
    tree = module.Tree(ctx.root)
    own = tree.own_tabs()
    if not left:
        if keep:
            return PASS, "no example left except what keep_example keeps (%s)" % _names(sorted(keep), 4)
        return PASS, "no part of the example is left"
    first = sorted(left, key=lambda item: ("/ui/tabs/" not in item[0], item[0]))      # the tabs first
    where = _names(list(dict.fromkeys("%s (%s)" % (rel, what) for rel, what in first)), 4)
    if own:
        return FAIL, ("the example is still registered next to the product's own tab%s %s: %s" % (
            "s" if len(own) > 1 else "", _names(own, 3), where))
    return FAIL, "only the example's tabs and sentences are there, no tab of the product's own: " + where


GATES = {
    "exists": gate_exists, "filled": gate_filled, "table_rows": gate_table_rows, "json_file": gate_json_file,
    "grep": gate_grep, "command": gate_command, "window": gate_window, "confirmed": gate_confirmed,
    "wireframe_valid": gate_wireframe_valid, "wireframe_answered": gate_wireframe_answered,
    "wireframe_density": gate_wireframe_density, "wireframe_approved": gate_wireframe_approved,
    "spec_density": gate_spec_density, "acceptance_proofs": gate_acceptance_proofs,
    "acceptance_closed": gate_acceptance_closed, "example_stripped": gate_example_stripped,
}


def run_gate(ctx, g):
    """{"id", "type", "status", "reason", "fix", "why"} for one gate; a gate that raises FAILs with the error."""
    fn = GATES.get(g.get("type"))
    if fn is None:
        status, reason = FAIL, "the gate type '%s' is not known (stages.json gate_types)" % g.get("type")
    else:
        try:
            status, reason = fn(ctx, g)
        except Exception as e:                                      # a broken gate is a failed gate, said in words
            status, reason = FAIL, "the gate could not run: %s: %s" % (type(e).__name__, e)
    return {"id": g["id"], "type": g.get("type"), "status": status, "reason": reason,
            "fix": g.get("fix", ""), "why": g.get("why", "")}


# ----------------------------------------------------------------------------- stages and progress

def run_stage(ctx, stage):
    ctx.stage = stage["n"]
    results = [run_gate(ctx, g) for g in stage["gates"]]
    return {"n": stage["n"], "title": stage["title"], "gates": results}


def stage_status(res):
    """'done' when every gate passed; 'blocked' when one failed; 'waiting' when none failed and
    a window gate was not run."""
    states = [g["status"] for g in res["gates"]]
    if FAIL in states:
        return "blocked"
    if SKIP in states:
        return "waiting"
    return "done"


def update_progress(ctx, results, stop_at=None):
    """Write docs/progress.json from the results: per stage its status, date, what passed and what a
    person confirmed. The first stage that is not done is the current one; later stages are not started."""
    old = ctx.progress.get("stages", {})
    stages = {}
    current = None
    for res in results:
        n = str(res["n"])
        status = stage_status(res)
        prev = old.get(n, {})
        done = status == "done" and current is None
        if not done and current is None:
            current = res["n"]
        stages[n] = {
            "title": res["title"],
            "status": "done" if done else ("current" if res["n"] == current else "not started"),
            "date": (prev.get("date") if prev.get("status") == "done" and done else ctx.today) if done else "",
            "passed": [g["id"] for g in res["gates"] if g["status"] == PASS],
            "failed": [g["id"] for g in res["gates"] if g["status"] == FAIL],
            "skipped": [g["id"] for g in res["gates"] if g["status"] == SKIP],
            "confirmed": prev.get("confirmed", []),
        }
    for n, prev in old.items():                                       # stages not evaluated this time keep their words
        if n not in stages:
            stages[n] = {"title": prev.get("title", ""), "status": "not started", "date": "", "passed": [],
                         "failed": [], "skipped": [], "confirmed": prev.get("confirmed", [])}
    data = {"schema": 1, "updated": ctx.today, "current": current, "stages": stages}
    write_json(os.path.join(ctx.root, PROGRESS), data)
    ctx.progress = data
    return data


def print_gates(res, out):
    out("Stage %d: %s" % (res["n"], res["title"]))
    for g in res["gates"]:
        out("  %-4s %s: %s" % (g["status"], g["id"], g["reason"]))
        if g["status"] == FAIL and g["fix"]:
            out("       to do: %s" % g["fix"])


def run_upto(ctx, stages, upto, out=print):
    """Run the gates of stages 0..upto (all of them, not stopping at the first failure)."""
    results = []
    for st in stages["stages"]:
        if st["n"] <= upto:
            res = run_stage(ctx, st)
            print_gates(res, out)
            results.append(res)
    return results


def table(data, stages):
    rows = [("stage", "name", "status", "gates", "said by a person")]
    for st in stages["stages"]:
        rec = data["stages"].get(str(st["n"]), {})
        total = len(st["gates"])
        passed = len(rec.get("passed", []))
        words = rec.get("confirmed", [])
        status = rec.get("status", "not started")
        extra = ""
        if rec.get("failed"):
            extra = "  blocked by: " + _names(rec["failed"], 3)
        elif rec.get("skipped"):
            extra = "  window gates not run: " + _names(rec["skipped"], 3)
        rows.append((str(st["n"]), st["title"], status, "%d/%d" % (passed, total) if status != "not started" else "-",
                     ("%d (\"%s\")" % (len(words), words[-1]["words"][:30]) if words else "-") + extra))
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    lines = []
    for r in rows:
        lines.append("  ".join(r[i].ljust(widths[i]) for i in range(4)) + "  " + r[4])
    return "\n".join(lines)


CONFIRMATION_TYPES = ("confirmed", "wireframe_approved")      # gates only a person can make pass


def gate_types(stages):
    """{gate id: type} over every stage of docs/stages.json."""
    return dict((g["id"], g["type"]) for st in stages["stages"] for g in st["gates"])


def stage_lines(results, stages):
    """The per-stage lines and the one-line summary of `--status`, from the gates of EVERY stage (not
    only those up to the current one): `current` says where the first open stage is, these say how far
    the automatic gates reach and what waits for a person.

    Returns (lines, summary). A stage's automatic gates are all its gates but the confirmations;
    a window gate that was not run is not a failure but is named, so a green summary never hides it.
    """
    types = gate_types(stages)
    lines, furthest, stopped, waiting, unrun = [], None, False, [], []
    for res in results:
        gates = res["gates"]
        passed = [g for g in gates if g["status"] == PASS]
        asked = [g for g in gates if g["status"] != PASS and types.get(g["id"]) in CONFIRMATION_TYPES]
        failed = [g for g in gates if g["status"] == FAIL and g not in asked]
        skipped = [g for g in gates if g["status"] == SKIP and g not in asked]
        text = "stage %d %s: gates passed %d of %d" % (res["n"], res["title"], len(passed), len(gates))
        if asked:
            text += "; waiting for: " + ", ".join(g["id"] for g in asked)
        if failed:
            text += "; failing: " + ", ".join(g["id"] for g in failed)
        if skipped:
            text += "; window gates not run: " + ", ".join(g["id"] for g in skipped)
        lines.append(text)
        if failed:
            stopped = True
        if not stopped:
            furthest = res["n"]
        waiting += ["stage %d %s" % (res["n"], g["id"]) for g in asked]
        unrun += [g["id"] for g in skipped]
    summary = "furthest stage whose automatic gates all pass: %s" % (furthest if furthest is not None else "none")
    if unrun:
        summary += " (window gates not run: %d; --windows runs them)" % len(unrun)
    summary += "; blocked by confirmations: " + (", ".join(waiting) if waiting else "none")
    return lines, summary


def run_status(ctx, stages, out=print):
    """Run every stage's gates. `current` is the first stage that is not done (later stages are 'not
    started' in the table and in docs/progress.json); below the table, per stage, how many gates passed
    and what it waits for, then the one-line summary of how far the automatic gates reach."""
    everything, results = [], []
    windows = ctx.allow_windows
    try:
        for st in stages["stages"]:
            beyond = bool(results) and stage_status(results[-1]) != "done"
            ctx.allow_windows = windows and not beyond      # --windows runs the windows up to the current stage only
            res = run_stage(ctx, st)
            everything.append(res)
            if not beyond:
                results.append(res)
    finally:
        ctx.allow_windows = windows
    data = update_progress(ctx, results)
    out(table(data, stages))
    cur = data["current"]
    if cur is not None:
        res = [r for r in results if r["n"] == cur][0]
        out("")
        out("Current: stage %d, %s." % (cur, res["title"]))
        for g in res["gates"]:
            if g["status"] != PASS:
                out("  %-4s %s: %s" % (g["status"], g["id"], g["reason"]))
                if g["fix"]:
                    out("       to do: %s" % g["fix"])
    else:
        out("")
        out("Every stage is done.")
    lines, summary = stage_lines(everything, stages)
    out("")
    for line in lines:
        out(line)
    out("")
    out(summary)
    return data


def markdown(stages):
    """docs/stages.json as markdown: one section per stage, so that a reference never drifts from the source."""
    out = []
    for st in stages["stages"]:
        out += ["### Stage %d: %s" % (st["n"], st["title"]), "", st["purpose"], ""]
        out += ["- **Inputs:** " + "; ".join(st["inputs"]),
                "- **Fill:** " + (", ".join("`%s`" % f for f in st["files"]) or "nothing"),
                "- **Commands:** " + ("; ".join("`%s`" % c for c in st["commands"]) or "none"),
                "- **Exit gate:**"]
        for g in st["gates"]:
            win = " (needs a window)" if g["type"] == "window" else ""
            out.append("  - `%s` (%s)%s: %s" % (g["id"], g["type"], win, g["why"]))
        out.append("- **A person confirms:** " + (st["confirm"] or "nothing (the gates are enough)"))
        out.append("- **Mistakes it prevents:**")
        out += ["  - " + m for m in st["prevents"]]
        out.append("")
    return "\n".join(out)


def confirm(root, n, words, today=None, stages=None):
    """Record a person's words for stage n in docs/progress.json. Returns the record."""
    stages = stages or load_stages(root)
    if n not in [s["n"] for s in stages["stages"]]:
        raise ValueError("there is no stage %s" % n)
    words = (words or "").strip()
    if len(words) < 3 or PLACEHOLDER.search(words):
        raise ValueError("record what the person said, in their words (at least a few words)")
    data = load_progress(root)
    rec = data["stages"].setdefault(str(n), {"title": "", "status": "not started", "date": "", "passed": [],
                                             "failed": [], "skipped": [], "confirmed": []})
    entry = {"date": today or datetime.date.today().isoformat(), "words": words}
    rec.setdefault("confirmed", []).append(entry)
    data["updated"] = entry["date"]
    write_json(os.path.join(root, PROGRESS), data)
    return entry


# ----------------------------------------------------------------------------- the command line

def _stdout_safe():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    p = argparse.ArgumentParser(prog="python checks/stage.py", description=__doc__.split("\n")[0])
    p.add_argument("--status", action="store_true", help="the table of all stages; writes docs/progress.json")
    p.add_argument("--stage", type=int, metavar="N", help="run the gates of stage N and every stage before it")
    p.add_argument("--confirm", nargs=2, metavar=("N", "WORDS"), help="record a person's words for stage N")
    p.add_argument("--markdown", action="store_true", help="print docs/stages.json as markdown")
    p.add_argument("--windows", action="store_true", help="also run the gates that need a window")
    p.add_argument("--root", default=KIT, help="the project (default: the folder above this file)")
    a = p.parse_args(argv)
    _stdout_safe()
    root = os.path.abspath(a.root)
    if a.confirm:
        try:
            entry = confirm(root, int(a.confirm[0]), a.confirm[1])
        except ValueError as e:
            print("stage: %s" % e)
            return 2
        print("recorded for stage %s (%s): \"%s\"" % (a.confirm[0], entry["date"], entry["words"]))
        return 0
    stages = load_stages(root)
    if a.markdown:
        print(markdown(stages))
        return 0
    ctx = Context(root, allow_windows=a.windows)
    try:
        if a.stage is not None:
            if a.stage not in [s["n"] for s in stages["stages"]]:
                print("stage: there is no stage %d" % a.stage)
                return 2
            results = run_upto(ctx, stages, a.stage)
            update_progress(ctx, results)
            failed = [(r["n"], g) for r in results for g in r["gates"] if g["status"] == FAIL]
            skipped = [g for r in results for g in r["gates"] if g["status"] == SKIP]
            print("")
            if failed:
                print("FAIL: %d gate(s) failed, first: stage %d %s" % (len(failed), failed[0][0], failed[0][1]["id"]))
                return 1
            print("PASS: the gates of stages 0 to %d passed%s" % (
                a.stage, "; %d window gate(s) were not run (give --windows)" % len(skipped) if skipped else ""))
            return 0
        run_status(ctx, stages)
        return 0
    finally:
        ctx.close()


if __name__ == "__main__":
    sys.exit(main())
