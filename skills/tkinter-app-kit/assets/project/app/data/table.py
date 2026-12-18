"""Read one csv, whatever its form.

The files of one kind of table never agree on their form: comma or semicolon, the header in mixed
case with blanks, columns in another order, columns nobody asked for, a byte order mark, CRLF line
ends, the missing value written three ways. `read_table` takes them all and gives one `Table`:

- the key of each row, its category, the target and every feature column as `array('d')`, a
  missing value as NaN;
- what it met on the way, as facts and not as sentences (cells that are text, repeated keys, rows
  with the wrong number of fields, features without a value): app/ui/words.py turns them into text.

A file that is not a table of this kind is refused with a `UserError` that says what is wrong and
what to do. Nothing here needs numpy or tkinter. The file is read in slices of `CHUNK_ROWS` rows:
each slice is a few short C calls, so a reader on a worker thread never keeps the interpreter from
the window for long, and can be stopped (`check`) between two slices.
"""
import csv
import itertools
import math
import os
import re
from array import array
from operator import itemgetter

from app.errors import UserError

MISSING = -999.0            # the sentinel, however it is written: -999, -999.0, -999.00
NAN = float("nan")
CHUNK_ROWS = 512
PROGRESS_EVERY = 4          # slices between two progress calls
DELIMITERS = (",", ";", "\t", "|")
LISTED = 20                 # row numbers kept per finding; the count is always whole

KEY, GROUP, CATEGORY, TARGET = "key", "group", "category", "target"
ROLES = {
    "entityid": KEY, "entity": KEY, "id": KEY, "key": KEY,
    "group": GROUP, "groupname": GROUP,
    "category": CATEGORY, "kind": CATEGORY,
    "target": TARGET, "measuredtarget": TARGET,
}
_FEATURE = re.compile(r"^(?:f|feature)0*(\d{1,4})(?:unit)?$")
_PLAIN = re.compile(r"[^a-z0-9]+")


def plain(text):
    """A header as it is compared: lower case, letters and digits only."""
    return _PLAIN.sub("", str(text).lower())


def role_of(header):
    """What a column is, by its header: KEY, GROUP, CATEGORY, TARGET, a feature name ("f07") or
    None for a column this application does not read."""
    p = plain(header)
    if p in ROLES:
        return ROLES[p]
    m = _FEATURE.match(p)
    if m:
        return "f%02d" % int(m.group(1))
    return None


def sniff_delimiter(line):
    """The delimiter of a header line: the candidate that occurs most (a comma when none does)."""
    best, most = ",", 0
    for d in DELIMITERS:
        n = line.count(d)
        if n > most:
            best, most = d, n
    return best


class Table(object):
    """One file as read.

    `name`, `path`; `n_rows` rows kept of `rows_read` rows in the file; `keys` (texts);
    `category_codes` (array of indices into `category_names`); `group_values` (the distinct texts
    of the group column); `features` (names in order) with `columns[name]` and `target`, each an
    `array('d')` of `n_rows` values with NaN for a missing one; `missing[name]` counts them
    (`missing["target"]` too); `header[name]` is the column's header as written and
    `extra_columns` the headers that were not read.

    Findings: `text_cells[name]` is (count, first row numbers) of cells that held text where a
    number belongs (read as missing); `duplicates` {key: times it occurs} for keys that repeat (the
    first row of each is kept, `duplicate_rows` rows are left out); `short_rows` and `long_rows`
    are (count, first row numbers) of rows with too few and too many fields (left out);
    `no_values` names the features without a single value. Row numbers count the data rows from 0.
    """

    def __init__(self, name, path):
        self.name = name
        self.path = path
        self.delimiter = ","
        self.n_rows = 0
        self.rows_read = 0
        self.keys = []
        self.category_names = []
        self.category_codes = array("i")
        self.group_values = []
        self.features = []
        self.columns = {}
        self.target = array("d")
        self.missing = {}
        self.header = {}
        self.extra_columns = []
        self.text_cells = {}
        self.duplicates = {}
        self.duplicate_rows = 0
        self.short_rows = (0, [])
        self.long_rows = (0, [])
        self.no_values = []

    def column(self, name):
        """The values of `name` (a feature or TARGET), or None when the file has no such column."""
        if name == TARGET:
            return self.target
        return self.columns.get(name)

    def findings(self):
        """True when reading met anything worth a line of notice."""
        return bool(self.text_cells or self.duplicates or self.short_rows[0] or self.long_rows[0]
                    or self.no_values)

    def line_of(self, row):
        """The line of the file that holds data row `row` (the header is line 1), for a message."""
        return int(row) + 2


class _Finding(object):
    """A count and the first `LISTED` row numbers."""

    def __init__(self):
        self.count = 0
        self.rows = []

    def add(self, row):
        self.count += 1
        if len(self.rows) < LISTED:
            self.rows.append(row)

    def pair(self):
        return (self.count, list(self.rows))


def _numbers(cells, rows, texts):
    """The slow way through one column slice that did not parse at once: (values, missing count).
    An empty cell, the sentinel and a number that is not finite are missing; anything else that is
    not a number is text: missing too, and its row number goes to `texts`."""
    out = array("d")
    append = out.append
    n_missing = 0
    for k, cell in enumerate(cells):
        try:
            v = float(cell)
        except ValueError:
            if cell.strip():
                texts.add(rows[k])
            v = NAN
        if v == MISSING or v != v or v in (math.inf, -math.inf):
            n_missing += 1
            v = NAN
        append(v)
    return out, n_missing


def _column(cells, rows, texts):
    """One column slice as (array('d'), missing count)."""
    try:
        values = array("d", map(float, cells))
    except ValueError:
        return _numbers(cells, rows, texts)
    total = sum(values)
    if total != total or total in (math.inf, -math.inf):
        return _numbers(cells, rows, texts)         # "nan" or "inf" written in a cell
    n_missing = values.count(MISSING)
    if n_missing:
        values = array("d", [NAN if v == MISSING else v for v in values])
    return values, n_missing


def _refuse_header(name, header):
    shown = ", ".join(h.strip() for h in header[:6] if h.strip())
    if len(header) > 6:
        shown += ", ..."
    raise UserError("%s is not a table this application reads: its header (%s) has no key column "
                    "or no feature column" % (name, shown or "empty"),
                    "Choose files whose header names an entity, the features f01, f02, ... and a target")


def read_table(path, name=None, check=None, progress=None):
    """Read the csv at `path` into a `Table`.

    `check()` is called between slices and may raise to stop the read; `progress(fraction, rows)`
    is called now and then with the share of the file read and the rows so far. Raises `UserError`
    for a file that is empty, has a header and no row, or is not a table of this kind.
    """
    name = name or os.path.splitext(os.path.basename(path))[0]
    try:
        size = os.path.getsize(path)
        fh = open(path, "r", encoding="utf-8-sig", errors="replace", newline="")
    except OSError as exc:
        raise UserError("%s could not be opened (%s)" % (name, exc.strerror or exc),
                        "Check that the file still exists and is not open in another program")
    with fh:
        first = fh.readline()
        while first and not first.strip():
            first = fh.readline()
        if not first:
            raise UserError("%s is empty: it has no header and no row" % name,
                            "Remove the file or export the table again")
        table = Table(name, path)
        table.delimiter = sniff_delimiter(first)
        try:
            header = next(csv.reader([first], delimiter=table.delimiter))
        except (csv.Error, StopIteration):
            header = []
        roles = {}
        for j, h in enumerate(header):
            role = role_of(h)
            if role is None:
                if h.strip():
                    table.extra_columns.append(h.strip())
            elif role not in roles:                 # the first column of a role is the one read
                roles[role] = j
                table.header[role] = h
        features = sorted(r for r in roles if r not in (KEY, GROUP, CATEGORY, TARGET))
        if KEY not in roles or not features:
            _refuse_header(name, header)
        table.features = features
        _read_rows(fh, size, table, roles, len(header), check, progress)
    if table.rows_read == 0:
        raise UserError("%s has a header and no row" % name,
                        "Remove the file or export the table again with its rows")
    if table.n_rows == 0:
        raise UserError("%s has no row that can be read: every row has the wrong number of fields" % name,
                        "Open the file and check its delimiter and its quotes")
    table.no_values = [f for f in features if table.missing[f] >= table.n_rows]
    return table


def _read_rows(fh, size, table, roles, n_fields, check, progress):
    key_j = roles[KEY]
    cat_j = roles.get(CATEGORY)
    group_j = roles.get(GROUP)
    numeric = [(f, roles[f], array("d")) for f in table.features]
    if TARGET in roles:
        numeric.append((TARGET, roles[TARGET], table.target))
    missing = dict((f, 0) for f, _, _ in numeric)
    missing.setdefault(TARGET, 0)
    texts = dict((f, _Finding()) for f, _, _ in numeric)
    short, long_ = _Finding(), _Finding()
    seen, repeats = set(), {}
    cat_code, groups = {}, {}
    keys = table.keys
    get_key = itemgetter(key_j)
    strip = str.strip
    reader = csv.reader(fh, delimiter=table.delimiter)
    base = 0                                        # data rows read before this slice
    turn = 0
    widths_ok = {n_fields}
    while True:
        if check is not None:
            check()
        try:
            rows = list(itertools.islice(reader, CHUNK_ROWS))
        except csv.Error as exc:
            raise UserError("%s could not be read as a table near line %d (%s)"
                            % (table.name, base + 2, exc),
                            "Open the file and check its quotes, or export the table again")
        if not rows:
            break
        if [] in rows:
            rows = [r for r in rows if r]           # a blank line is not a row
            if not rows:
                continue
        n_read = len(rows)
        ids = range(base, base + n_read)
        if set(map(len, rows)) != widths_ok:
            kept, kept_ids = [], []
            for k, r in enumerate(rows):
                if len(r) < n_fields:
                    short.add(base + k)
                elif len(r) > n_fields:
                    long_.add(base + k)
                else:
                    kept.append(r)
                    kept_ids.append(base + k)
            rows, ids = kept, kept_ids
        base += n_read
        if rows:
            slice_keys = list(map(strip, map(get_key, rows)))
            new = set(slice_keys)
            if len(new) != len(slice_keys) or not new.isdisjoint(seen):
                kept, kept_ids, kept_keys = [], [], []
                for k, key in enumerate(slice_keys):
                    if key and key in seen:
                        repeats[key] = repeats.get(key, 1) + 1
                        table.duplicate_rows += 1
                        continue
                    seen.add(key)
                    kept.append(rows[k])
                    kept_ids.append(ids[k])
                    kept_keys.append(key)
                rows, ids, slice_keys = kept, kept_ids, kept_keys
            else:
                seen |= new
        if rows:
            cols = list(zip(*rows))
            keys.extend(slice_keys)
            for f, j, values in numeric:
                part, n_missing = _column(cols[j], ids, texts[f])
                values.extend(part)
                missing[f] += n_missing
            if cat_j is not None:
                cells = cols[cat_j]
                try:
                    table.category_codes.extend(map(cat_code.__getitem__, cells))
                except KeyError:
                    del table.category_codes[len(keys) - len(rows):]
                    for cell in cells:
                        code = cat_code.get(cell)
                        if code is None:
                            text = cell.strip()
                            code = cat_code.get(text)
                            if code is None:
                                code = len(table.category_names)
                                table.category_names.append(text)
                                cat_code[text] = code
                            cat_code[cell] = code
                        table.category_codes.append(code)
            if group_j is not None:
                for cell in set(cols[group_j]):
                    groups.setdefault(cell.strip(), None)
        turn += 1
        if progress is not None and turn % PROGRESS_EVERY == 0:
            done = fh.buffer.tell() / float(size) if size else 1.0
            progress(min(1.0, done), len(keys))
    table.rows_read = base
    table.n_rows = len(keys)
    for f, _, values in numeric:
        if f != TARGET:
            table.columns[f] = values
    if TARGET not in roles:
        table.target.extend(itertools.repeat(NAN, table.n_rows))
        missing[TARGET] = table.n_rows
    if cat_j is None:
        table.category_names = [""]
        table.category_codes.extend(itertools.repeat(0, table.n_rows))
    table.group_values = sorted(g for g in groups if g)
    table.missing = missing
    table.text_cells = dict((f, t.pair()) for f, t in texts.items() if t.count)
    table.duplicates = repeats
    table.short_rows = short.pair()
    table.long_rows = long_.pair()
