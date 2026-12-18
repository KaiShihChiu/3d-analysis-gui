"""A project started by copying files by hand begins with a missing folder, a stale import and a
check that was never run. This script copies the kit's project template to a new folder, gives the
example package the product's name, and says what to run first.

    python scaffold.py <target folder> --name <package name> [--title "Window title"] [--force]

What it does:
- copies `assets/project/` (beside this script's folder) to the target: the kit (`tkkit/`), its
  tests, the tools, the check with the per-part checks (`checks/`), the example application;
- renames the example package `app/` to `<package name>/` and rewrites what names it outside the
  kit (`tkkit/`, `tests/kit/` are copied as they are): `import app` and `from app...` statements,
  also where a docstring, a comment or a sentence shows one, the uses of the imported package by
  its name (`app.APP_TITLE`), the strings `"app"` and `"app.<module>"`, `python -m app` and
  `app/<path>` in texts. A file's name is not the package: `"app.py"` stays. A file where `app` is
  the imported package and also a variable is named, and its uses are left for a person;
- sets the window title where the template says `APP_TITLE = "..."`;
- leaves out what belongs to a run, not to a project: caches, the report, the budget history;
- prints the next steps.

It refuses a target that exists and is not empty, unless `--force` (which overwrites files of the
same name and keeps the others). The package name must be a Python identifier that is not taken
by the template (`tkkit`, `tests`, `tools`, `checks`) or by the standard library.

Standard library only.
"""
import argparse
import ast
import importlib.util
import io
import json
import keyword
import os
import re
import shutil
import sys
import tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "project")
EXAMPLE = "app"
TAKEN = ("tkkit", "tests", "tools", "checks", "docs", "report", "scripts")
SKIP_DIRS = ("__pycache__", ".git", "report", "sample_data", ".venv", ".idea", ".vscode", ".check.lock")
SKIP_FILES = (".budget_history.json",)
TEXT_SUFFIXES = (".py", ".md", ".txt", ".json", ".cfg", ".toml", ".ini", ".bat", ".sh", ".ps1", "")
# "app.<one of these>" is a file's name, never the package and a module of it
FILE_SUFFIXES = ("py", "pyw", "pyc", "pyi", "md", "txt", "json", "cfg", "toml", "ini", "bat", "sh", "ps1",
                 "csv", "log", "png", "ico", "html", "exe", "spec", "yml", "yaml", "lock")


def check_name(name):
    """None when `name` can be the package's name, else why it cannot."""
    if not name.isidentifier() or keyword.iskeyword(name):
        return "%r is not a Python identifier" % name
    if name != name.lower():
        return "%r: a package name is written in lower case" % name
    if name in TAKEN:
        return "%r is a folder of the template" % name
    known = getattr(sys, "stdlib_module_names", None)
    if (known is not None and name in known) or name in sys.builtin_module_names:
        return "%r would hide a module of the standard library" % name
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError, AttributeError):
        spec = None
    origin = (getattr(spec, "origin", None) or "").replace("\\", "/").lower()
    # the template's own example package is importable when this runs from the template's folder:
    # it is what the new package replaces, never a module it would hide
    own = tuple(p.replace("\\", "/").lower() for p in (HERE, TEMPLATE))
    if spec is not None and "site-packages" not in origin and not origin.startswith(own):
        return "%r would hide a module that Python already has (%s)" % (name, origin or "built in")
    return None


def package_uses(text, old=EXAMPLE):
    """Where Python source `text` uses the package `old` by its bare name after `import old`:
    ([(line, column in characters)], clash). `clash` is True when the same name is also a variable,
    a parameter or another import there, so that no use can be rewritten safely; the list is then
    empty. Source that does not parse, or does not import the package by name, gives ([], False)."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return [], False
    imported, other, uses = False, False, []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.asname is None and (a.name == old or a.name.startswith(old + ".")):
                    imported = True
                elif a.asname == old:
                    other = True
        elif isinstance(node, ast.ImportFrom):
            other = other or any((a.asname or a.name) == old for a in node.names)
        elif isinstance(node, ast.arg):
            other = other or node.arg == old
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            other = other or old in node.names
        elif isinstance(node, ast.ExceptHandler):
            other = other or node.name == old
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            other = other or node.name == old
        elif isinstance(node, ast.Name) and node.id == old:
            if isinstance(node.ctx, ast.Load):
                uses.append((node.lineno, node.col_offset))
            else:
                other = True
    if not imported or not uses:
        return [], False
    if other:
        return [], True
    lines = text.split("\n")
    found = []
    for line, col in uses:                                  # ast counts columns in UTF-8 bytes
        found.append((line, len(lines[line - 1].encode("utf-8")[:col].decode("utf-8"))))
    return sorted(found), False


def _import_shown(old):
    """The pattern of an import of the package `old` wherever it is written, not only at the start
    of a line: `import old`, `import old.sub as x`, `import old, sys`, `from old.sub import x`. The
    group "other" is set for `from <another module> import old`, which is another name."""
    o = re.escape(old)
    return re.compile(
        r"(?m)(?P<other>\bfrom\s+[\w.]+\s+)?\bimport\s+(?P<a>%s)(?=\s*$|\s*[;,)\]`'\"#.]|\s+as\b)"
        r"|\bfrom\s+(?P<b>%s)(?=(?:\.[A-Za-z_][\w.]*)?\s+import\b)" % (o, o))


def _rename_shown_imports(text, name, old):
    def one(m):
        if m.group("other"):
            return m.group(0)
        which = "a" if m.group("a") else "b"
        cut = m.start(which) - m.start()
        return m.group(0)[:cut] + name + m.group(0)[cut + len(old):]
    return _import_shown(old).sub(one, text)


def _rename_where_shown(text, name, old):
    """Python source `text` with the package's dotted uses (`old.APP_TITLE`) rewritten inside
    every string and comment that itself shows an import of the package: a docstring that says
    `import old`, then `old.main()`, is about the package. A string or comment that shows no
    import is left alone (`old.x` there may be anything), and so is a file name (`old.py`)."""
    shown = _import_shown(old)
    use = re.compile(r"(?<![\w./\\-])%s(?=\.[A-Za-z_])(?!\.(?:%s)\b)" % (re.escape(old), "|".join(FILE_SUFFIXES)))
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError, ValueError):
        return text
    starts, at = [], 0
    for line in text.split("\n"):
        starts.append(at)
        at += len(line) + 1
    edits = []
    for tok in tokens:
        if tok.type not in (tokenize.STRING, tokenize.COMMENT):
            continue
        if not any(not m.group("other") for m in shown.finditer(tok.string)):
            continue
        new = use.sub(name, tok.string)
        if new != tok.string:
            edits.append((starts[tok.start[0] - 1] + tok.start[1], starts[tok.end[0] - 1] + tok.end[1], new))
    for a, b, new in reversed(edits):
        text = text[:a] + new + text[b:]
    return text


def rename_in_text(text, name, title=None, old=EXAMPLE, python=False):
    """`text` with every reference to the example package `old` rewritten to `name`: import
    statements (also where one is shown inside a docstring, a comment or a sentence), dotted
    module strings, `-m old`, `old/<path>`, and (with `title`) the APP_TITLE line. A file name is
    not the package: `"old.py"` (any of FILE_SUFFIXES) stays. With `python`, the text is Python
    source: the uses of the imported package by its bare name (`old.APP_TITLE` after `import old`)
    are rewritten as well, unless the name is also a variable there (see `package_uses`), and so
    are its dotted uses inside a string or comment that shows the import."""
    if python:
        lines = text.split("\n")
        for line, col in reversed(package_uses(text, old)[0]):
            row = lines[line - 1]
            if row[col:col + len(old)] == old:
                lines[line - 1] = row[:col] + name + row[col + len(old):]
        text = _rename_where_shown("\n".join(lines), name, old)
    o = re.escape(old)
    text = re.sub(r"(?m)^(\s*from\s+)%s(\s+import\b|\.)" % o, r"\g<1>%s\g<2>" % name, text)
    text = re.sub(r"(?m)^(\s*import\s+)%s(\s*$|\s+as\b|\.|\s*#)" % o, r"\g<1>%s\g<2>" % name, text)
    text = _rename_shown_imports(text, name, old)
    text = re.sub(r"(-m\s+)%s\b" % o, r"\g<1>%s" % name, text)

    def module_string(m):
        tail = m.group(2) or ""
        if tail.rsplit(".", 1)[-1].lower() in FILE_SUFFIXES:
            return m.group(0)               # "old.py" names a file, not the package
        return "%s%s%s%s" % (m.group(1), name, tail, m.group(1))
    text = re.sub(r"([\"'])%s(\.[A-Za-z_][\w.]*)?\1" % o, module_string, text)
    text = re.sub(r"(?m)^(\s*)%s/" % o, r"\g<1>%s/" % name, text)            # a path at a line's start
    text = re.sub(r"(?<![\w./])%s/(?=[\w_]+(\.py|/))" % o, name + "/", text)    # app/ui/x.py in a text
    if title is not None:
        literal = json.dumps(title, ensure_ascii=False)      # a double-quoted Python string as well
        text = re.sub(r"(?m)^(APP_TITLE\s*=\s*).*$", lambda m: m.group(1) + literal, text)
    return text


def _files(source):
    for where, dirs, files in os.walk(source):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            if f.endswith((".pyc", ".pyo")) or f in SKIP_FILES:
                continue
            yield os.path.relpath(os.path.join(where, f), source)


def seal_docs(target):
    """Write docs/.seal.json: a hash of each markdown document of docs/ and of each of its sections as
    copied, so that `python checks/stage.py` can tell a template that was filled from one that was
    not. Done by the project's own checks/stage.py (the same code reads the seal). Returns how many
    documents were sealed, 0 when the template has no stage script."""
    import importlib.util
    path = os.path.join(target, "checks", "stage.py")
    if not os.path.isfile(path):
        return 0
    spec = importlib.util.spec_from_file_location("tkkit_stage_seal", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.write_seal(target)


def _load_strip(target):
    """The project's own tools/scaffold/strip_example.py as a module, None when the template has none."""
    import importlib.util
    path = os.path.join(target, "tools", "scaffold", "strip_example.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("tkkit_strip_example", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seal_example(target):
    """Write tools/scaffold/example.seal.json: the hash of each file that is the example's as it was
    copied and renamed, so that strip_example.py deletes only a file nobody changed. Returns how many
    files were sealed, 0 when the template has no strip script."""
    module = _load_strip(target)
    return module.write_seal(target) if module else 0


def strip_example(target, say=print):
    """Run the project's strip_example.py --apply; returns its exit code (0: the example is gone)."""
    module = _load_strip(target)
    if module is None:
        say("the template has no tools/scaffold/strip_example.py: nothing was stripped")
        return 2
    return module.main(["--root", target, "--apply"])


def scaffold(target, name, title=None, force=False, source=TEMPLATE, say=print, strip=False):
    """Copy the template at `source` to `target` with the example package named `name`. Returns
    {"files": n, "renamed": n files whose text changed, "stripped": the exit code of strip_example when
    `strip` (the example's tabs, jobs, tests and walk steps removed at once; None when not asked),
    "package": whether an example package was
    there to rename, "unsure": files where the package's name is also a variable and its uses were
    left alone (each is said)}. Raises ValueError for a bad name and FileExistsError for a non-empty target
    without `force`."""
    why = check_name(name)
    if why:
        raise ValueError(why)
    if not os.path.isdir(source):
        raise FileNotFoundError("no template at %s" % source)
    target = os.path.abspath(target)
    if os.path.exists(target) and not os.path.isdir(target):
        raise FileExistsError("%s exists and is not a folder" % target)
    if os.path.isdir(target) and os.listdir(target) and not force:
        raise FileExistsError("%s is not empty (use --force to write into it)" % target)
    has_package = os.path.isdir(os.path.join(source, EXAMPLE))
    copied = renamed = 0
    unsure = []
    for rel in _files(source):
        parts = rel.split(os.sep)
        if parts[0] == EXAMPLE:
            parts[0] = name
        dest = os.path.join(target, *parts)
        folder = os.path.dirname(dest)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        src = os.path.join(source, rel)
        text = None
        kit_file = parts[0] == "tkkit" or parts[:2] == ["tests", "kit"]     # the kit never names the product
        if os.path.splitext(rel)[1].lower() in TEXT_SUFFIXES and not kit_file:
            try:
                with open(src, "r", encoding="utf-8", newline="") as fh:
                    text = fh.read()
            except (UnicodeDecodeError, OSError):
                text = None
        if text is None:
            shutil.copyfile(src, dest)
        else:
            is_python = rel.lower().endswith(".py")
            new = rename_in_text(text, name, title, python=is_python) if has_package else text
            if has_package and is_python and package_uses(text)[1]:
                unsure.append(os.sep.join(parts))
            renamed += 1 if new != text else 0
            with open(dest, "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
        copied += 1
    ignore = os.path.join(target, ".gitignore")
    if not os.path.isfile(ignore):
        with open(ignore, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("__pycache__/\n*.pyc\n.venv/\nreport/\nsample_data/\n.budget_history.json\n"
                     ".check.lock/\n")
        copied += 1
    marked = seal_example(target)
    if marked:
        say("sealed the %d file(s) of the example (tools/scaffold/example.seal.json): strip_example.py deletes "
            "only one nobody changed" % marked)
    stripped = None
    if strip:
        stripped = strip_example(target, say)
    sealed = seal_docs(target)
    if sealed:
        say("sealed the %d template document(s) of docs/ (docs/.seal.json): a stage gate knows an untouched one" % sealed)
    say("scaffolded %s: %d file(s), package %s%s" % (
        target, copied, name, "" if has_package else " (the template has no example package `%s` yet: "
        "nothing was renamed)" % EXAMPLE))
    for rel in unsure:
        say("  look at %s: `%s` is the imported package and a variable there; its uses were left "
            "as they are" % (rel, EXAMPLE))
    return {"files": copied, "renamed": renamed, "package": has_package, "unsure": unsure, "stripped": stripped}


NEXT = """
Next, in {target}:
  1. python checks/check.py --quick           must be green before anything is changed
  2. python -m {name}                          the example window ({title})
  3. python tools/synth/make_dataset.py --out sample_data --preset real --seed 1
     python tools/synth/verify.py sample_data
  4. python checks/stage.py --status          where the project is, stage by stage (stages 0 to 10, each with
                                              its template files and its exit gate: references/stages.md)
     write docs/requirements.md (stage 0), then build your own tab in {name}/ui/tabs/ ABOVE the marked
     example blocks of its __init__.py; add each state to tools/walk/steps.py as it is built; when the
     first tab stands: python tools/scaffold/strip_example.py --apply (the stage-5 gate wants the example
     gone, or kept with a reason in checks/config.json); or scaffold with --strip-example
  5. python checks/check.py                   then open report/index.html and look at every capture
When several people build it, each proves a part alone: python checks/data.py, compute.py,
charts.py, interface.py or test.py (that part's suites only; "no tests yet" passes).
"""


def main(argv=None):
    """The command line; returns the exit code."""
    p = argparse.ArgumentParser(prog="python scaffold.py",
                                description="Create a new tkinter project from the kit's template.")
    p.add_argument("target", help="the folder to create")
    p.add_argument("--name", required=True, help="the product's package name (lower case identifier)")
    p.add_argument("--title", default=None, help="the window title (default: the name, capitalised)")
    p.add_argument("--force", action="store_true", help="write into a folder that is not empty")
    p.add_argument("--strip-example", action="store_true",
                   help="also remove the example's tabs, jobs, tests and walk steps (a skeleton tab is left); "
                        "later: python tools/scaffold/strip_example.py --apply")
    p.add_argument("--source", default=TEMPLATE, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    title = a.title if a.title is not None else a.name.replace("_", " ").title()
    try:
        got = scaffold(a.target, a.name, title, a.force, a.source, strip=a.strip_example)
    except (ValueError, FileExistsError, FileNotFoundError) as e:
        print("scaffold: %s" % e)
        return 2
    text = NEXT.format(target=os.path.abspath(a.target), name=a.name, title=title)
    if not got["package"]:
        text = text.replace("the example window (%s)" % title,
                            "once the package %s/ exists: the template had no example to copy" % a.name)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
