"""What is loaded: the groups, the rows of a scope, a page of rows for the table.

One csv file is one group, named by its file (app/data/scan.py makes the names unique). A scope is
one group's name, or `ALL` for every group. A `Store` is built once by `load_folder` (on a worker
thread) and never changed afterwards: a new load makes a new store, so the window may read the old
one while the new one is still being read.

Columns are `array('d')` with NaN for a missing value; nothing here needs numpy or tkinter.
"""
import bisect
import itertools
import os
from array import array

from app.data import scan
from app.data.table import NAN, TARGET, read_table
from app.errors import UserError

ALL = "*"                   # the scope of every group
TEXT_COLUMNS = ("group", "key", "category")


class Rows(object):
    """The rows of a scope as the table widget reads them: `len(rows)`, `rows[i]` (one row as a
    tuple: group, key, category, target, then the features) and `column(j)` (a whole column, for
    sorting). A feature a group's file does not hold is missing in that group's rows."""

    def __init__(self, tables, features):
        self.tables = list(tables)
        self.features = list(features)
        self.names = list(TEXT_COLUMNS) + [TARGET] + self.features
        self._starts = []
        n = 0
        for t in self.tables:
            self._starts.append(n)
            n += t.n_rows
        self._n = n
        self._numeric = [[t.column(f) for f in [TARGET] + self.features] for t in self.tables]

    def __len__(self):
        return self._n

    def locate(self, i):
        """(index of the table, row in it) of row `i`."""
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError(i)
        k = bisect.bisect_right(self._starts, i) - 1
        return k, i - self._starts[k]

    def __getitem__(self, i):
        k, r = self.locate(i)
        t = self.tables[k]
        return (t.name, t.keys[r], t.category_names[t.category_codes[r]]) + tuple(
            NAN if col is None else col[r] for col in self._numeric[k])

    def page(self, start, count):
        """Rows `start` to `start + count` (fewer at the end) as a list of tuples."""
        stop = min(self._n, max(0, start) + max(0, count))
        return [self[i] for i in range(max(0, start), stop)]

    def column(self, j):
        """Column `j` whole: a list of texts, or an `array('d')` (the group's own array when the
        scope is one group: do not change it)."""
        name = self.names[j]
        if name == "group":
            return list(itertools.chain.from_iterable(itertools.repeat(t.name, t.n_rows) for t in self.tables))
        if name == "key":
            return list(itertools.chain.from_iterable(t.keys for t in self.tables))
        if name == "category":
            out = []
            for t in self.tables:
                names = t.category_names
                out.extend([names[c] for c in t.category_codes])
            return out
        return self.numbers(name)

    def numbers(self, name):
        """The values of feature `name` (or TARGET) over the scope, NaN where missing."""
        parts = []
        for t in self.tables:
            col = t.column(name)
            parts.append(col if col is not None else array("d", itertools.repeat(NAN, t.n_rows)))
        if len(parts) == 1:
            return parts[0]
        out = array("d")
        for p in parts:
            out.extend(p)
        return out

    def group_codes(self):
        """(code of each row's group as an array, the group names)."""
        out = array("i")
        for k, t in enumerate(self.tables):
            out.extend(itertools.repeat(k, t.n_rows))
        return out, [t.name for t in self.tables]

    def category_codes(self):
        """(code of each row's category as an array, the category names, sorted) over the scope."""
        names = sorted(set(n for t in self.tables for n in t.category_names))
        index = dict((n, i) for i, n in enumerate(names))
        out = array("i")
        for t in self.tables:
            local = [index[n] for n in t.category_names]
            out.extend(map(local.__getitem__, t.category_codes))
        return out, names


class Store(object):
    """Everything one load read.

    `folder`; `tables` (name -> Table, in the files' order); `refused` [(file, UserError)] for the
    files that are not tables; `features` (every feature name any group has, sorted).
    """

    def __init__(self, folder="", tables=(), refused=()):
        self.folder = folder
        self.tables = dict((t.name, t) for t in tables)
        self.order = [t.name for t in tables]
        self.refused = list(refused)
        self.features = sorted(set(f for t in tables for f in t.features))
        self._rows = {}

    def __len__(self):
        return len(self.order)

    def groups(self):
        """The names of the groups, in order."""
        return list(self.order)

    def scope_tables(self, scope=ALL):
        """The tables of a scope; an unknown group is an empty scope."""
        if scope in (ALL, None, ""):
            return [self.tables[n] for n in self.order]
        return [self.tables[scope]] if scope in self.tables else []

    def rows(self, scope=ALL):
        """The `Rows` of a scope (kept: asking twice costs nothing)."""
        key = ALL if scope in (ALL, None, "") else scope
        rows = self._rows.get(key)
        if rows is None:
            tables = self.scope_tables(key)
            features = self.features if key == ALL else sorted(set(f for t in tables for f in t.features))
            rows = self._rows[key] = Rows(tables, features)
        return rows

    def page(self, scope, start, count):
        """`count` rows of the scope from row `start`, as tuples in the order of `rows(scope).names`."""
        return self.rows(scope).page(start, count)

    def n_rows(self, scope=ALL):
        return sum(t.n_rows for t in self.scope_tables(scope))

    def missing(self, scope=ALL):
        """{feature or TARGET: how many rows of the scope have no value}; a feature a group does not
        hold is missing in all of that group's rows."""
        tables = self.scope_tables(scope)
        out = {}
        for name in [TARGET] + self.rows(scope).features:
            out[name] = sum(t.missing.get(name, t.n_rows) for t in tables)
        return out

    def longest(self):
        """The longest group name, key and category loaded (for a width that must hold them)."""
        tables = self.scope_tables(ALL)
        return {
            "group": max([""] + [t.name for t in tables], key=len),
            "key": max([""] + [max(t.keys[:1000] or [""], key=len) for t in tables], key=len),
            "category": max([""] + [n for t in tables for n in t.category_names], key=len),
        }


def load_folder(folder, check=None, progress=None):
    """Scan `folder` for csv files and read each into a `Store`.

    `check()` may raise to stop. `progress(fraction, what)` is called with `what` =
    ("scan", 0, files found so far, the folder being listed) while the folder is scanned (the
    fraction is None then), and ("read", files done, files in all, the group being read) after.
    A file that is refused does not stop the load: it is listed in `store.refused`. Raises
    `UserError` when the folder does not exist, holds no csv file, or holds no file that is a table.
    """
    paths = scan.find_csv(folder, check=check,
                          progress=None if progress is None else (
                              lambda n, where: progress(None, ("scan", 0, n, where))))
    if not paths:
        raise UserError("The folder %s holds no csv file" % os.path.basename(os.path.normpath(folder)),
                        "Choose the folder that holds the tables")
    names = scan.group_names(paths)
    tables, refused = [], []
    total = len(paths)
    for i, rel in enumerate(paths):
        name = names[rel]

        def step(fraction, rows, i=i, name=name):
            progress((i + fraction) / total, ("read", i, total, name))

        if progress is not None:
            progress(i / float(total), ("read", i, total, name))
        try:
            tables.append(read_table(os.path.join(folder, rel), name=name, check=check,
                                     progress=None if progress is None else step))
        except UserError as exc:
            refused.append((rel, exc))
    if not tables:
        first = refused[0][1]
        raise UserError("None of the %d csv files in the folder is a table this application reads "
                        "(the first: %s)" % (total, first.what), first.do)
    if progress is not None:
        progress(1.0, ("read", total, total, ""))
    return Store(folder, tables, refused)
