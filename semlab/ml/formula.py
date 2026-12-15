"""The formula of a model, to copy into other tools (contracts 2.6, decision D-26).

`FinalModel.coef` and `intercept` are in the features' own units, so a ridge model is the formula
`TEM = intercept + sum(coef_i * feature_i)`. With `digits=None` every number is written with the
shortest text that reads back to the same float (`repr`), so the pasted formula gives
`predict(model, df)` to 1e-9 on rows without a missing value (acceptance E19). `evaluate_formula`
reads every style back, without `eval`, for the tests and the "Check" button.

How a feature name is written, per style, so that any name stays valid and unambiguous:

- `text` and `standardised`: a name of ASCII letters, digits and `_` that does not start with a digit
  is written as it is; any other name is written between backticks, with a backtick written `` \\` ``
  , a backslash `\\\\` and a control character `\\xNN` inside (close to R's rule for names that are
  not syntactic).
  Example: `` `GLR FSW@L0 [nm]` ``.
- `excel`: a structured reference `[@[name]]` of a table whose headers are the feature names; inside
  it the characters `[`, `]`, `#` and `'` are preceded by `'` (Excel's escape for structured
  references). One line, no comment lines (a cell holds one formula).
- `python`: `df["name"]`, a Python string literal: `\\` and `"` are escaped, control characters are
  written `\\xNN`; any other character (non-ASCII too) is written as it is.
"""
import ast
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .errors import MlError

STYLES = ("text", "excel", "python", "standardised")
TERMS_PER_LINE = 4          # more terms than this: one term per line (text, python, standardised)

_BARE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


# ------------------------------------------------------------------------------------------- names

def _text_name(name: str) -> str:
    if _BARE.match(name):
        return name
    out = []
    for ch in name:
        if ch in "\\`":
            out.append("\\" + ch)
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\x%02x" % ord(ch))      # a line break inside a name stays on its line
        else:
            out.append(ch)
    return "`" + "".join(out) + "`"


def _excel_name(name: str) -> str:
    out = []
    for ch in name:
        if ch in "[]#'":
            out.append("'")
        out.append(ch)
    return "[@[" + "".join(out) + "]]"


def _python_name(name: str) -> str:
    out = []
    for ch in name:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\x%02x" % ord(ch))
        else:
            out.append(ch)
    return 'df["' + "".join(out) + '"]'


def _python_target(target: str) -> str:
    t = re.sub(r"\W", "_", str(target).lower())
    if not t or t[0].isdigit():
        t = "y_" + t
    return t


# ----------------------------------------------------------------------------------------- numbers

def _num(v: float, digits: Optional[int]) -> str:
    v = float(v)
    if not math.isfinite(v):
        raise MlError("The model holds a number that is not finite (%r); it has no formula." % v)
    if digits is None:
        return repr(v)
    return "%.*g" % (max(1, int(digits)), v)


def _signed(v: float, digits: Optional[int]) -> Tuple[str, str]:
    """('+' or '-', the absolute value as text): a negative number is written '- 0.0456', never '+ -0.0456'."""
    v = float(v)
    neg = v < 0 or (v == 0 and math.copysign(1.0, v) < 0)
    return ("-" if neg else "+"), _num(abs(v), digits)


# ------------------------------------------------------------------------------------------ public

def _check_linear(model: Any) -> None:
    kind = str(getattr(model, "kind", "ridge") or "ridge").lower()
    if kind not in ("ridge", "linear"):
        raise MlError("A %s model is not linear in its features, so it has no formula." % kind)
    n = len(model.features)
    if np.asarray(model.coef, dtype=float).size != n:
        raise MlError("The model holds %d coefficients for %d features; it has no formula."
                      % (np.asarray(model.coef).size, n))


def coefficient_table(model: Any) -> pd.DataFrame:
    """feature, coefficient (own units), coefficient_standardised, impute, train_min, train_max, in the
    model's order. train_min / train_max are NaN for a model stored before they were kept."""
    n = len(model.features)

    def col(values) -> np.ndarray:
        a = np.asarray(values if values is not None else [], dtype=float).ravel()
        return a if a.size == n else np.full(n, np.nan)
    return pd.DataFrame({
        "feature": [str(f) for f in model.features],
        "coefficient": col(model.coef),
        "coefficient_standardised": col(getattr(model, "coef_std", None)),
        "impute": col(getattr(model, "impute", None)),
        "train_min": col(getattr(model, "x_min", None)),
        "train_max": col(getattr(model, "x_max", None)),
    }, columns=["feature", "coefficient", "coefficient_standardised", "impute", "train_min", "train_max"])


def _notes(model: Any, style: str, digits: Optional[int], names: Dict[str, str],
           info: Dict[str, Any]) -> List[str]:
    """The comment lines: what a formula alone does not say."""
    out = []
    head = []
    if info.get("name"):
        head.append("model %s" % info["name"] + (" v%s" % info["version"] if info.get("version") is not None else ""))
    head.append("level %s" % str(getattr(model, "level", "STR") or "STR"))
    if info.get("scheme"):
        head.append("validated by %s" % info["scheme"])
    out.append("# " + ", ".join(head))
    ca = info.get("carearea")
    if ca is not None and str(ca) != "":
        out.append("# Valid for CAREAREA = %s only (a care area is one landing energy; never apply it to another)."
                   % ca)
    alpha = float(getattr(model, "alpha", float("nan")))
    by = info.get("alpha_by")
    out.append("# Ridge regression, alpha = %s%s." % (repr(alpha) if math.isfinite(alpha) else "unknown",
                                                     " (chosen by leaving out %s)" % by if by else ""))
    edge = str(getattr(model, "alpha_note", "") or "")
    if edge:
        # an end of the grid is where the search stopped, not necessarily where the error turned
        out.append("# " + edge)
    if info.get("rmse") is not None and math.isfinite(float(info["rmse"])):
        out.append("# Validation RMSE %.6g" % float(info["rmse"]) +
                   (", R2 %.4f" % float(info["r2"]) if info.get("r2") is not None
                    and math.isfinite(float(info["r2"])) else "") + ".")
    if info.get("main_feature"):
        mr = info.get("main_feature_rmse")
        out.append("# Main feature: %s%s." % (_text_name(names.get(str(info["main_feature"]), str(info["main_feature"]))),
                                             " (alone it validates at RMSE %.6g)" % float(mr)
                                             if mr is not None and math.isfinite(float(mr)) else ""))
    wafers = getattr(model, "train_wafers", None) or []
    dies = getattr(model, "train_dies", None) or []
    if wafers or dies:
        out.append("# Trained on %d wafer%s and %d die%s." % (len(wafers), "" if len(wafers) == 1 else "s",
                                                            len(dies), "" if len(dies) == 1 else "s"))
    else:
        out.append("# The wafers and dies it was trained on are not known (a model stored before they were kept).")
    tab = coefficient_table(model)
    if len(tab):
        out.append("# A missing value is replaced by the feature's median over the training rows; the formula "
                   "below does not do it:")
        for _, r in tab.iterrows():
            nm = _text_name(names.get(r["feature"], r["feature"]))   # a line break stays inside the note
            rng = ("trained on [%s, %s]" % (_num(r["train_min"], 6), _num(r["train_max"], 6))
                   if np.isfinite(r["train_min"]) and np.isfinite(r["train_max"]) else "training range not known")
            out.append("#   %s: missing -> %s; %s" % (nm, _num(r["impute"], digits) if np.isfinite(r["impute"])
                                                       else "unknown", rng))
    if digits is None:
        out.append("# Every number is written in full: on rows without a missing value this gives the model's "
                   "prediction to 1e-9.")
    else:
        out.append("# Numbers rounded to %d significant digits, for reading; use digits=None to apply it." % digits)
    if style in ("text", "standardised") and any(not _BARE.match(names.get(f, f)) for f in model.features):
        out.append("# Names that are not plain words are written between backticks (\\` for a backtick, "
                   "\\\\ for a backslash).")
    return out


def formula(model: Any, style: str = "text", digits: Optional[int] = None, target: str = "TEM",
            names: Optional[Dict[str, str]] = None, info: Optional[Dict[str, Any]] = None) -> str:
    """The model as a formula to copy (contracts 2.6). `style` is one of STYLES; `digits=None` writes
    every number in full (the formula is the model), `digits=6` is for reading. `names` maps a model
    feature to the name it should have in the formula (the csv's source name). `info` adds what the
    model itself does not hold to the comment lines: name, version, carearea, scheme, alpha_by, rmse, r2
    (ModelRegistry.formula fills it). Raises MlError for a model that is not linear."""
    style = str(style).lower()
    if style == "standardized":
        style = "standardised"
    if style not in STYLES:
        raise MlError("Unknown formula style %r (use %s)." % (style, ", ".join(STYLES)))
    _check_linear(model)
    names = {str(k): str(v) for k, v in (names or {}).items()}
    info = dict(info or {})
    feats = [str(f) for f in model.features]
    shown = [names.get(f, f) for f in feats]
    coef = np.asarray(model.coef, dtype=float)
    terms = []      # (sign, text of the term without its sign)
    if style == "standardised":
        mean = np.asarray(getattr(model, "x_mean", []), dtype=float).ravel()
        scale = np.asarray(getattr(model, "x_scale", []), dtype=float).ravel()
        if mean.size != len(feats) or scale.size != len(feats) or not np.all(scale > 0):
            raise MlError("The model does not hold the means and scales of its features; it has no "
                          "standardised formula.")
        b = coef * scale                     # the coefficient on (x - mean) / scale
        b0 = float(model.intercept) + float(np.sum(coef * mean))
        lead = _num(b0, digits)
        for name, bi, m, s in zip(shown, b, mean, scale):
            sg, val = _signed(bi, digits)
            msg, mval = _signed(-m, digits)  # (x - m) written as (x + |m|) when m < 0
            terms.append((sg, "%s * (%s %s %s) / %s" % (val, _text_name(name), msg, mval, _num(s, digits))))
    else:
        lead = _num(model.intercept, digits)
        ref = {"text": _text_name, "excel": _excel_name, "python": _python_name}[style]
        star = "*" if style == "excel" else " * "
        for name, c in zip(shown, coef):
            sg, val = _signed(c, digits)
            terms.append((sg, val + star + ref(name)))

    if style == "excel":
        return "=" + lead + "".join(" %s %s" % t for t in terms)

    if style == "python":
        lhs = _python_target(target) + " = "
    else:
        lhs = _text_name(str(target)) + " = "
    if len(terms) > TERMS_PER_LINE:
        pad = " " * 4
        body = lead + "".join("\n%s%s %s" % (pad, s, t) for s, t in terms)
        expr = ("(" + body + "\n)") if style == "python" else body
    else:
        expr = lead + "".join(" %s %s" % t for t in terms)
    return "\n".join(_notes(model, style, digits, names, info) + [lhs + expr])


# ------------------------------------------------------------------------------------- read back

class _Tokens:
    """Tokens of a formula in any style: ('num', float), ('ref', name), ('op', char), ('id', word)."""

    def __init__(self, text: str) -> None:
        self.toks = []      # type: List[Tuple[str, Any]]
        i, n = 0, len(text)
        num = re.compile(r"(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")
        ident = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
        pystr = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'")
        while i < n:
            ch = text[i]
            if ch in " \t\r\n":
                i += 1
            elif ch in "+-*/()=":
                self.toks.append(("op", ch))
                i += 1
            elif ch.isdigit() or (ch == "." and i + 1 < n and text[i + 1].isdigit()):
                m = num.match(text, i)
                self.toks.append(("num", float(m.group(0))))
                i = m.end()
            elif ch == "`":
                j, out = i + 1, []
                while j < n and text[j] != "`":
                    if text[j] == "\\" and j + 1 < n:
                        hx = text[j + 2:j + 4]
                        if text[j + 1] == "x" and len(hx) == 2 and all(c in "0123456789abcdefABCDEF" for c in hx):
                            out.append(chr(int(hx, 16)))
                            j += 4
                            continue
                        j += 1
                    out.append(text[j])
                    j += 1
                if j >= n:
                    raise MlError("A name opened with ` is not closed.")
                self.toks.append(("ref", "".join(out)))
                i = j + 1
            elif text.startswith("[@[", i):
                j, out = i + 3, []
                while True:
                    if j >= n:
                        raise MlError("A structured reference [@[ ... ]] is not closed.")
                    if text[j] == "'" and j + 1 < n:
                        out.append(text[j + 1])
                        j += 2
                    elif text[j] == "]":
                        if not text.startswith("]]", j):
                            raise MlError("A structured reference must end with ]].")
                        j += 2
                        break
                    else:
                        out.append(text[j])
                        j += 1
                self.toks.append(("ref", "".join(out)))
                i = j
            elif text.startswith("[@", i):
                j = text.find("]", i + 2)
                if j < 0:
                    raise MlError("A structured reference [@ ... ] is not closed.")
                self.toks.append(("ref", text[i + 2:j]))
                i = j + 1
            elif text.startswith("df[", i):
                m = pystr.match(text, i + 3)
                if m is None or not text.startswith("]", m.end()):
                    raise MlError("df[ must hold one quoted name and ].")
                self.toks.append(("ref", ast.literal_eval(m.group(0))))
                i = m.end() + 1
            else:
                m = ident.match(text, i)
                if m is None:
                    raise MlError("The formula holds %r at position %d, which it cannot read." % (ch, i))
                self.toks.append(("id", m.group(0)))
                i = m.end()
        self.pos = 0

    def peek(self) -> Optional[Tuple[str, Any]]:
        return self.toks[self.pos] if self.pos < len(self.toks) else None

    def take(self) -> Tuple[str, Any]:
        t = self.peek()
        if t is None:
            raise MlError("The formula ends too early.")
        self.pos += 1
        return t


def _column(df: pd.DataFrame, name: str, cache: Dict[str, np.ndarray]) -> np.ndarray:
    if name not in cache:
        if name not in df.columns:
            raise MlError("The table has no column %r, which the formula uses." % name)
        v = np.array(pd.to_numeric(df[name], errors="coerce").astype("float64"), dtype=np.float64)
        v[~np.isfinite(v)] = np.nan
        cache[name] = v
    return cache[name]


def _parse_sum(t: _Tokens, df, cache):
    v = _parse_product(t, df, cache)
    while t.peek() in (("op", "+"), ("op", "-")):
        op = t.take()[1]
        w = _parse_product(t, df, cache)
        v = v + w if op == "+" else v - w
    return v


def _parse_product(t: _Tokens, df, cache):
    v = _parse_unary(t, df, cache)
    while t.peek() in (("op", "*"), ("op", "/")):
        op = t.take()[1]
        w = _parse_unary(t, df, cache)
        v = v * w if op == "*" else v / w
    return v


def _parse_unary(t: _Tokens, df, cache):
    tok = t.take()
    if tok == ("op", "-"):
        return -_parse_unary(t, df, cache)
    if tok == ("op", "+"):
        return _parse_unary(t, df, cache)
    if tok == ("op", "("):
        v = _parse_sum(t, df, cache)
        if t.take() != ("op", ")"):
            raise MlError("A bracket ( is not closed.")
        return v
    if tok[0] == "num":
        return tok[1]
    if tok[0] in ("ref", "id"):
        return _column(df, tok[1], cache)
    raise MlError("The formula holds %r where a number or a name belongs." % (tok[1],))


def evaluate_formula(text: str, df: pd.DataFrame) -> np.ndarray:
    """The values of a formula written by `formula` (any style) on the rows of df, computed by
    reading it, not by eval: comment lines (#) are skipped, then `TARGET =` (or Excel's leading `=`),
    then + - * / and brackets over numbers and column references. A missing value gives NaN."""
    body = str(text).strip()
    if body.startswith("="):            # Excel: one formula, no comment lines
        t = _Tokens(body[1:])
    else:
        lines = [ln for ln in body.splitlines() if not ln.lstrip().startswith("#")]
        body = "\n".join(lines).strip()
        if not body:
            raise MlError("The formula is empty.")
        t = _Tokens(body)
        if len(t.toks) >= 2 and t.toks[0][0] in ("id", "ref") and t.toks[1] == ("op", "="):
            t.pos = 2
    if any(tok == ("op", "=") for tok in t.toks[t.pos:]):
        raise MlError("The formula holds more than one '='.")
    cache = {}  # type: Dict[str, np.ndarray]
    v = _parse_sum(t, df, cache)
    if t.peek() is not None:
        raise MlError("The formula holds %r after its end." % (t.peek()[1],))
    out = np.asarray(v, dtype=float)
    if out.ndim == 0:
        out = np.full(len(df), float(out))
    return out
