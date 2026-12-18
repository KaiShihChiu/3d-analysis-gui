"""Find the csv files of a folder, however deep they lie.

The walk is plain Python over `os.scandir`, one folder per step, so a caller on a worker thread can
stop it between two folders (`check`) and say how far it is (`progress`).
"""
import os

from app.errors import UserError

SUFFIXES = (".csv",)


def find_csv(folder, progress=None, check=None):
    """The csv files under `folder`, as paths relative to it with forward slashes, sorted.

    `check()` is called once per folder and may raise to stop the walk; `progress(n, text)` is
    called with the number of files found so far. A folder that cannot be listed is passed over (a
    scan of a whole tree does not fail on one locked folder). Raises `UserError` when `folder` is
    not a folder.
    """
    if not folder or not os.path.isdir(folder):
        raise UserError("The folder %s does not exist" % (folder or "(none)"),
                        "Choose a folder that holds csv files")
    found = []
    pending = [""]
    while pending:
        if check is not None:
            check()
        rel = pending.pop()
        try:
            entries = sorted(os.scandir(os.path.join(folder, rel) if rel else folder), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            path = "%s/%s" % (rel, entry.name) if rel else entry.name
            try:
                if entry.is_dir():
                    pending.append(path)
                elif entry.name.lower().endswith(SUFFIXES) and entry.is_file():
                    found.append(path)
            except OSError:
                continue
        if progress is not None:
            progress(len(found), path_text(rel))
    found.sort()
    return found


def path_text(rel):
    """How a folder inside the scanned one is named in a progress text."""
    return rel or "."


def group_names(paths):
    """{relative path: a short name}, unique: the file's stem, with as many of its folders in front
    as it takes to tell two files of the same stem apart."""
    parts = dict((p, os.path.splitext(p)[0].split("/")) for p in paths)
    depth = dict((p, 1) for p in paths)
    while True:
        names = dict((p, "/".join(parts[p][-depth[p]:])) for p in paths)
        seen = {}
        for p, name in names.items():
            seen.setdefault(name, []).append(p)
        clash = [p for same in seen.values() if len(same) > 1 for p in same if depth[p] < len(parts[p])]
        if not clash:
            return names
        for p in clash:
            depth[p] += 1
