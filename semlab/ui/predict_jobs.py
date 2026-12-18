"""The thread jobs of the Predict page (ui.md 8 "Predict", decisions D-12, D-25, D-28).

A trained model is applied to SEM data of the project: the wafers it was trained on and the ones it
never saw. Nothing here imports tkinter; semlab.data / semlab.ml / numpy / pandas are imported inside the
functions (tests/ui/test_layering.py).

One csv at a time (W3-ui-predict-per-csv; contracts 1.6 "prediction goes one csv at a time", 1.8): on a
collection, `predict_job` reads each member, builds its prediction table, predicts and makes its
inference output, keeps that output in a file of the page's keep folder and lets it go before the next
member. What the stack decides on the whole members (the feature list, the care area's features, the
wafer rules, the location groups and so the alignments) comes from `semlab.ui.members.plan_collection`
first. The result is small: per wafer, per die (the map), the TEM rows (the score), and one summary per
csv; one csv's rows are read back on demand (`member_rows_job`), and `save_output_job` writes the kept
outputs file by file.

When a member alone would group its features otherwise than the stack does (a feature measured with
another group in one csv only, D-35), the member's table cannot be built on its own with the stack's
groups; then the whole collection is predicted at once as before (`whole` in the result says so).
"""
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

DIE_KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
OUTSIDE_AMBER = 0.05             # a wafer with more feature values outside the trained range is amber
SEEN_WORDS = {"train": "training die", "wafer": "other die of a training wafer", "new": "unseen wafer",
              "unknown": "not known (the model does not know its training dies)"}
KEEP_PREFIX = "semlab-kept-predictions-"     # its own prefix: tests make "semlab-predict-*" folders
KEEP_STALE_S = 12 * 3600         # a keep folder left by a closed program is removed after this


class Refused(Exception):
    """The model cannot be applied to this target; `fix` names the tab that fixes it ('alignment') or ''."""

    def __init__(self, text: str, fix: str = "", csv: Any = "", recipe: str = "") -> None:
        Exception.__init__(self, text)
        self.text = text
        self.fix = fix
        self.csv = csv          # fix 'names': the csv the Names dialog previews; fix 'recipe': the dataset ids
        self.recipe = recipe    # fix 'recipe': the recipe the model's image features were made under ('' for none)


def closest_names(missing: Sequence[str], have: Sequence[str], n: int = 3) -> List[Tuple[str, List[str]]]:
    """For each feature a model needs and a csv lacks, the csv's names closest to it (ui.md 3: the
    message offers Names... with them). Case and separators are not counted."""
    import difflib

    def key(s: str) -> str:
        return "".join(ch for ch in str(s).upper() if ch.isalnum())
    by_key = {}
    for h in have:
        by_key.setdefault(key(h), []).append(str(h))
    out = []
    for m in missing:
        got = []
        km = key(m)
        for k in by_key:                 # a prefix or a suffix around the name: the likeliest
            if km and km in k and k != km:
                got += by_key[k]
        if not got:
            for k in difflib.get_close_matches(km, list(by_key), n=n, cutoff=0.6):
                got += [h for h in by_key[k] if h not in got]
        out.append((str(m), got[:n]))
    return out


def missing_words(name: str, missing: Sequence[str], have: Sequence[str]) -> str:
    """The refusal of a csv that lacks model features, with its closest names and what to do."""
    near = closest_names(missing, have)
    text = "%s lacks the model's feature%s %s: the model cannot be applied to it." % (
        name, "s" if len(missing) > 1 else "", ", ".join(missing))
    hits = ["%s for %s" % (" or ".join(c), m) for m, c in near if c]
    if hits:
        text += " Its closest names: %s. If they are the same features, give the project their names in " \
                "Names..., then predict again." % "; ".join(hits[:4] + (["..."] if len(hits) > 4 else []))
    return text


class _Whole(Exception):
    """A member alone groups its features otherwise than the stack: predict the collection at once."""


def model_info(ctx: Any, store: Any, exp_id: int) -> Dict[str, Any]:
    """What the Predict page needs of an experiment: the model, its level and care area, the TEM dataset
    it was trained against, the wafers and dies it was trained on."""
    rec = store.get(int(exp_id))
    data = dict(rec.data or {})
    tem = data.get("tem_dataset") or {}
    model = dict(rec.model or {})
    sem = data.get("sem_collection") or data.get("sem_dataset") or {}
    # ui.md 7: a model with image features needs its set's values at the sites it predicts
    im = data.get("image_feature_set") if isinstance(data.get("image_feature_set"), dict) else None
    img_frame = None
    # contracts 1.7: only an image set's IMG_ names need the saved set; IMG_DX / IMG_DY and the features at the
    # positions ride in the csv's own load (`image_feature_kind`)
    from semlab.data import image_feature_kind
    if im and any(image_feature_kind(f) == "image_set" for f in model.get("features") or []):
        try:
            img_frame = store.load_image_features(int(im["id"]))
        except Exception:  # noqa: BLE001 - the set was deleted: predict_job refuses, naming it
            img_frame = None
    return {"image_set": im, "image_features": img_frame,
            "exp_id": int(rec.id), "name": str(rec.name), "level": str(model.get("level") or rec.level or "STR"),
            "model": model, "carearea": data.get("carearea"), "tem_id": tem.get("id"),
            "die_features": str(data.get("die_features") or "all"), "trained_on": str(sem.get("name", "")),
            "features": list(model.get("features") or []), "scheme": str(rec.scheme),
            "rmse": float((rec.metrics or {}).get("rmse", float("nan"))),
            "train_wafers": [tuple(w) for w in model.get("train_wafers") or []],
            "n_train_dies": len(model.get("train_dies") or []),
            "wafer_by": data.get("wafer_by"),     # D-41, D-45: None for a record made before W5
            "where": data.get("where")}           # D-44: the rows it was trained on (D-48: compared with the target's)


def wafer_rule_note(info: Dict[str, Any], target_by: str, target_name: str) -> str:
    """A model's training wafers are named by the rule its training frame used (the experiment's data["wafer_by"];
    a record before W5: lot + wafer id). Where the target names its wafers by the other rule, no wafer can be
    told trained: say so, instead of showing every wafer as unseen."""
    model_by = str(info.get("wafer_by") or "ids")
    if model_by == str(target_by or "ids") or not info.get("train_wafers"):
        return ""
    words = {"dataset": "each csv", "ids": "lot + wafer id"}
    return ("The model was trained where a wafer is %s; %s names its wafers by %s, so no wafer here is matched to "
            "a training wafer and \"unseen\" below means only that." % (
                words.get(model_by, model_by), target_name, words.get(str(target_by), str(target_by))))


def _rmse(y: Any, p: Any) -> float:
    import numpy as np
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    ok = np.isfinite(y) & np.isfinite(p)
    return float(np.sqrt(np.mean((y[ok] - p[ok]) ** 2))) if ok.any() else float("nan")


def score_parts(frame: Any) -> List[Dict[str, Any]]:
    """RMSE against TEM split by SEEN (contracts 2.2: a score is validation only where SEEN is not
    'train'): one dict per kind present, {seen, rmse, n_dies, n_rows}. `frame` has LOTID, WAFERID,
    XINDEX, YINDEX, TEM, TEM_PRED, SEEN."""
    import numpy as np
    out = []
    if not len(frame):
        return out
    has = np.isfinite(frame["TEM"].to_numpy(dtype=float)) & np.isfinite(frame["TEM_PRED"].to_numpy(dtype=float))
    f = frame.loc[has]
    for kind in ("new", "wafer", "train", "unknown"):
        part = f.loc[f["SEEN"].astype(str).to_numpy() == kind]
        if not len(part):
            continue
        out.append({"seen": kind, "rmse": _rmse(part["TEM"], part["TEM_PRED"]), "n_rows": int(len(part)),
                    "n_dies": int(len(part[DIE_KEYS].drop_duplicates()))})
    return out


SCORE_WORDS = {"new": "unseen wafers with TEM", "wafer": "other dies of the training wafers",
               "train": "training dies", "unknown": "dies with TEM"}


def score_line(parts: Sequence[Dict[str, Any]], level: str) -> str:
    """ "unseen wafers with TEM: RMSE 0.44 (2 dies); training dies: RMSE 0.31 (not validation)" (ui.md 8)."""
    if not parts:
        return "No die of this target has TEM: nothing to score against (the predictions stand alone)."
    bits = []
    for p in parts:
        unit = "%d die%s" % (p["n_dies"], "" if p["n_dies"] == 1 else "s")
        if level == "STR":
            unit += ", %d structures" % p["n_rows"]
        b = "%s: RMSE %.3g (%s)" % (SCORE_WORDS.get(p["seen"], p["seen"]), p["rmse"], unit)
        if p["seen"] == "train":
            b += " (not validation)"
        bits.append(b)
    return "; ".join(bits)


def model_notes(notes: List[str], used: List[str], offered: List[str]) -> List[str]:
    """The notes that concern the model: a note naming features of the csv of which none is the model's
    ("EDGE_RGH_L1, EDGE_LWR_L1 (G2, 2 features) are not measured at the TEM positions" for a model of
    GLR_* features) is left out (W3-ui-tabs-f); group keys read as the owner reads them."""
    from semlab.ui.tabs.model_jobs import readable_keys
    used_set = set(used)
    others = set(offered) - used_set
    out = []
    for n in notes:
        s = str(n)
        words = set(re.findall(r"[A-Za-z0-9_]+", s))
        if not (words & used_set) and (words & others):
            continue
        out.append(readable_keys(s))
    return out


def _seen_text(kind: str, n_trained: int, n_dies: int) -> str:
    if kind == "trained":
        return "trained (%d of %d dies)" % (n_trained, n_dies)
    return str(kind)


def frame_columns(frame: Any) -> List[Any]:
    """The columns of the output as arrays a VirtualTable reads row by row without strings made in
    advance: text as object arrays, numbers (and Int64 with gaps) as float64 with NaN."""
    import numpy as np
    import pandas as pd
    cols = []
    for c in frame.columns:
        s = frame[c]
        if pd.api.types.is_numeric_dtype(s.dtype) and not pd.api.types.is_bool_dtype(s.dtype):
            cols.append(pd.to_numeric(s, errors="coerce").to_numpy(dtype=np.float64, na_value=np.nan))
        else:
            cols.append(s.astype(object).where(s.notna(), "").to_numpy(dtype=object))
    return cols


# ------------------------------------------------------------------------------------ the keep folder

def new_keep_dir() -> str:
    """A folder for one page's kept outputs (one file per csv), in the system's temp folder. Folders of
    this kind older than KEEP_STALE_S (a program that closed without removing its own) go first."""
    import shutil
    import tempfile
    import time
    base = tempfile.gettempdir()
    try:
        for n in os.listdir(base):
            p = os.path.join(base, n)
            if n.startswith(KEEP_PREFIX) and os.path.isdir(p) and time.time() - os.path.getmtime(p) > KEEP_STALE_S:
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass
    return tempfile.mkdtemp(prefix=KEEP_PREFIX)


def drop_keep(path: Optional[str]) -> None:
    import shutil
    if path and os.path.basename(os.path.normpath(path)).startswith(("run-", KEEP_PREFIX)):
        shutil.rmtree(path, ignore_errors=True)


def _keep_frame(frame: Any, path: str) -> None:
    """The output of one csv, kept whole for the page and for Save output (pickle: exact types, fast)."""
    import pickle
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        pickle.dump({"frame": frame, "attrs": dict(frame.attrs)}, fh, protocol=4)
    os.replace(tmp, path)


def read_kept(path: str) -> Any:
    import pickle
    with open(path, "rb") as fh:
        d = pickle.load(fh)
    f = d["frame"]
    f.attrs.update(d.get("attrs") or {})
    return f


# ------------------------------------------------------------------------------------ the words merged

_HOLE = re.compile(r"^(\S+) has no value at ")
_SITE = re.compile(r"^(.*) \((G\d+), (\d+) features?\) (?:is|are) (a site-level value: each row has its site's value\."
                   r"|not measured at the TEM positions: each row has the (.+) of its site\.)$")
_NO_ALIGN = re.compile(r"^(\d+) wafer\(s\) have no alignment for (\S+) and give no rows: (.*)\.$")
_TEM_NO_SEM = re.compile(r"^\d+ TEM die\(s\) have no SEM row; they have no rows here\.$")
_FEW_TEM = re.compile(r"^\d+ dies? with TEM \(on \d+ wafers?\): a DIE-level model has ")
_OUTSIDE = re.compile(r"^\d+ % of the feature values lie outside the range the model was trained on")
_FAR = re.compile(r"^Wafers? with more than \d+ % of the values outside the training range: ")
_OTHER_CA = re.compile(r"^(\d+) row\(s\) of other care areas are not in the output \(care area (.*), decision D-27\)\.$")
_GNAME = re.compile(r"\bG\d+\b")


def _feature_list(feats: Sequence[str]) -> str:
    f = list(feats)
    return ", ".join(f[:3]) + (" ..." if len(f) > 3 else "")


def _site_words(feats: Sequence[str], name: str, site: bool, how: str) -> str:
    """semlab.data.dataset._site_words for a group of the stack (its features and name)."""
    n = len(feats)
    if site:
        return ("%s (%s, %d feature%s) %s a site-level value: each row has its site's value."
                % (_feature_list(feats), name, n, "" if n == 1 else "s", "is" if n == 1 else "are"))
    return ("%s (%s, %d feature%s) %s not measured at the TEM positions: each row has the %s of its site."
            % (_feature_list(feats), name, n, "" if n == 1 else "s", "is" if n == 1 else "are", how))


def _add(seq: List[str], items: Sequence[str]) -> None:
    for w in items:
        if w not in seq:
            seq.append(w)


class _Acc(object):
    """What the members' predictions add up to; every frame in it is small (dies, TEM rows)."""

    def __init__(self, model: Any, level: str, multi: bool) -> None:
        import numpy as np
        self.model = model
        self.level = level
        self.multi = multi                     # a collection of several csv (the notes name the csv)
        self.holes = []                        # (group index, member index, feature place, text)
        self.table_w = []                      # type: List[str]
        self.no_align = {}                     # anchor name -> [count, wafer labels]
        self.no_align_at = None                # type: Optional[int]
        self.rep_w = []                        # type: List[str]
        self.out_w = []                        # type: List[str]
        self.other_ca = [0, None, None]        # rows, care area text, place in out_w
        self.sem_dies = set()                  # the dies of every member (for "TEM dies without SEM row")
        self.tem_dies = set()                  # the dies with TEM in the prediction rows
        feats = list(model.features)
        self.feats = feats
        lo = np.asarray(getattr(model, "x_min", np.zeros(0)), dtype=float)
        hi = np.asarray(getattr(model, "x_max", np.zeros(0)), dtype=float)
        self.has_range = lo.size == len(feats) and hi.size == len(feats)
        self.lo, self.hi = lo, hi
        self.ok = {f: 0 for f in feats}
        self.out = {f: 0 for f in feats}
        self.where = {}                        # (lot, wafer) -> dict
        self.kept_where = {}                   # type: Dict[str, List[str]]   D-48: the target's Rows condition
        self.n_imputed = 0
        self.dies = []                         # per-die frames (the map)
        self.scores = []                       # TEM rows (the score)
        self.files = []                        # one summary per csv
        self.by_source = {}                    # csv -> its output columns
        self.added = []                        # type: List[str]
        self.columns = []                      # type: List[str]
        self.n_rows = 0
        self.img = [0, 0, 0, None]             # rows refused, their sites, rows offered, set name
        self.image = None                      # semlab.ml.check_prediction's answer (D-58); None: no image feature at the positions

    # the numbers of predict_report, counted so that they add up over the members
    def count_outside(self, frame: Any) -> Tuple[Any, Any]:
        import numpy as np
        import pandas as pd
        n = len(frame)
        row_out = np.zeros(n, dtype=np.int64)
        row_ok = np.zeros(n, dtype=np.int64)
        for k, f in enumerate(self.feats):
            if f not in frame.columns:
                continue
            v = pd.to_numeric(frame[f], errors="coerce").to_numpy(dtype=np.float64, na_value=np.nan)
            ok = ~np.isnan(v)
            if self.has_range:
                o = ok & ((v < self.lo[k]) | (v > self.hi[k]))
                self.ok[f] += int(ok.sum())
                self.out[f] += int(o.sum())
                row_out += o
                row_ok += ok
        return row_out, row_ok

    def add_where(self, rep: Dict[str, Any], frame: Any, row_out: Any, row_ok: Any) -> None:
        import numpy as np
        import pandas as pd
        self.n_imputed += int(rep.get("n_imputed", 0))
        if not len(frame):
            return
        wk = pd.Series(frame["LOTID"].astype(str).to_numpy(), dtype=object) + "|" + \
            pd.Series(frame["WAFERID"].astype(str).to_numpy(), dtype=object)
        codes, uniq = pd.factorize(wk, sort=False)
        o = np.bincount(codes, weights=row_out, minlength=len(uniq))
        k = np.bincount(codes, weights=row_ok, minlength=len(uniq))
        by = {str(u): (float(o[i]), float(k[i])) for i, u in enumerate(uniq)}
        for r in rep["where"].itertuples(index=False):
            key = (str(r.LOTID), str(r.WAFERID))
            oo, kk = by.get("%s|%s" % key, (0.0, 0.0))
            w = self.where.get(key)
            if w is None:
                self.where[key] = {"kind": str(r.kind), "n_dies": int(r.n_dies), "n_rows": int(r.n_rows),
                                   "n_dies_trained": int(r.n_dies_trained), "out": oo, "ok": kk}
            else:                              # a wafer split over two csv (contracts 1.8)
                w["n_dies"] += int(r.n_dies)
                w["n_rows"] += int(r.n_rows)
                w["out"] += oo
                w["ok"] += kk

    def outside_of(self, w: Dict[str, Any]) -> float:
        if not self.has_range or w["ok"] <= 0:
            return float("nan")
        return w["out"] / w["ok"]

    def overall(self) -> Tuple[float, Dict[str, float]]:
        n_out = sum(self.out.values())
        n_all = sum(self.ok.values())
        per = {f: (self.out[f] / float(self.ok[f]) if self.ok[f] else float("nan")) if self.has_range
               else float("nan") for f in self.feats}
        return (float(n_out) / float(n_all) if n_all else float("nan")), per

    def report_words(self) -> List[str]:
        """predict_report's warnings over every member: the share outside the training range and the
        wafers far outside are counted on all the rows (semlab.ml.validate.predict_report's sentences)."""
        import numpy as np
        from semlab.ml.validate import OUTSIDE_WARN_SHARE
        out = [w for w in self.rep_w if not _OUTSIDE.match(w) and not _FAR.match(w)]
        overall, per = self.overall()
        if np.isfinite(overall) and overall > OUTSIDE_WARN_SHARE:
            worst = sorted(((s, f) for f, s in per.items() if np.isfinite(s) and s > 0), reverse=True)[:3]
            text = ("%.0f %% of the feature values lie outside the range the model was trained on (most: %s); "
                    "its predictions there are extrapolations."
                    % (100.0 * overall, ", ".join("%s %.0f %%" % (f, 100.0 * s) for s, f in worst)))
            at = sum(1 for w in out if w.startswith("The table lacks the model's feature"))
            out.insert(at, text)
        rows = self.where_rows()
        far = [r for r in rows if np.isfinite(r["outside"]) and r["outside"] > OUTSIDE_WARN_SHARE]
        if 0 < len(far) < len(rows):
            out.append("Wafer%s with more than %.0f %% of the values outside the training range: %s."
                       % ("s" if len(far) > 1 else "", 100.0 * OUTSIDE_WARN_SHARE,
                          ", ".join("%s|%s (%.0f %%)" % (r["wafer"][0], r["wafer"][1], 100.0 * r["outside"])
                                    for r in far[:8]) + (", ..." if len(far) > 8 else "")))
        return out

    def where_rows(self) -> List[Dict[str, Any]]:
        """The wafers in the order of the stack's table (sorted by lot and wafer)."""
        return [dict(self.where[k], wafer=k, outside=self.outside_of(self.where[k])) for k in sorted(self.where)]

    def table_words(self, tem: Any) -> List[str]:
        """The prediction tables' notes over every member: the counts of the TEM dies without a SEM row
        and of the dies with TEM are those of the whole collection."""
        holes = [t for _g, _m, _j, t in sorted(self.holes, key=lambda h: (h[0], h[1], h[2]))]
        out = list(holes)
        _add(out, self.table_w)
        if self.no_align:
            bits = []
            for name, (n, labels) in self.no_align.items():
                lab = sorted(labels, key=lambda s: tuple(s.split("/", 1)))[:10]
                bits.append("%d wafer(s) have no alignment for %s and give no rows: %s." % (n, name, ", ".join(lab)))
            at = min(self.no_align_at or 0, len(out))
            out[at:at] = bits
        if tem is not None and len(tem):
            import numpy as np
            t = tem.loc[np.isfinite(np.asarray(tem["TEM"], dtype=float))]
            tdies = set(zip(t["LOTID"].astype(str), t["WAFERID"].astype(str), t["XINDEX"].astype(int),
                            t["YINDEX"].astype(int)))
            n_out = len(tdies - self.sem_dies)
            if n_out:
                out.append("%d TEM die(s) have no SEM row; they have no rows here." % n_out)
            nd = len(self.tem_dies)
            nw = len({(a, b) for a, b, _x, _y in self.tem_dies})
            from semlab.data.dataset import FEW_TEM_DIES
            if nd < FEW_TEM_DIES:
                out.append("%d die%s with TEM (on %d wafer%s): a DIE-level model has %d point%s and leave-one-die-out "
                           "%d fold%s; under 3 dies a model cannot be validated, and under about 8 its scores mean "
                           "little." % (nd, "" if nd == 1 else "s", nw, "" if nw == 1 else "s", nd,
                                        "" if nd == 1 else "s", nd, "" if nd == 1 else "s"))
        return out

    def output_words(self) -> List[str]:
        out = list(self.out_w)
        if self.other_ca[0]:
            text = ("%d row(s) of other care areas are not in the output (care area %s, decision D-27)."
                    % (self.other_ca[0], self.other_ca[1]))
            out.insert(min(self.other_ca[2] or 0, len(out)), text)
        return out


def _member_keys(base: Any, frame: Any, aligns: Dict[str, Any], overrides: Dict[Any, Any]
                 ) -> Tuple[Dict[str, Any], Dict[Any, Any], Dict[str, str], Dict[str, Any]]:
    """The stack's alignments under the member's own group keys, and the member's group names in the
    stack's names. Raises _Whole when the member alone groups its features otherwise, or would take
    another group as its anchor (the stack's first aligned group)."""
    from semlab.data import location_groups
    mg = location_groups(frame, list(base.features))
    by_key = {g.key: g for g in base.groups}
    kmap, nmap, gmap = {}, {}, {}
    for g in mg:
        owners = {base.group_of[f].key for f in g.features if f in base.group_of}
        if len(owners) != 1:
            raise _Whole("%s groups %s together alone, which the collection keeps apart"
                         % (getattr(base, "name", ""), ", ".join(g.features[:4])))
        pk = owners.pop()
        kmap[pk] = g.key
        nmap[g.name] = by_key[pk].name
        gmap[g.key] = g
    a_m = {kmap[k]: s for k, s in aligns.items() if k in kmap}
    ov_m = {w: {kmap[k]: s for k, s in d.items() if k in kmap} for w, d in overrides.items()}
    plan_aligned = [g.key for g in base.groups if g.key in aligns or any(g.key in d for d in overrides.values())]
    mine = [g.key for g in mg if g.key in a_m or any(g.key in d for d in ov_m.values())]
    inv = {v: k for k, v in kmap.items()}
    if plan_aligned and (not mine or inv[mine[0]] != plan_aligned[0]):
        raise _Whole("the csv alone has another anchor group")
    return a_m, ov_m, nmap, gmap


def _rename_groups(text: str, nmap: Dict[str, str]) -> str:
    if not nmap:
        return text
    return _GNAME.sub(lambda m: nmap.get(m.group(0), m.group(0)), text)


def _member(ctx: Any, acc: _Acc, info: Dict[str, Any], model: Any, base: Any, table: Any, frame: Any,
            aligns: Dict[str, Any], overrides: Dict[Any, Any], tem: Any, img: Tuple[Any, List[str], str],
            names: Tuple[Dict[str, str], Dict[str, Any]], k_member: int, keep: str, span: Tuple[float, float]
            ) -> None:
    """Predict one csv (or the whole stack, `_predict_whole`) and add what it gives to `acc`; its output
    is kept in `keep`, one file per csv."""
    import numpy as np
    import pandas as pd
    from semlab.data import DataError, build_die_table, build_predict_table, inference_output
    from semlab.ml import predict, predict_report
    nmap, gmap = names
    level = acc.level
    a, b = span
    site_img, img_feats, set_name = img
    try:
        # E-334 (contract 1.6, W3-data-predict-time): a member's own groups, which _member_keys already made
        # with location_groups(frame, base.features), are not made again; a csv or the whole stack has none
        # here (gmap empty) and the builder makes them as before
        tbl = build_predict_table(frame, list(base.features), aligns, overrides, positions="all", tem=tem,
                                  groups=list(gmap.values()) or None)
    except DataError as exc:
        raise Refused("%s: %s" % (base.name, exc), fix="alignment" if "align" in str(exc).lower() else "")
    ctx.check()
    pdf = tbl.df
    if acc.image is not None and acc.image.left_out:
        # D-58: the dies the per-site gate left without image features are not predicted (their values are not the model's)
        from semlab.ml import rows_to_predict
        want = rows_to_predict(acc.image, [_short(table, base)] * len(pdf), pdf["SITE"].to_numpy())
        if not bool(want.all()):
            pdf = pdf.loc[want].reset_index(drop=True)
    for w in (tbl.report or {}).get("warnings") or []:
        w = str(w)
        m = _HOLE.match(w)
        if m:
            # D-35 notes: in the stack's order (group, csv, feature) and naming the csv as the stack does
            f = m.group(1)
            if nmap:
                g = base.group_of.get(f)
                gi = base.groups.index(g) if g in base.groups else len(base.groups)
                j = g.features.index(f) if g is not None and f in g.features else 0
                if acc.multi and " in " not in w.split(" has no value at ", 1)[0]:
                    w = "%s in %s has no value at %s" % (f, _short(table, base), w.split(" has no value at ", 1)[1])
                acc.holes.append((gi, k_member, j, w))
            else:
                acc.holes.append((0, 0, len(acc.holes), w))
            continue
        if nmap and acc.multi and "is not on this csv's grid" in w:
            # an alignment one csv's own grid cannot place (its group is left empty there) names the csv;
            # a note true of every csv ("read on this csv's grid as they are") stays one note
            w = "%s: %s" % (_short(table, base), w)
        if _TEM_NO_SEM.match(w) or _FEW_TEM.match(w):
            continue
        m = _NO_ALIGN.match(w)
        if m:
            name = nmap.get(m.group(2), m.group(2))
            e = acc.no_align.setdefault(name, [0, []])
            e[0] += int(m.group(1))
            e[1] += [s for s in m.group(3).split(", ") if s]
            if acc.no_align_at is None:
                acc.no_align_at = len(acc.table_w)
            continue
        m = _SITE.match(w)
        if m and m.group(2) in nmap:
            # the stack's group: its name and every feature it has (a csv may lack some of them)
            g = next((x for x in base.groups if x.name == nmap[m.group(2)]), None)
            if g is not None:
                site = m.group(4).startswith("a site-level")
                _add(acc.table_w, [_site_words(g.features, g.name, site, m.group(5) or "")])
                continue
        _add(acc.table_w, [_rename_groups(w, nmap)])
    keys = pdf[DIE_KEYS].drop_duplicates()
    fd = frame[DIE_KEYS].drop_duplicates()
    acc.sem_dies.update(zip(fd["LOTID"].astype(str), fd["WAFERID"].astype(str),
                            pd.to_numeric(fd["XINDEX"]).astype(np.int64).tolist(),
                            pd.to_numeric(fd["YINDEX"]).astype(np.int64).tolist()))
    if site_img is not None:
        from semlab.data import join_site_features
        j = join_site_features(pdf, site_img[["LOTID", "WAFERID", "SITE"] + list(img_feats)])
        no = j[list(img_feats)].isna().any(axis=1).to_numpy()
        n_no = int(no.sum())
        acc.img[0] += n_no
        acc.img[1] += int(j.loc[no, ["LOTID", "WAFERID", "SITE"]].drop_duplicates().shape[0]) if n_no else 0
        acc.img[2] += int(len(j))
        acc.img[3] = set_name
        pdf = j.loc[~no].reset_index(drop=True) if n_no else j
    ctx.progress(a + 0.2 * (b - a), "Predicting %s" % _short(table, base))
    pdf = pdf.assign(TEM_PRED=predict(model, pdf))
    die_pred = None
    if level == "DIE":
        die = build_die_table(frame, list(base.features), tem, die_features=info.get("die_features") or "all",
                              alignments=aligns, wafer_alignments=overrides)
        ddf = die.df.assign(TEM_PRED=predict(model, die.df))
        rep = predict_report(model, ddf, level="DIE")
        ddf = ddf.assign(SEEN=rep["seen"])
        die_pred = ddf[DIE_KEYS + ["TEM_PRED"]]
        seen_rows = predict_report(model, pdf, level="STR")["seen"]
        score_frame = ddf
        row_out, row_ok = acc.count_outside(ddf)
        acc.add_where(rep, ddf, row_out, row_ok)
    else:
        rep = predict_report(model, pdf, level="STR")
        seen_rows = rep["seen"]
        score_frame = None
        row_out, row_ok = acc.count_outside(pdf)
        acc.add_where(rep, pdf, row_out, row_ok)
    pdf["SEEN"] = seen_rows
    _add(acc.rep_w, [str(w) for w in rep["warnings"]])
    if score_frame is None:
        score_frame = pdf.loc[pd.to_numeric(pdf["ORD"]).to_numpy() >= 0]
    ctx.check()
    if die_pred is not None:
        dies = score_frame[DIE_KEYS + ["TEM_PRED", "TEM", "SEEN"]].rename(columns={"TEM_PRED": "pred", "TEM": "tem"})
    else:
        s = pdf.loc[pd.to_numeric(pdf["ORD"]).to_numpy() >= 0]
        if not len(s):
            s = pdf
        dies = s.groupby(DIE_KEYS, as_index=False, observed=True, sort=False).agg(
            pred=("TEM_PRED", "mean"), tem=("TEM", "mean"), SEEN=("SEEN", "first"))
    # W7 (the Radius chart): each die's radius on the wafer, read here where the csv is loaded anyway, one value
    # per die whatever the number of rows
    dies = dies.assign(radius=die_radius_of(frame, base.area, dies))
    sf = score_frame
    ok = np.isfinite(sf["TEM"].to_numpy(dtype=float)) & np.isfinite(sf["TEM_PRED"].to_numpy(dtype=float)) \
        if len(sf) else np.zeros(0, dtype=bool)
    score_rows = sf.loc[ok, DIE_KEYS + ["TEM", "TEM_PRED", "SEEN"]].reset_index(drop=True)
    has_tem = pdf.loc[np.isfinite(pdf["TEM"].to_numpy(dtype=float)), DIE_KEYS].drop_duplicates()
    acc.tem_dies.update((str(x), str(y), int(c), int(d)) for x, y, c, d in has_tem.itertuples(index=False))
    ctx.progress(a + 0.35 * (b - a), "The inference output of %s: reading the csv again" % _short(table, base))
    # D-48 (W6-data-where-tidy): under a condition inference_output writes the kept rows only; a csv that lacks a
    # column the condition names is written whole, with a note, as before
    where = dict(acc.kept_where or {})
    lacks = [c for c in where if c not in table.df.columns]
    if lacks:
        _add(acc.out_w, ["The output holds every row of the care area: %s"
                         % ("where names %s, which the rows do not have." % ", ".join(lacks))])
        where = {}
    try:
        out = inference_output(table, pdf, die_predicted=die_pred, tem=tem, alignments=aligns,
                               wafer_alignments=overrides,
                               extra={"MODEL": info.get("model_label") or "%s (#%d)" % (info["name"], int(info["exp_id"])),
                                      "LEVEL": level},
                               cancel=ctx.cancelled, carearea=base.area,
                               progress=lambda f, m="": ctx.progress(a + (0.35 + 0.55 * (f or 0.0)) * (b - a),
                                                                     m or "The inference output"),
                               # E-334: what the prediction table read of `frame` (its local coordinates,
                               # groups, grids); read only when table.df is that frame (a member), else unused
                               predict_table=tbl, where=where or None)
    except DataError as exc:
        raise Refused("The inference output of %s cannot be made: %s" % (base.name, exc))
    ctx.check()
    for w in out.attrs.get("warnings") or []:
        m = _OTHER_CA.match(str(w))
        if m:
            acc.other_ca[0] += int(m.group(1))
            acc.other_ca[1] = m.group(2)
            if acc.other_ca[2] is None:
                acc.other_ca[2] = len(acc.out_w)
            continue
        _add(acc.out_w, [str(w)])
    added = set(_appended()) | {"MODEL", "LEVEL"}
    if not acc.columns:
        acc.columns = [str(c) for c in out.columns]
        acc.added = [str(c) for c in out.columns if str(c) in added]
    # one file per csv, with its summary (a whole stack is split by its SOURCE column)
    src = out["SOURCE"].astype(str).to_numpy() if "SOURCE" in out.columns else np.full(len(out), _short(table, base))
    die_src = None
    if "SOURCE" in frame.columns and frame["SOURCE"].nunique() > 1:
        ds = frame[DIE_KEYS + ["SOURCE"]].drop_duplicates(DIE_KEYS)
        die_src = {(str(x), str(y), int(c), int(d)): str(s) for x, y, c, d, s in ds.itertuples(index=False)}
    by_source = out.attrs.get("columns_by_source") or {}
    names_in = list(pd.unique(src))
    for name in names_in:
        sel = src == name
        part = out.loc[sel].reset_index(drop=True) if len(names_in) > 1 else out
        part.attrs = {"columns_by_source": {name: list(by_source.get(name) or out.columns)},
                      "warnings": list(out.attrs.get("warnings") or []), "carearea": out.attrs.get("carearea")}
        cols = list(by_source.get(name) or out.columns)
        acc.by_source[name] = cols
        path = os.path.join(keep, "%03d.pkl" % len(acc.files))

        def mine(fr: Any) -> Any:
            if die_src is None or not len(fr):
                return np.ones(len(fr), dtype=bool)
            return np.array([die_src.get((str(x), str(y), int(c), int(d))) == name
                             for x, y, c, d in fr[DIE_KEYS].itertuples(index=False)], dtype=bool)
        d_mine = dies.loc[mine(dies)]
        s_mine = score_rows.loc[mine(score_rows)]
        k_mine = keys.loc[mine(keys)]
        t_mine = has_tem.loc[mine(has_tem)]
        tp = pd.to_numeric(part["TEM_PRED"], errors="coerce").to_numpy(dtype=float, na_value=np.nan) \
            if "TEM_PRED" in part.columns else np.zeros(0)
        fin = tp[np.isfinite(tp)]
        acc.files.append({
            "name": str(name), "path": path, "rows": int(len(part)), "dies": int(len(k_mine)),
            "tem_dies": int(len(t_mine)), "lo": float(fin.min()) if fin.size else float("nan"),
            "hi": float(fin.max()) if fin.size else float("nan"),
            "rmse": _rmse(s_mine["TEM"], s_mine["TEM_PRED"]) if len(s_mine) else float("nan"),
            "rmse_dies": int(len(s_mine[DIE_KEYS].drop_duplicates())) if len(s_mine) else 0,
            "unseen_rows": int((part["SEEN"].astype(str).to_numpy() == "new").sum()) if "SEEN" in part.columns else 0,
            "tem_rows": int((part["HAS_TEM"].fillna(0).to_numpy(dtype=np.int64) == 1).sum())
            if "HAS_TEM" in part.columns else 0,
            # the csv's wafers: a wafer without a prediction is listed on the Wafers page with the reason; named
            # as the SEM data at hand names them (the frame's, D-41, D-45), not by the output's own cells (D-28)
            "wafers": _frame_wafers(frame, name if len(names_in) > 1 else None),
            "columns": cols})
        _keep_frame(part, path)
        acc.n_rows += int(len(part))
    acc.dies.append(dies[DIE_KEYS + ["pred", "tem", "SEEN", "radius"]].reset_index(drop=True))
    acc.scores.append(score_rows)


def die_radius_of(frame: Any, area: Any, dies: Any) -> Any:
    """The radius on the wafer of each die of `dies` (rows in DIE_KEYS order): the mean WAFERRADIUS of the die's rows
    of the care area `area` in `frame` (semlab.data computes the column from WAFERXREL / WAFERYREL when a csv has
    none, with a note); NaN where the frame has no such row or no radius. The frame is the rows the prediction read
    (the care area, under the scope's Rows condition), so the radius is of the same rows as the prediction."""
    import numpy as np
    out = np.full(len(dies), np.nan)
    if not len(dies):
        return out
    look = die_radius_map(frame, area)
    for i, (a, b, c, d) in enumerate(dies[DIE_KEYS].itertuples(index=False)):
        try:
            out[i] = look.get((str(a), str(b), int(c), int(d)), np.nan)
        except (TypeError, ValueError):       # a die index that is not a number
            pass
    return out


def die_radius_map(frame: Any, area: Any = None) -> Dict[Tuple[str, str, int, int], float]:
    """{(lot, wafer, x, y): the mean WAFERRADIUS of the die's rows of the care area `area`} of `frame` ({} without
    the column). One groupby over the rows (W7: about 20 ms for 240,000 rows), in a job."""
    if frame is None or "WAFERRADIUS" not in frame.columns or not len(frame):
        return {}
    f = frame
    if "CAREAREA" in f.columns and area not in (None, ""):
        from semlab.data import normalize_carearea
        vals = [v for v in f["CAREAREA"].astype(str).unique().tolist()]
        if len(vals) > 1:                     # a member's frame holds the care area only; a whole table may not
            want = normalize_carearea(str(area))
            keep = [v for v in vals if normalize_carearea(v) == want]
            f = f.loc[f["CAREAREA"].astype(str).isin(keep).to_numpy()]
    g = f[DIE_KEYS + ["WAFERRADIUS"]].groupby(DIE_KEYS, observed=True, sort=False)["WAFERRADIUS"].mean()
    look = {}
    for (a, b, c, d), v in g.items():
        try:
            if v == v:
                look[(str(a), str(b), int(c), int(d))] = float(v)
        except (TypeError, ValueError):       # a die index that is not a number
            pass
    return look


def _frame_wafers(frame: Any, source: Optional[str]) -> List[Tuple[str, str]]:
    """The (lot, wafer) of a member's frame (of one SOURCE when given), in the frame's order."""
    if "LOTID" not in frame.columns or "WAFERID" not in frame.columns:
        return []
    f = frame
    if source is not None and "SOURCE" in frame.columns:
        f = frame.loc[frame["SOURCE"].astype(str).to_numpy() == str(source)]
    return [(str(a), str(b)) for a, b in f[["LOTID", "WAFERID"]].drop_duplicates().itertuples(index=False)]


def _short(table: Any, base: Any) -> str:
    src = list(getattr(table, "sources", None) or [])
    return str(src[0][1]) if len(src) == 1 else str(getattr(base, "name", ""))


def _scoped(fn: Any, kept: Dict[str, List[str]], *args: Any, **kwargs: Any) -> Any:
    """A read under the data scope's Rows condition (D-48): a condition that keeps no row of the target, or
    names a column it lacks, is a Refused with fix "rows" (Change rows... beside it), never an empty prediction."""
    from semlab.data import DataError, WorkspaceError
    from semlab.ui.project import NoRowKept
    try:
        return fn(*args, **kwargs)
    except NoRowKept as exc:
        raise Refused(str(exc), fix="rows")
    except (DataError, WorkspaceError) as exc:
        if not kept:
            raise
        msg = str(exc)
        from semlab.ui.rows import where_text
        if "where names" in msg or "do not have" in msg:
            raise Refused("The rows cannot be kept by %s: %s" % (where_text(kept), msg), fix="rows")
        if " meets " in msg or "has a row left" in msg or "no row" in msg.lower():
            raise Refused("No row of the target is kept by %s (Rows in the top bar): nothing is predicted."
                          % where_text(kept), fix="rows")
        raise


def image_check_of(ws: Any, model: Any, base: Any, cid: Any, sem_key: Any, ca: Any) -> Tuple[Any, Dict[str, int]]:
    """W11-ui-recipe C (D-58): what the store says of each csv's image features against the model's record, then
    `semlab.ml.check_prediction`. (None, {}) for a model with no image feature at the positions. Else (the check, {csv name:
    dataset id}); the csv's answer is `Workspace.features_ready(...)` with the digest and fingerprint the model kept."""
    import json
    from semlab.data import image_feature_kind
    from semlab.ml import check_prediction
    pos = [f for f in model.features if str(f).startswith("IMG_") and image_feature_kind(f) == "position"]
    if not pos:
        return None, {}
    rec = dict(getattr(model, "image_recipes", None) or {})
    mine = rec.get(str(ca)) or (next(iter(rec.values())) if len(rec) == 1 else {})
    digest = str((mine or {}).get("digest") or "")
    try:
        fp = json.loads(mine.get("fingerprint") or "") if mine and mine.get("fingerprint") else None
    except ValueError:
        fp = None
    members = [(int(sem_key), str(base.name))] if cid is None else [(int(d), str(n)) for d, n in base.sources]
    checks, ids = {}, {}
    for did, name in members:
        checks[name] = ws.features_ready(did, ca, pos, digest, fingerprint=fp or None)
        ids[name] = did
    return check_prediction(model, checks), ids


def predict_job(ctx: Any, ws: Any, tables: Any, tem_cache: Any, info: Dict[str, Any], sem_key: int,
                keep: Optional[str] = None, where: Any = None) -> Dict[str, Any]:
    """Apply the experiment's final model to the SEM data `sem_key` (a csv or a collection) in the model's
    care area, one csv at a time (module docstring): the predictions at every position
    (`positions="all"`), where each wafer stands (trained or unseen, share of values outside the trained
    range, RMSE where it has TEM), the dies of every wafer for the map, one summary per csv, and each
    csv's inference output (D-28) kept in `keep` (made when None; the caller removes it). Raises Refused
    with what is missing. `where` (D-48): the data scope's Rows condition of the target ({} or None: every row):
    only the rows it keeps are predicted; a condition other than the model's is said first."""
    import numpy as np
    import pandas as pd
    from semlab.ml import FinalModel
    from semlab.ui.project import (_collection_name, carearea_text, collection_id, prepare_table,
                                   resolved_alignments)
    from semlab.ui.members import member_table, plan_collection
    from semlab.ui.rows import clean_where
    rows_w = clean_where(where)
    more = {"where": rows_w} if rows_w else {}
    model = FinalModel.from_dict(info["model"])
    level = str(info.get("level") or model.level or "STR")
    ca = info.get("carearea")
    tem_id = info.get("tem_id")
    keep = keep or new_keep_dir()
    os.makedirs(keep, exist_ok=True)
    ctx.progress(0.0, "Loading the target")
    cid = collection_id(sem_key)
    if cid is None:
        base = _scoped(prepare_table, rows_w, ctx, ws, tables, int(sem_key), ca, **more)
    else:
        from semlab.data import WorkspaceError
        cname, n = _collection_name(ws, cid)
        try:
            base = _scoped(plan_collection, rows_w, ctx, ws, int(sem_key), ca, frac=(0.0, 0.25), names=(cname, n),
                           **more)
        except WorkspaceError as exc:
            # E-276: the collection's plan raises this when no member loads (DataError before)
            if "No member of the SEM collection loads" not in str(exc):
                raise
            why = str(exc).split(":", 1)[1].strip() if ":" in str(exc) else ""
            raise Refused("No csv of %s can be read, so nothing is predicted%s" % (
                cname, (": " + why) if why else "."), csv="")
        from semlab.ui.project import collection_wafer_by, csv_wafer_map
        base.csv_wafers = csv_wafer_map(ws, list(base.sources), collection_wafer_by(ws, cid))   # images, D-45
    ctx.check()
    if ca not in (None, "") and str(base.area) != str(ca):
        raise Refused("%s has no rows in the model's care area %s (it has %s): a model is applied only to "
                      "the care area it was trained on (D-27)." % (base.name, carearea_text(ca), carearea_text(base.area)))
    from semlab.data import image_feature_kind
    # D-58: a model that kept its recipe asks the csv's image features against it FIRST: a csv with none at all is refused
    # as one made under other settings is (csv, feature, what is wrong) with the recipe's batch as the way out
    kept = bool(getattr(model, "image_recipes", None))      # a model with no recipe record goes to pos_gone below
    check, ids = image_check_of(ws, model, base, cid, sem_key, ca) if kept else (None, {})
    if check is not None and check.refused and check.recipe:
        bad = [n for n in ids if n in check.refused]
        raise Refused(" ".join(check.refused[n] for n in bad), fix="recipe", csv=[ids[n] for n in bad], recipe=check.recipe)
    # the moves and the features at the positions are csv features of the load (contracts 1.7): one the load does not
    # offer now (no accepted proof, a stale table) is refused with what the load says, never sought in an image set
    pos_gone = [f for f in model.features if image_feature_kind(f) in ("move", "position") and f not in base.features]
    if pos_gone:
        warn = [str(w) for w in (getattr(base, "warnings", None) or []) if "IMG_" in str(w) or "Image features"
                in str(w)]
        raise Refused("The model uses image features at the positions (%s) that %s does not offer now%s" % (
            ", ".join(pos_gone[:3]) + (", ..." if len(pos_gone) > 3 else ""), base.name,
            (": " + warn[0]) if warn else ": accept the placement and compute them again (Images, Place and "
            "Position features)."), csv="")
    # D-58: the image features of each csv against what the model was trained under; a csv made under other settings is
    # refused whole, naming csv, feature and difference, with the way to make them again (the recipe's batch)
    if not kept:
        check, ids = image_check_of(ws, model, base, cid, sem_key, ca)
    if check is not None and check.refused:
        bad = [n for n in ids if n in check.refused]
        raise Refused(" ".join(check.refused[n] for n in bad), fix="recipe" if check.recipe else "",
                      csv=[ids[n] for n in bad], recipe=check.recipe)
    img_feats = [f for f in model.features if image_feature_kind(f) == "image_set" and f not in base.features]
    site_img = None
    set_name = (info.get("image_set") or {}).get("name", "?")
    if img_feats:
        im = info.get("image_set") or {}
        if info.get("image_features") is None:
            raise Refused("The model uses image features (%s) of the set %s, which is no longer saved: it cannot "
                          "be applied." % (", ".join(img_feats[:3]) + (", ..." if len(img_feats) > 3 else ""),
                                           im.get("name", "?")))
        from semlab.ml import site_feature_table
        idx = ws.images().rename(columns={"site": "SITE"})[["path", "LOTID", "WAFERID", "SITE", "channel"]]
        from semlab.ui.project import to_table_spelling
        site_img = to_table_spelling(base, site_feature_table(info["image_features"], idx))   # D-45
        gone = [f for f in img_feats if f not in site_img.columns]
        if gone:
            raise Refused("The image set %s has no column %s." % (im.get("name", "?"), ", ".join(gone)))
        if level == "DIE":
            raise Refused("This DIE-level model uses image features (one value per site): it is applied at the "
                          "structure level only.")
    missing = [f for f in model.features if f not in base.features and f not in img_feats]
    if missing:
        # ui.md 3: the closest names of this csv, and Names... to tell the project they are the same
        csv = int(sem_key) if cid is None else ""      # the dataset: two csv may share a file name
        raise Refused(missing_words(base.name, missing, list(base.features)), fix="names", csv=csv)
    if tem_id is None:
        raise Refused("The experiment names no TEM dataset: its alignment is not known.")
    ctx.progress(0.25 if cid is not None else 0.1, "Alignments")
    resolved, _pair, overrides = resolved_alignments(ws, base, int(tem_id))
    aligns = {k: r.spec for k, r in resolved.items()}
    need = sorted({base.group_of[f].name for f in model.features if f in base.group_of})
    if not aligns and level == "STR":
        raise Refused("%s has no alignment of the TEM positions for this model's TEM dataset (the features %s "
                      "are in %s): align it in the Alignment tab, then predict."
                      % (base.name, ", ".join(model.features[:4]) + (", ..." if len(model.features) > 4 else ""),
                         ", ".join(need) or "no group"), fix="alignment")
    tem = tem_cache.get(ws, int(tem_id), sem_key)
    ctx.check()
    img = (site_img, img_feats, set_name)
    whole = ""
    if cid is None:
        acc = _Acc(model, level, multi=False)
        acc.kept_where = rows_w
        acc.image = check
        ctx.progress(0.2, "Building the prediction table (every position)")
        _member(ctx, acc, info, model, base, base.table, base.df, aligns, overrides, tem, img, ({}, {}), 0, keep,
                (0.2, 0.97))
    else:
        acc = _Acc(model, level, multi=len(base.sources) > 1)
        acc.kept_where = rows_w
        acc.image = check
        try:
            n = len(base.sources)
            for k, (did, mname) in enumerate(base.sources):
                ctx.check()
                a = 0.27 + 0.70 * k / float(max(n, 1))
                ctx.progress(a, "Predicting %s (%d of %d)" % (mname, k + 1, n))
                table, frame = member_table(ctx, ws, base, did, mname)
                if table is None:
                    continue
                a_m, ov_m, nmap, gmap = _member_keys(base, frame, aligns, overrides)
                _member(ctx, acc, info, model, base, table, frame, a_m, ov_m, tem, img, (nmap, gmap), k, keep,
                        (a, a + 0.70 / float(max(n, 1))))
                del table, frame
        except _Whole as why:
            whole = str(why)
            for f in acc.files:
                drop_file(f["path"])
            acc = _Acc(model, level, multi=len(base.sources) > 1)
            acc.kept_where = rows_w
            acc.image = check
            ctx.progress(0.3, "Reading every csv at once (%s)" % whole)
            prep = _scoped(prepare_table, rows_w, ctx, ws, tables, int(sem_key), ca, **more)
            resolved, _pair, overrides = resolved_alignments(ws, prep, int(tem_id))
            aligns = {k: r.spec for k, r in resolved.items()}
            _member(ctx, acc, info, model, prep, prep.table, prep.df, aligns, overrides, tem, img, ({}, {}), 0,
                    keep, (0.4, 0.97))
    if acc.img[3] is not None and acc.img[0] == acc.img[2]:
        raise Refused("No site of %s has images of the set %s (%d rows): the model's image features cannot be "
                      "read there, so no row is predicted." % (base.name, acc.img[3], acc.img[0]))
    ctx.progress(0.97, "Preparing the summary")
    warnings = acc.table_words(tem)
    if check is not None:                  # D-58: the recipe and digest beside the model, the dies left out, the warning
        warnings = list(dict.fromkeys(list(check.warnings) + [check.named] + list(check.left_out_words))) + warnings
    if acc.img[3] is not None and acc.img[0]:
        warnings.insert(0, "%d rows of %d sites refused: their sites have no images of the set %s, which the "
                           "model's image features need (not filled)." % (acc.img[0], acc.img[1], acc.img[3]))
    _add(warnings, acc.report_words())
    _add(warnings, acc.output_words())
    # E-276: the collection's plan carries the whole load's notes (a csv left out, a wafer in two files, a text
    # column of every csv). They are not added here: each csv's own notes come with its prediction, and a
    # note naming every csv filled every Note cell of the Files page (walk1 c2). A csv the plan reads no row
    # of is listed under Files with the plan's words (`left_out` below).
    warnings = model_notes(warnings, list(model.features), list(base.features))
    from semlab.ui.project import collection_wafer_by
    rule = wafer_rule_note(info, collection_wafer_by(ws, cid) if cid is not None else
                           str(getattr(base, "wafer_by", "ids") or "ids"), base.name)
    if rule:
        warnings.insert(0, rule)
    from semlab.ui.rows import predict_note
    kept = predict_note(info, rows_w)     # D-48: said when the target's rows are not those the model was trained on
    if kept:
        warnings.insert(0, kept)
    if whole:
        warnings.append("Every csv was read at once for this prediction: one csv alone would group its "
                        "features otherwise than the collection does (%s)." % whole)
    dies = pd.concat(acc.dies, ignore_index=True) if acc.dies else \
        pd.DataFrame(columns=DIE_KEYS + ["pred", "tem", "SEEN", "radius"])
    sf = pd.concat(acc.scores, ignore_index=True) if acc.scores else \
        pd.DataFrame(columns=DIE_KEYS + ["TEM", "TEM_PRED", "SEEN"])
    by_wafer = {}   # type: Dict[Any, Dict[str, Any]]
    for (lot, waf), g in dies.groupby(["LOTID", "WAFERID"], observed=True, sort=False):
        by_wafer[(str(lot), str(waf))] = {
            "x": g["XINDEX"].to_numpy(dtype=float), "y": g["YINDEX"].to_numpy(dtype=float),
            "pred": g["pred"].to_numpy(dtype=float), "tem": g["tem"].to_numpy(dtype=float),
            "seen": g["SEEN"].astype(str).tolist(), "radius": g["radius"].to_numpy(dtype=float)}
    rmse_w = {}
    if len(sf):
        for (lot, waf), g in sf.groupby(["LOTID", "WAFERID"], observed=True, sort=False):
            rmse_w[(str(lot), str(waf))] = (_rmse(g["TEM"], g["TEM_PRED"]), int(len(g[DIE_KEYS].drop_duplicates())))
    wafers = []
    for r in acc.where_rows():
        k = r["wafer"]
        rm = rmse_w.get(k)
        wafers.append({"wafer": k, "kind": r["kind"], "seen": _seen_text(r["kind"], r["n_dies_trained"], r["n_dies"]),
                       "n_dies": r["n_dies"], "n_dies_trained": r["n_dies_trained"], "outside": r["outside"],
                       "rmse": rm[0] if rm else float("nan"), "n_tem_dies": rm[1] if rm else 0})
    parts = score_parts(sf)
    overall, _per = acc.overall()
    n_unseen = sum(1 for w in wafers if w["kind"] == "unseen")
    files = acc.files
    for f in files:          # the Files page and the saved summary say each csv's own notes beside it
        f["notes"] = notes_of(f["name"], warnings)
    n_wafers = len(wafers)
    # W3-ui-align-large (look fault 5): a wafer of a csv left without predictions is listed too, with the
    # reason the Files page gives that csv; it counts in no number (the counts are of predicted wafers)
    listed = {tuple(w["wafer"]) for w in wafers}
    for f in files:
        for k in f.get("wafers") or []:
            if tuple(k) not in listed:
                listed.add(tuple(k))
                wafers.append({"wafer": tuple(k), "kind": "none", "seen": "no prediction", "n_dies": 0,
                               "n_dies_trained": 0, "outside": float("nan"), "rmse": float("nan"), "n_tem_dies": 0,
                               "note": file_note(f) or "No row of this wafer was predicted."})
    for w in wafers:
        w.setdefault("note", "")
    left = []                # members the collection's plan reads no row of (D-39: named, not silently gone)
    if cid is not None:
        got = {str(f["name"]) for f in files}
        from semlab.ui.members import _ids_and_names
        for did, mname in _ids_and_names(ws, cid):
            if str(mname) not in got:
                why = [owner_note(w, mname) for w in notes_of(mname, list(getattr(base, "warnings", None) or []))]
                if why:
                    note = "No prediction: " + why[0]
                elif rows_w:
                    from semlab.ui.rows import where_text
                    note = "No prediction: no row of this csv in %s is kept by %s (Rows in the top bar)." % (
                        carearea_text(base.area), where_text(rows_w))
                else:
                    note = "No prediction: this csv gives no row in %s." % carearea_text(base.area)
                left.append({"name": str(mname), "note": note})
    return {
        "sem_key": int(sem_key), "name": base.name, "carearea": base.area, "level": level, "where": dict(rows_w),
        "wafers": wafers, "dies": by_wafer, "score": parts, "score_line": score_line(parts, level),
        "warnings": warnings, "image": None if check is None else check.to_dict(), "columns": list(acc.columns), "added": list(acc.added), "files": files,
        "columns_by_source": dict(acc.by_source), "keep": keep, "whole": bool(whole), "left_out": left,
        "counts": {"csv": len(files), "rows": int(acc.n_rows), "dies": int(sum(f["dies"] for f in files)),
                   "tem_dies": int(sum(f["tem_dies"] for f in files)), "unseen_wafers": n_unseen, "wafers": n_wafers},
        "n_imputed": int(acc.n_imputed), "outside": float(overall),
    }


def notes_of(name: str, warnings: Sequence[str]) -> List[str]:
    """The notes of a prediction that name the csv `name` (as a whole word: LOT01_W0 is not LOT01_W01)."""
    rx = re.compile(r"(?<![\w.-])%s(?![\w-])" % re.escape(str(name)))
    return [str(w) for w in warnings if rx.search(str(w))]


_OFF_GRID = re.compile(r"^(?P<g>[^:(]+?) \((?P<feats>[^)]*)\): the alignment (?P<place>.+?) \((?P<spec>[^)]*) on the "
                       r"grid it was found on\) is not on this csv's grid")


def owner_note(note: str, name: str = "") -> str:
    """A note of one csv in the owner's words (D-39: a csv whose own positions lack the TEM's row is
    predicted as it is alone: empty, and said so); any other note as it is, without the csv's name."""
    t = str(note)
    if name and t.startswith(str(name) + ":"):
        t = t[len(str(name)) + 1:].strip()
    m = _OFF_GRID.match(t)
    if m:
        return ("no SEM position of this csv is where the TEM was measured for %s (%s), so %s is left empty "
                "here and its rows are not predicted" % (m.group("g").strip(), m.group("place").strip(),
                                                         m.group("feats").strip()))
    return t


def has_prediction(f: Dict[str, Any]) -> bool:
    """A csv of the Files page with at least one predicted value (its Dies count is then shown)."""
    lo = f.get("lo")
    return lo is not None and lo == lo


def file_note(f: Dict[str, Any]) -> str:
    """The Files page's Note cell: the csv's first note in the owner's words, and how many more."""
    notes = list(f.get("notes") or [])
    lo = f.get("lo")
    empty = lo is None or lo != lo
    if not notes:
        return "No row of this csv was predicted." if empty and int(f.get("rows") or 0) else ""
    t = owner_note(notes[0], f["name"])
    t = t[:1].upper() + t[1:]
    if empty:
        t = "No prediction: " + t[:1].lower() + t[1:]
    return t + ("  (+%d more in Notes)" % (len(notes) - 1) if len(notes) > 1 else "")


SUMMARY_NAME = "prediction_summary.txt"


def saved_summary(r: Dict[str, Any], model: str = "") -> str:
    """What a saved prediction says beside its files (prediction_summary.txt): the model, the target,
    the counts, the score, one line per csv with its notes, then every note."""
    lines = ["Prediction of %s" % r.get("name", ""), ""]
    if model:
        lines.insert(1, "Model: %s" % model)
    lines.append("Care area %s, level %s." % (r.get("carearea", ""), r.get("level", "")))
    lines.append(summary_text(r["counts"]))
    if r.get("score_line"):
        lines.append(r["score_line"])
    lines += ["", "Per csv (rows, dies, dies with TEM, predicted from / to, RMSE against TEM, unseen rows):"]

    def num(v: Any) -> str:
        try:
            f = float(v)
        except (TypeError, ValueError):
            return "-"
        return "-" if f != f else "%.4g" % f
    for f in r.get("files") or []:
        pred = "no prediction" if num(f.get("lo")) == "-" else "%s to %s" % (num(f.get("lo")), num(f.get("hi")))
        lines.append("- %s: %s rows, %d dies, %d with TEM, %s, RMSE %s, %s unseen rows" % (
            f["name"], "{:,}".format(int(f["rows"])), int(f["dies"]), int(f["tem_dies"]), pred, num(f.get("rmse")),
            "{:,}".format(int(f.get("unseen_rows") or 0))))
        for n in f.get("notes") or []:
            lines.append("    note: %s" % owner_note(n, f["name"]))
    notes = list(r.get("warnings") or [])
    if notes:
        lines += ["", "Notes (%d):" % len(notes)] + ["- %s" % n for n in notes]
    return "\n".join(lines) + "\n"


def drop_file(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _appended() -> List[str]:
    from semlab.data.inference import APPENDED
    return list(APPENDED)


def member_rows_job(ctx: Any, path: str) -> Dict[str, Any]:
    """One csv's kept output for the page's table: its columns as arrays (`frame_columns`) and the two
    filters' masks. Only this csv is read."""
    import numpy as np
    out = read_kept(path)
    ctx.check()
    has_tem = out["HAS_TEM"].fillna(0).to_numpy(dtype=np.int64) == 1 if "HAS_TEM" in out.columns else \
        np.zeros(len(out), dtype=bool)
    unseen = out["SEEN"].astype(str).to_numpy() == "new" if "SEEN" in out.columns else np.zeros(len(out), dtype=bool)
    return {"path": path, "columns": [str(c) for c in out.columns], "cols": frame_columns(out),
            "has_tem": has_tem, "unseen": unseen, "n": int(len(out))}


def summary_text(counts: Dict[str, Any], written: Optional[int] = None) -> str:
    """ "8 csv, 240,000 rows, 400 dies; 21 dies with TEM (ground truth filled); 3 unseen wafers" (ui.md 8)."""
    from semlab.ui.words import count
    head = "%d csv, %s, %s" % (counts["csv"], count(counts["rows"], "row"), count(counts["dies"], "die"))
    t = "%s; %s with TEM (ground truth filled); %s" % (
        head, count(counts["tem_dies"], "die"), count(counts["unseen_wafers"], "unseen wafer"))
    if written is not None:
        t = "%d file%s written: %s" % (written, "" if written == 1 else "s", t)
    return t


def files_order(files: Sequence[Dict[str, Any]]) -> List[int]:
    """The Files page's order: the csv left without predictions (its "from" is empty) first, then the
    others as predicted."""
    def has(f: Dict[str, Any]) -> bool:
        try:
            v = float(f.get("lo"))
        except (TypeError, ValueError):
            return False
        return v == v
    return sorted(range(len(files)), key=lambda i: (has(files[i]), i))


class SaveLedger(list):
    """The files a save has put in place, shared by the save job (its thread) and the page. Cancel
    calls `close()` on the Tk thread: from then on no file is put in place, so the files it returns are
    exactly the ones on disk when the page says so. (The job manager calls on_cancel at the click, while
    the thread may still be inside a file: walk4 P07 said "no file was written" with LOT01_W01_pred.csv
    finished a moment later.)"""

    def __init__(self) -> None:
        super().__init__()
        import threading
        self.lock = threading.Lock()
        self.closed = False

    def close(self) -> List[str]:
        with self.lock:
            self.closed = True
            return list(self)

    def put(self, tmp: str, target: str, record: bool = True) -> bool:
        """Move a finished temporary file to its name unless the save was cancelled (then drop it)."""
        with self.lock:
            if self.closed:
                drop_file(tmp)
                return False
            os.replace(tmp, target)
            if record:
                self.append(target)
            return True


def _put(written: List[str], tmp: str, target: str, record: bool = True) -> bool:
    if isinstance(written, SaveLedger):
        return written.put(tmp, target, record)
    os.replace(tmp, target)
    if record:
        written.append(target)
    return True


def save_output_job(ctx: Any, files: Sequence[Dict[str, Any]], folder: str, split: str,
                    written: Optional[List[str]] = None, summary: Optional[str] = None) -> Dict[str, Any]:
    """Write the kept inference output (`write_inference_csv`'s files): one `<csv>_pred.csv` per csv, each
    read back from the keep folder, written whole in a staging folder and then put in place (progress
    per file, cancel between files: a cancelled run leaves whole files only, named in `written` as they
    are put in place; a `SaveLedger` closed by Cancel puts no more); or one `predictions.csv` with the
    columns of every csv, written to a temporary name and put in place at the end (a cancelled run
    writes none). The summary (`SUMMARY_NAME`) comes last, not named in `written`."""
    import shutil
    from semlab.data import DataError, write_inference_csv
    from semlab.data.errors import Cancelled, check_cancel
    written = written if written is not None else []
    files = list(files)
    n = len(files)
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:
        raise DataError("The folder %s cannot be made: %s" % (folder, e))
    paths = []

    def stopped() -> bool:
        return bool(ctx.cancelled()) or bool(getattr(written, "closed", False))

    if split == "one":
        cols = []                                  # pd.concat(sort=False): the first csv's, then new ones in order
        for f in files:
            cols += [c for c in f["columns"] if c not in cols]
        target = os.path.join(folder, "predictions.csv")
        tmp = target + ".%d.tmp" % os.getpid()
        try:
            with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
                for i, f in enumerate(files):
                    check_cancel(stopped)
                    ctx.progress(i / float(max(n, 1)), "Writing predictions.csv: %s (%d of %d)" % (f["name"], i + 1, n))
                    part = read_kept(f["path"])
                    part = part[[c for c in f["columns"] if c in part.columns]]
                    if list(part.columns) != cols:
                        part = part.reindex(columns=cols)
                    part.to_csv(fh, index=False, header=(i == 0), na_rep="")
                    del part
            if not _put(written, tmp, target):
                raise Cancelled("cancelled")
        except OSError as e:
            raise DataError("%s cannot be written: %s" % (target, e))
        finally:
            if os.path.exists(tmp):
                drop_file(tmp)
        paths.append(target)
    elif split == "source":
        stage = os.path.join(folder, ".semlab-saving-%d" % os.getpid())
        try:
            for i, f in enumerate(files):
                check_cancel(stopped)
                ctx.progress(i / float(max(n, 1)), "Writing %s_pred.csv (%d of %d)" % (f["name"], i + 1, n))
                part = read_kept(f["path"])
                got = write_inference_csv(part, stage, split="source")
                del part
                for g in got:
                    target = os.path.join(folder, os.path.basename(g))
                    try:
                        if not _put(written, g, target):
                            raise Cancelled("cancelled")
                    except OSError as e:
                        raise DataError("%s cannot be written: %s" % (target, e))
                    paths.append(target)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    else:
        raise DataError("split is 'source' or 'one', not %r." % (split,))
    if summary:      # after the data files: a cancelled save leaves none (its words name what was written)
        check_cancel(stopped)
        target = os.path.join(folder, SUMMARY_NAME)
        tmp = target + ".%d.tmp" % os.getpid()
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(summary)
            if not _put(written, tmp, target, record=False):
                raise Cancelled("cancelled")
        except OSError as e:
            raise DataError("%s cannot be written: %s" % (target, e))
        finally:
            if os.path.exists(tmp):
                drop_file(tmp)
        paths.append(target)
    ctx.progress(1.0, "Wrote %d file(s)" % len(paths))
    return {"paths": list(paths), "folder": folder, "split": split}


def whole_output(files: Sequence[Dict[str, Any]]) -> Any:
    """Every csv's kept output stacked (tests and small targets only: it holds them all)."""
    import pandas as pd
    parts = [read_kept(f["path"]) for f in files]
    if not parts:
        return None
    out = parts[0] if len(parts) == 1 else pd.concat(parts, ignore_index=True, sort=False)
    out.attrs = {"columns_by_source": {f["name"]: list(f["columns"]) for f in files}}
    return out
