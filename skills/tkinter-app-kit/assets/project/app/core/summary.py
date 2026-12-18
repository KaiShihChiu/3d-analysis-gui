"""Per feature: how many values, how many missing, the mean and the spread.

The spread is the sample standard deviation and needs two values: with fewer it is None, and the
mean of no value is None too. Nothing is divided by zero and nothing is NaN in the result: a text
built from it says "no value" instead of printing one.
"""
from app.errors import need_numpy


def as_array(values):
    """A float64 numpy array of an `array('d')`, a list or an array; a view, not a copy, where the
    values allow it."""
    np = need_numpy()
    if isinstance(values, np.ndarray):
        return values.astype(np.float64, copy=False)
    if getattr(values, "typecode", "") == "d":
        return np.frombuffer(values, dtype=np.float64) if len(values) else np.zeros(0)
    return np.asarray(values, dtype=np.float64)


def summarise_values(values):
    """{"count", "missing", "mean", "spread", "low", "high"} of one column (floats, NaN for a
    missing value)."""
    np = need_numpy()
    a = as_array(values)
    present = a[np.isfinite(a)]
    n = int(present.size)
    out = {"count": n, "missing": int(a.size) - n, "mean": None, "spread": None, "low": None, "high": None}
    if n >= 1:
        out["mean"] = float(present.mean())
        out["low"] = float(present.min())
        out["high"] = float(present.max())
    if n >= 2:
        out["spread"] = float(present.std(ddof=1))
    return out


def summarise(columns, check=None):
    """{name: summary} for `columns` ({name: values}); `check()` is called between two columns and
    may raise to stop."""
    out = {}
    for name, values in columns.items():
        if check is not None:
            check()
        out[name] = summarise_values(values)
    return out
