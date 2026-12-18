# tkkit-example: file
"""The worst data the window must stand, made in memory: the longest names and the most rows.

A layout is proved on data that tries to break it. This job builds a store whose group names, keys
and categories are far longer than any column, with more features than fit a window and as many
rows as asked, and a target that follows three of the features so that a fit of it means something.
It reads no file and writes none.
"""
import random
from array import array

from app.data.store import Store
from app.data.table import NAN, TARGET, Table
from app.ui import words
from app.ui.jobs import wait_released

GROUP_NAME = "group %02d of the longest batch name anybody has typed into a file name so far"
KEY = "ENTITY-%07d-measured-twice-and-renamed-afterwards"
CATEGORIES = ("category A, the usual one", "category B, a much longer name than the column was made for",
              "category C")
FEATURES = 30
GROUPS = 3
WEIGHTS = {"f01": 1.5, "f02": -2.0, "f03": 0.5}
SLICE = 2000


def _column(n, seed, mean, spread, missing):
    """`n` values around `mean`, a share `missing` of them NaN: with numpy when it is there (one
    call), else slice by slice."""
    try:
        import numpy as np
    except ImportError:
        rng = random.Random(seed)
        return array("d", [NAN if rng.random() < missing else rng.gauss(mean, spread) for _ in range(n)])
    rng = np.random.RandomState(seed)
    values = rng.normal(mean, spread, n)
    values[rng.random_sample(n) < missing] = NAN
    out = array("d")
    out.frombytes(values.tobytes())
    return out


def make_hostile(ctx, rows=120000, hold=None):
    """A Store of GROUPS groups with `rows` rows in all and FEATURES features."""
    ctx.progress(None, words.PREPARING)
    wait_released(ctx, hold)
    features = ["f%02d" % (k + 1) for k in range(FEATURES)]
    per_group = max(1, int(rows) // GROUPS)
    tables = []
    for g in range(GROUPS):
        ctx.check()
        n = per_group if g else max(1, int(rows) - per_group * (GROUPS - 1))
        t = Table(GROUP_NAME % (g + 1), "")
        t.features = list(features)
        t.rows_read = t.n_rows = n
        t.category_names = list(CATEGORIES)
        first = g * 1000000
        for start in range(0, n, SLICE):
            ctx.check()
            t.keys.extend(KEY % (first + i) for i in range(start, min(n, start + SLICE)))
            t.category_codes.extend((i * 7 + g) % len(CATEGORIES) for i in range(start, min(n, start + SLICE)))
        for k, f in enumerate(features):
            ctx.check()
            sparse = 0.7 if (k == 4 + g) else 0.03
            t.columns[f] = _column(n, 1000 * g + k, 10.0 + k, 1.0 + 0.2 * k, sparse)
            t.missing[f] = _count_nan(t.columns[f])
            ctx.progress((g + (k + 1.0) / len(features)) / GROUPS, words.reading(g, GROUPS, t.name))
        noise = _column(n, 5000 + g, 0.0, 0.5, 0.35)
        target = array("d")
        cols = [(w, t.columns[f]) for f, w in sorted(WEIGHTS.items())]
        for start in range(0, n, SLICE):
            ctx.check()
            stop = min(n, start + SLICE)
            target.extend(3.0 + g + noise[i] + sum(w * c[i] for w, c in cols) for i in range(start, stop))
        t.target = target
        t.missing[TARGET] = _count_nan(target)
        t.header = dict((f, f) for f in features)
        t.group_values = [t.name]
        tables.append(t)
    return Store("", tables, [])


def _count_nan(values):
    try:
        import numpy as np
    except ImportError:
        return sum(1 for v in values if v != v)
    return int(np.count_nonzero(np.isnan(np.frombuffer(values, dtype=np.float64)))) if len(values) else 0
