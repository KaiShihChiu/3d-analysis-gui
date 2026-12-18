"""Something made with one set of settings and used with another is wrong without any error: a
model fitted with smoothing 0.5 and applied with 0.55, a cache written for one threshold and read
for another. A fingerprint makes "the same settings" a fact that can be compared, stored beside the
result, and explained when it fails.

    from tkkit.core import fingerprint
    made = {"smoothing": 0.5, "window": (3, 3), "channels": ["r", "g"]}
    key = fingerprint.digest(made)                          # '4f1c...': store it with the result
    fingerprint.digest({"channels": ["r", "g"], "window": [3, 3], "smoothing": 0.50}) == key   # True
    fingerprint.differences(made, used, there="when it was made", here="now")
    # ['smoothing is 0.5 when it was made and 0.55 now',
    #  'channels has 2 items when it was made and 3 now']

The canonical form: keys sorted; tuples and sets as lists (a set sorted); numbers rounded to `digits`
significant digits (default 6) so that 0.5 and 0.50, and 0.1 + 0.2 and 0.3, are one, and a float
that is a whole number is an int (2.0 is 2); NaN and infinities have names; numpy scalars and arrays
are read through `item()` / `tolist()`. A value it cannot canonicalise (an object, a function) is a
TypeError that names its place: a fingerprint that quietly used `repr` would differ between runs.
Pure Python, standard library only.
"""
import hashlib
import json
import math

DIGITS = 6
SHOW = 40


def _number(x, digits):
    if math.isnan(x):
        return "nan"
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    r = float("%.*g" % (digits, x))
    if r == 0:
        return 0
    return int(r) if r.is_integer() else r


def canonical(value, digits=DIGITS, _where="settings"):
    """The canonical form of a nested mapping: plain dicts (sorted keys, text keys), lists, text,
    bool, None, int and float, and nothing else."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return _number(value, digits)
    if isinstance(value, dict):
        out = {}
        for k in sorted(value, key=lambda k: str(k)):
            if str(k) in out:
                raise TypeError("%s: two keys are both written %r" % (_where, str(k)))
            out[str(k)] = canonical(value[k], digits, "%s.%s" % (_where, k))
        return out
    if isinstance(value, (list, tuple)):
        return [canonical(v, digits, "%s[%d]" % (_where, i)) for i, v in enumerate(value)]
    if isinstance(value, (set, frozenset)):
        items = [canonical(v, digits, _where + "{}") for v in value]
        return sorted(items, key=lambda v: json.dumps(v, sort_keys=True))
    for name in ("tolist", "item"):                               # numpy arrays and scalars
        fn = getattr(value, name, None)
        if callable(fn):
            return canonical(fn(), digits, _where)
    raise TypeError("%s: a %s cannot be fingerprinted (use numbers, text, lists and mappings)"
                    % (_where, type(value).__name__))


def canonical_text(value, digits=DIGITS):
    """The canonical form as one line of JSON (ASCII, sorted, no blanks)."""
    return json.dumps(canonical(value, digits), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value, digits=DIGITS, length=16):
    """A hex digest (SHA-256, the first `length` characters) of the canonical form."""
    return hashlib.sha256(canonical_text(value, digits).encode("ascii")).hexdigest()[:length]


def same(a, b, digits=DIGITS):
    return canonical_text(a, digits) == canonical_text(b, digits)


def _show(v):
    text = repr(v) if isinstance(v, str) else json.dumps(v, sort_keys=True, ensure_ascii=False)
    return text if len(text) <= SHOW else text[:SHOW - 3] + "..."


def _walk(a, b, path, there, here, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            sub = "%s.%s" % (path, k) if path else k
            if k not in b:
                out.append("%s is %s %s and missing %s" % (sub, _show(a[k]), there, here))
            elif k not in a:
                out.append("%s is %s %s and missing %s" % (sub, _show(b[k]), here, there))
            else:
                _walk(a[k], b[k], sub, there, here, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append("%s has %d item%s %s and %d %s" % (path or "the settings", len(a),
                                                          "" if len(a) == 1 else "s", there, len(b), here))
        for i, (x, y) in enumerate(zip(a, b)):
            _walk(x, y, "%s[%d]" % (path, i), there, here, out)
    elif a != b or type(a) is not type(b):
        out.append("%s is %s %s and %s %s" % (path or "the settings", _show(a), there, _show(b), here))


def differences(a, b, there="there", here="here", digits=DIGITS):
    """Sentences, one per differing field, saying what each side holds: `a` is what was there (when
    the thing was made), `b` what is here (now). A field is named by its path (`window[1]`,
    `fit.smoothing`). An empty list means the two fingerprints are equal."""
    out = []
    _walk(canonical(a, digits), canonical(b, digits), "", there, here, out)
    return out
