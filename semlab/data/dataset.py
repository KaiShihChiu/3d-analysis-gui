"""The modelling tables (contracts 1.6): one row per TEM value with the aligned SEM features (STR level),
one row per die (DIE level), and the STR rows of every die for applying a model."""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .align import AlignmentSpec, resolve_spec, spec_positions
from .errors import AlignmentError, DataError
from .features import (AGG_HOWS, add_local_coords, check_one_carearea, die_aggregate, label_groups,
                       location_groups, position_grid)
from .schema import (COL, DIE_KEYS, LOTID, N_TEM, ORD, ROW, SITE, SITE_KEYS, STRUCTURE, TEM, WAFERID, WAFERXREL,
                     WAFERYREL, XINDEX, XLOCAL, YINDEX, YLOCAL)

TABLE_KEYS = [LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, SITE, TEM]
LEVELS = ("STR", "DIE")
FEW_TEM_DIES = 3  # under this many dies with TEM the report says so (requirements section 4)


@dataclass
class ModelTable:
    df: pd.DataFrame
    features: List[str]
    target: str = TEM
    level: str = "STR"
    report: Dict[str, Any] = field(default_factory=dict)


def _span_text(what: str, n: int) -> str:
    if n <= 0:
        return "no %ss" % what
    if n == 1:
        return "%s 0 only" % what
    return "%ss 0..%d" % (what, n - 1)


def _missing_series(g, sp: AlignmentSpec, grid) -> str:
    """The warning of a spec whose series this csv's grid lacks (an inherited project alignment)."""
    name = "row" if sp.axis == "row" else ("column" if sp.axis == "col" else repr(sp.axis))
    return ("%s (%s): %s %d does not exist in this csv's grid, which has %s and %s; "
            "the group's features are left empty (spec %s)."
            % (g.name, ", ".join(g.features[:4]) + (" ..." if len(g.features) > 4 else ""),
               name, sp.index, _span_text("row", grid.n_rows), _span_text("column", grid.n_cols), sp.label()))


def _before_anchors(g) -> str:
    """The note of a series spec without an anchor (stored before E-140, or written by hand in grid numbers)."""
    return ("%s (%s): its alignment has no anchor in the die (made before anchors: check): its row and column "
            "numbers are read on this csv's grid as they are; store the alignment again to anchor it."
            % (g.name, _feature_list(g)))


def _unplaced(g, sp: AlignmentSpec, err: Exception) -> str:
    """The warning of an anchored spec whose line or start this csv's grid does not have (E-140)."""
    return ("%s (%s): the alignment %s (%s on the grid it was found on) is not on this csv's grid: %s The "
            "group's features are left empty for the wafers it belongs to."
            % (g.name, _feature_list(g), sp.place_label(), sp.label(), err))


def _on_grid(g, sp: AlignmentSpec, grid, warnings: List[str]):
    """(the spec in this grid's numbers, its series cells), or None after one warning (E-140): an anchored
    spec is placed by its die-relative coordinates, one without an anchor is read in the grid's numbers."""
    try:
        rs = resolve_spec(sp, grid)
    except AlignmentError as e:
        warnings.append(_unplaced(g, sp, e))
        return None
    try:
        cells = grid.series_cells(rs.axis, rs.index)
    except AlignmentError:
        # a csv whose grid lacks the series (an inherited project alignment, a grid with fewer rows): the
        # group gets no values here, one warning, no exception
        warnings.append(_missing_series(g, sp, grid))
        return None
    if sp.anchor is None:
        w = _before_anchors(g)
        if w not in warnings:
            warnings.append(w)
    return rs, cells


def _sem_points(sem: pd.DataFrame, g, extra: Sequence[str]) -> pd.DataFrame:
    """The rows of `sem` where the group has a value (a member may lack some of its features, D-25), with the
    wafer coordinates the grid's origin is read from (E-140)."""
    mask = sem[list(g.features)].notna().any(axis=1).to_numpy()
    wcols = [c for c in (WAFERXREL, WAFERYREL) if c in sem.columns]
    return sem.loc[mask, DIE_KEYS + list(extra) + wcols + [XLOCAL, YLOCAL] + list(g.features)]


def _tem_report(out: pd.DataFrame, report: Dict[str, Any], tem_given: bool) -> None:
    """n_dies_with_tem, n_wafers_with_tem, and a warning when fewer than 3 dies have TEM (item W2d-5)."""
    if len(out):
        has = out.loc[np.isfinite(out[TEM].to_numpy(dtype=np.float64)), DIE_KEYS].drop_duplicates()
    else:
        has = out[DIE_KEYS]
    nd = int(len(has))
    nw = int(len(has[[LOTID, WAFERID]].drop_duplicates())) if nd else 0
    report["n_dies_with_tem"] = nd
    report["n_wafers_with_tem"] = nw
    if tem_given and nd < FEW_TEM_DIES:
        report["warnings"].append(
            "%d die%s with TEM (on %d wafer%s): a DIE-level model has %d point%s and leave-one-die-out %d "
            "fold%s; under 3 dies a model cannot be validated, and under about 8 its scores mean little."
            % (nd, "" if nd == 1 else "s", nw, "" if nw == 1 else "s", nd, "" if nd == 1 else "s",
               nd, "" if nd == 1 else "s"))


ENTERS = ("structure", "site", "site_mean")  # how a feature reaches a row (decision D-31)


def _is_structure(g, alignments, wafer_alignments) -> bool:
    """A group entering at the TEM positions: kind 'series' with a series alignment for some wafer."""
    if g.kind != "series":
        return False
    specs = [alignments[g.key]] if g.key in alignments else []
    specs += [d[g.key] for d in wafer_alignments.values() if g.key in d]
    return any(s.kind == "series" for s in specs)


def _feature_list(g) -> str:
    f = list(g.features)
    return ", ".join(f[:3]) + (" ..." if len(f) > 3 else "")


def _enters_report(groups, aligned_keys, alignments, wafer_alignments, features) -> Tuple[Dict[str, str], List[Dict]]:
    """report['enters'] (feature -> structure | site | site_mean) and report['groups'] (one dict per group:
    name, key, kind, layout, label, enters, features), after label_groups."""
    label_groups(groups, alignments, wafer_alignments)
    enters, info = {}, []
    for g in groups:
        if g.key in aligned_keys and _is_structure(g, alignments, wafer_alignments):
            how = "structure"
        elif g.layout == "site":
            how = "site"
        else:
            how = "site_mean"
        for f in g.features:
            if f in features:
                enters[f] = how
        info.append({"name": g.name, "key": g.key, "kind": g.kind, "layout": g.layout, "label": g.label,
                     "enters": how, "features": list(g.features)})
    return {f: enters[f] for f in features if f in enters}, info


def _site_words(g, how: str) -> str:
    n = len(g.features)
    if g.layout == "site":
        return ("%s (%s, %d feature%s) %s a site-level value: each row has its site's value."
                % (_feature_list(g), g.name, n, "" if n == 1 else "s", "is" if n == 1 else "are"))
    return ("%s (%s, %d feature%s) %s not measured at the TEM positions: each row has the %s of its site."
            % (_feature_list(g), g.name, n, "" if n == 1 else "s", "is" if n == 1 else "are", how))


def _site_join(sem: pd.DataFrame, g, keys: pd.DataFrame, site: np.ndarray, how: str) -> Dict[str, np.ndarray]:
    """A group's value for each row (decision D-31, kinds site and site_mean): the aggregate (`how`) of the
    group's points of the row's site when the die holds the group on more than one site, else of the
    die's points. A row whose site the group does not have in such a die gets NaN."""
    feats = list(g.features)
    N = len(keys)
    out = {f: np.full(N, np.nan) for f in feats}
    if N == 0 or len(sem) == 0:
        return out
    mask = sem[feats].notna().any(axis=1).to_numpy()
    pts = sem.loc[mask, DIE_KEYS + [SITE] + feats]
    if len(pts) == 0:
        return out
    by_site = pts.groupby(DIE_KEYS + [SITE], observed=True)[feats].agg(how).reset_index()
    gd = pts.groupby(DIE_KEYS, observed=True)
    by_die = gd[feats].agg(how)
    by_die["_ns"] = gd[SITE].nunique()
    by_die = by_die.reset_index()
    k = keys[DIE_KEYS].reset_index(drop=True).copy()
    k[SITE] = np.asarray(site, dtype=np.int64)
    md = k.merge(by_die, on=DIE_KEYS, how="left")
    ms = k.merge(by_site, on=DIE_KEYS + [SITE], how="left")
    multi = md["_ns"].fillna(0).to_numpy() > 1
    for f in feats:
        out[f] = np.where(multi, ms[f].to_numpy(dtype=np.float64), md[f].to_numpy(dtype=np.float64))
    return out


def _need_anchor(groups, aligned, what: str) -> None:
    if groups and not aligned:
        raise DataError("%s: no location group is aligned to the TEM series; align the TEM series first (the "
                        "rows are the positions TEM is paired with, decision D-31)." % what)


def _norm(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out[LOTID] = out[LOTID].astype(str)
    out[WAFERID] = out[WAFERID].astype(str)
    out[XINDEX] = pd.to_numeric(out[XINDEX]).astype(np.int64)
    out[YINDEX] = pd.to_numeric(out[YINDEX]).astype(np.int64)
    return out


def build_model_table(df: pd.DataFrame, features: Sequence[str], tem: pd.DataFrame,
                      alignments: Dict[str, AlignmentSpec],
                      wafer_alignments: Optional[Dict[Tuple[str, str], Dict[str, AlignmentSpec]]] = None,
                      tol_x: Optional[float] = None, tol_y: Optional[float] = None,
                      single_how: str = "mean") -> ModelTable:
    check_one_carearea(df, features, "build_model_table")  # D-27
    for c in DIE_KEYS + [ORD, TEM]:
        if c not in tem.columns:
            raise DataError("The TEM values have no %s column." % c)
    features = [f for f in features if f in df.columns]
    alignments = dict(alignments or {})
    wafer_alignments = dict(wafer_alignments or {})
    warnings = []
    t = _norm(tem)
    if STRUCTURE not in t.columns:
        t[STRUCTURE] = ["T%d" % (int(o) + 1) for o in t[ORD]]
    t[ORD] = pd.to_numeric(t[ORD]).astype(np.int64)
    t = t.sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
    n = int(t[ORD].max()) + 1 if len(t) else 0
    N = len(t)
    site = np.full(N, -1, dtype=np.int64)
    values = {}

    sem = df
    if len(sem) and (XLOCAL not in sem.columns or YLOCAL not in sem.columns):
        sem, _ = add_local_coords(sem)
    if len(sem):
        sem = _norm(sem)
        if SITE not in sem.columns:
            sem[SITE] = -1
    groups = location_groups(sem, features) if len(sem) else []
    warnings.extend(n for g in groups for n in g.notes)   # D-35: a feature's empty cells in its group
    aligned, unaligned = [], []
    for g in groups:
        has = g.key in alignments or any(g.key in d for d in wafer_alignments.values())
        (aligned if has else unaligned).append(g)
    _need_anchor(groups, aligned, "build_model_table")
    # D-31: inside one care area every feature enters; the aligned ones at their paired position
    out_features = [f for f in features if any(f in g.features for g in groups)]
    for f in out_features:
        values[f] = np.full(N, np.nan)
    group_sites = []
    t_wafer = (t[LOTID] + "|" + t[WAFERID]).to_numpy()
    t_wafer_keys = list(t[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None))

    for g in aligned:
        gsite = np.full(N, -1, dtype=np.int64)
        # any of the group's features: in a collection a member may lack some of them (D-25)
        pts = _sem_points(sem, g, [SITE])
        pts, grid = position_grid(pts, tol_x, tol_y)
        cell_means = None
        die_means = None
        # which spec each TEM row uses: the wafer's override, else the default
        for sp, wafers in _by_spec(g.key, t_wafer_keys, alignments, wafer_alignments):
            sel = np.isin(t_wafer, ["%s|%s" % w for w in wafers])
            if not sel.any():
                continue
            sub = t.loc[sel, DIE_KEYS + [ORD]].copy()
            sub["_r"] = np.flatnonzero(sel)
            if g.kind == "single" or sp.kind == "die":
                if die_means is None:
                    die_means = die_aggregate(pts, g.features, single_how)
                    ds = pts.groupby(DIE_KEYS, observed=True)[SITE].min().rename(SITE).reset_index()
                    die_means = die_means.merge(ds, on=DIE_KEYS, how="left")
                m = sub.merge(die_means, on=DIE_KEYS, how="left")
            else:
                placed = _on_grid(g, sp, grid, warnings)
                if placed is None:
                    continue
                sp, cells = placed
                pos = spec_positions(sp, n, len(cells))
                p = pos[sub[ORD].to_numpy()]
                # position -1 (outside the series) picks the trailing -1
                cell_r = np.array([c[0] for c in cells] + [-1], dtype=np.int64)
                cell_c = np.array([c[1] for c in cells] + [-1], dtype=np.int64)
                sub[ROW] = cell_r[p]
                sub[COL] = cell_c[p]
                if cell_means is None:
                    gb = pts.loc[(pts[ROW] >= 0) & (pts[COL] >= 0)].groupby(DIE_KEYS + [ROW, COL], observed=True)
                    cell_means = gb[g.features].mean()
                    cell_means[SITE] = gb[SITE].min()
                    cell_means = cell_means.reset_index()
                m = sub.merge(cell_means, on=DIE_KEYS + [ROW, COL], how="left")
            r = m["_r"].to_numpy()
            for f in g.features:
                if f in values:
                    values[f][r] = m[f].to_numpy(dtype=np.float64)
            s = pd.to_numeric(m[SITE]).fillna(-1).to_numpy().astype(np.int64)
            gsite[r] = s
        group_sites.append(gsite)

    if group_sites:
        site = group_sites[0]  # the anchor: groups are ordered by size, largest first
        conflict = np.zeros(N, dtype=bool)
        for gs in group_sites[1:]:
            conflict |= (site >= 0) & (gs >= 0) & (gs != site)
        n_conflicts = int(conflict.sum())
    else:
        n_conflicts = 0
    for g in unaligned:  # D-31: the site's value (site) or the site's mean (site_mean)
        how = "site" if g.layout == "site" else "site_mean"
        got = _site_join(sem, g, t, site, single_how)
        for f in g.features:
            if f in values:
                values[f] = got[f]
        warnings.append(_site_words(g, single_how if how == "site_mean" else "value"))
    enters, ginfo = _enters_report(groups, {g.key for g in aligned}, alignments, wafer_alignments, out_features)
    out = pd.DataFrame({LOTID: t[LOTID].to_numpy(), WAFERID: t[WAFERID].to_numpy(),
                        XINDEX: t[XINDEX].to_numpy(dtype=np.int64), YINDEX: t[YINDEX].to_numpy(dtype=np.int64),
                        STRUCTURE: t[STRUCTURE].astype(str).to_numpy(), ORD: t[ORD].to_numpy(dtype=np.int64),
                        SITE: site, TEM: t[TEM].to_numpy(dtype=np.float64)}, columns=TABLE_KEYS)
    for f in out_features:
        out[f] = values[f]
    if len(t) and len(sem):
        sem_dies = sem[DIE_KEYS].drop_duplicates()
        n_out = len(t[DIE_KEYS].drop_duplicates().merge(sem_dies, on=DIE_KEYS, how="left", indicator=True)
                    .query("_merge == 'left_only'"))
        if n_out:
            warnings.append("%d TEM die(s) have no SEM row; their features are empty." % n_out)
    report = {
        "n_rows": int(len(out)),
        "n_dies": int(len(out[DIE_KEYS].drop_duplicates())) if len(out) else 0,
        "n_wafers": int(len(out[[LOTID, WAFERID]].drop_duplicates())) if len(out) else 0,
        "missing": {f: (float(np.isnan(values[f]).mean()) if N else 0.0) for f in out_features},
        "unaligned_groups": [g.name for g in unaligned],  # D-31: entered as site values or site means
        "site_conflicts": n_conflicts,
        "warnings": warnings,
        "enters": enters,
        "groups": ginfo,
    }
    _tem_report(out, report, tem_given=True)
    return ModelTable(df=out, features=out_features, target=TEM, level="STR", report=report)


def join_site_features(table: pd.DataFrame, site_features: pd.DataFrame) -> pd.DataFrame:
    out = table.copy()
    if site_features is None:
        return out
    missing = [k for k in SITE_KEYS if k not in site_features.columns]
    if missing:
        raise DataError("The image features have no %s column." % ", ".join(missing))
    sf = site_features.copy()
    sf[LOTID] = sf[LOTID].astype(str)
    sf[WAFERID] = sf[WAFERID].astype(str)
    sf[SITE] = pd.to_numeric(sf[SITE], errors="coerce").fillna(-1).astype(np.int64)
    extra = [c for c in sf.columns if c not in SITE_KEYS]
    if sf.duplicated(SITE_KEYS).any():
        num = [c for c in extra if pd.api.types.is_numeric_dtype(sf[c])]
        sf = sf.groupby(SITE_KEYS, as_index=False, observed=True)[num].mean()
        extra = num
    clash = [c for c in extra if c in out.columns]
    if clash:
        sf = sf.rename(columns={c: c + "_img" for c in clash})
    if len(out) == 0:
        for c in sf.columns:
            if c not in SITE_KEYS:
                out[c] = pd.Series([], dtype=sf[c].dtype)
        return out
    keys = out[SITE_KEYS].copy()
    keys[LOTID] = keys[LOTID].astype(str)
    keys[WAFERID] = keys[WAFERID].astype(str)
    keys[SITE] = pd.to_numeric(keys[SITE], errors="coerce").fillna(-1).astype(np.int64)
    joined = keys.merge(sf, on=SITE_KEYS, how="left")
    for c in sf.columns:
        if c not in SITE_KEYS:
            out[c] = joined[c].to_numpy()
    return out


# ------------------------------------------------------------------------------- two levels (D-12)

class _GroupData(object):
    """One location group's points on its own grid; cell means and die aggregates computed once."""

    def __init__(self, sem: pd.DataFrame, g, tol_x: Optional[float], tol_y: Optional[float]):
        self.g = g
        self.pts, self.grid = position_grid(_sem_points(sem, g, [SITE]), tol_x, tol_y)
        self._cells = None
        self._dies = {}

    def cell_means(self) -> pd.DataFrame:
        if self._cells is None:
            p = self.pts
            gb = p.loc[(p[ROW] >= 0) & (p[COL] >= 0)].groupby(DIE_KEYS + [ROW, COL], observed=True)
            cm = gb[list(self.g.features)].mean()
            cm[SITE] = gb[SITE].min()
            self._cells = cm.reset_index()
        return self._cells

    def die_means(self, how: str) -> pd.DataFrame:
        if how not in self._dies:
            dm = die_aggregate(self.pts, self.g.features, how)
            ds = self.pts.groupby(DIE_KEYS, observed=True)[SITE].min().rename(SITE).reset_index()
            self._dies[how] = dm.merge(ds, on=DIE_KEYS, how="left")
        return self._dies[how]


def _prep_sem(df: pd.DataFrame, features: Sequence[str]):
    features = [f for f in features if f in df.columns]
    sem = df
    if len(sem) and (XLOCAL not in sem.columns or YLOCAL not in sem.columns):
        sem, _ = add_local_coords(sem)
    if len(sem):
        sem = _norm(sem)
        if SITE not in sem.columns:
            sem[SITE] = -1
        sem[SITE] = pd.to_numeric(sem[SITE], errors="coerce").fillna(-1).astype(np.int64)
    groups = location_groups(sem, features) if len(sem) else []
    return sem, features, groups


def _prep_tem(tem: Optional[pd.DataFrame]):
    """(sorted long TEM or None, structure count n = max ORD + 1 as build_model_table uses, ORD -> name)."""
    if tem is None:
        return None, 0, {}
    for c in DIE_KEYS + [ORD, TEM]:
        if c not in tem.columns:
            raise DataError("The TEM values have no %s column." % c)
    t = _norm(tem)
    if STRUCTURE not in t.columns:
        t[STRUCTURE] = ["T%d" % (int(o) + 1) for o in t[ORD]]
    t[ORD] = pd.to_numeric(t[ORD]).astype(np.int64)
    t[TEM] = pd.to_numeric(t[TEM], errors="coerce").astype(np.float64)
    t = t.loc[np.isfinite(t[TEM].to_numpy())]
    t = t.sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
    n = int(t[ORD].max()) + 1 if len(t) else 0
    names = {}
    for i, s in enumerate(getattr(tem, "attrs", {}).get("structures") or []):
        names[i] = str(s)
    for o, s in t.drop_duplicates(ORD)[[ORD, STRUCTURE]].itertuples(index=False, name=None):
        names.setdefault(int(o), str(s))
    return t, n, names


def _spec_of(key: str, wafer: Tuple[str, str], alignments, wafer_alignments) -> Optional[AlignmentSpec]:
    return wafer_alignments.get(wafer, {}).get(key, alignments.get(key))


def _by_spec(key: str, wafers, alignments, wafer_alignments) -> List[Tuple[AlignmentSpec, List[Tuple[str, str]]]]:
    """(spec, its wafers) per distinct spec, anchor included (E-140: two specs with the same numbers from
    two grids can name different structures), in the wafers' order."""
    out = {}
    order = []
    for w in wafers:
        sp = _spec_of(key, w, alignments, wafer_alignments)
        if sp is None:
            continue
        k = sp.to_json()
        if k not in out:
            out[k] = (sp, [])
            order.append(k)
        out[k][1].append(w)
    return [out[k] for k in order]


def _n_for(sp: AlignmentSpec, n: int, m: int) -> int:
    """The structure count a spec is read with: the TEM dataset's; without TEM, the series from the
    offset to its end (exact for a forward spec, a guess for a reversed one)."""
    return int(n) if n > 0 else max(m - int(sp.offset), 1)


def _ordinal(sp: AlignmentSpec, p: np.ndarray, n: int) -> np.ndarray:
    """The TEM ordinal a spec gives series position p (the inverse of spec_positions; may fall outside)."""
    i = np.asarray(p, dtype=np.int64) - int(sp.offset)
    return (n - 1 - i) if sp.reverse else i


def _wafer_mask(frame: pd.DataFrame, wafers) -> np.ndarray:
    lab = (frame[LOTID].astype(str) + "|" + frame[WAFERID].astype(str)).to_numpy()
    return np.isin(lab, ["%s|%s" % w for w in wafers])


def _die_sites(sem: pd.DataFrame, dies: pd.DataFrame) -> np.ndarray:
    """Each die's site: its most frequent non-negative SITE (the smaller on a tie), else -1."""
    if len(dies) == 0 or len(sem) == 0:
        return np.full(len(dies), -1, dtype=np.int64)
    s = sem.loc[sem[SITE] >= 0, DIE_KEYS + [SITE]]
    if len(s) == 0:
        return np.full(len(dies), -1, dtype=np.int64)
    cnt = s.groupby(DIE_KEYS + [SITE], observed=True).size().rename("_n").reset_index()
    cnt = cnt.sort_values(DIE_KEYS + ["_n", SITE], ascending=[True] * 4 + [False, True], kind="mergesort")
    top = cnt.drop_duplicates(DIE_KEYS)
    m = dies.merge(top[DIE_KEYS + [SITE]], on=DIE_KEYS, how="left")
    return pd.to_numeric(m[SITE]).fillna(-1).to_numpy().astype(np.int64)


def _tem_without_sem(t: Optional[pd.DataFrame], sem: pd.DataFrame, what: str) -> List[str]:
    if t is None or len(t) == 0 or len(sem) == 0:
        return []
    n_out = len(t[DIE_KEYS].drop_duplicates().merge(sem[DIE_KEYS].drop_duplicates(), on=DIE_KEYS, how="left",
                                                    indicator=True).query("_merge == 'left_only'"))
    return ["%d TEM die(s) have no SEM row; %s." % (n_out, what)] if n_out else []


def build_die_table(df: pd.DataFrame, features: Sequence[str], tem: Optional[pd.DataFrame],
                    die_features: str = "all",
                    alignments: Optional[Dict[str, AlignmentSpec]] = None,
                    wafer_alignments: Optional[Dict[Tuple[str, str], Dict[str, AlignmentSpec]]] = None,
                    how: str = "mean", tol_x: Optional[float] = None,
                    tol_y: Optional[float] = None) -> ModelTable:
    """DIE level (contracts 1.6, Two levels): one row per die of `df`, with or without TEM."""
    check_one_carearea(df, features, "build_die_table")  # D-27
    if die_features not in ("all", "aligned"):
        raise DataError("die_features is 'all' or 'aligned', not %r." % (die_features,))
    if how not in AGG_HOWS:
        raise DataError("Unknown aggregate %r (one of %s)." % (how, ", ".join(AGG_HOWS)))
    alignments = dict(alignments or {})
    wafer_alignments = dict(wafer_alignments or {})
    t, n, _names = _prep_tem(tem)
    sem, features, groups = _prep_sem(df, features)
    present = [f for f in features if any(f in g.features for g in groups)]
    warnings = [n for g in groups for n in g.notes]   # D-35: a feature's empty cells in its group
    if len(sem):
        base = die_aggregate(sem, present, how).reset_index(drop=True)
    else:
        base = pd.DataFrame({c: pd.Series([], dtype=object if c in (LOTID, WAFERID) else np.int64)
                             for c in DIE_KEYS})
        for f in present:
            base[f] = pd.Series([], dtype=np.float64)
    dies = base[DIE_KEYS].copy()
    D = len(dies)
    wafers = list(dies[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None))

    unaligned = []
    if die_features == "aligned" and D:
        for g in groups:
            specs = _by_spec(g.key, wafers, alignments, wafer_alignments)
            if not specs:
                unaligned.append(g)
                continue
            if g.kind == "single":
                continue  # the aggregate over every position is the group's one position
            gd = None
            for sp, ws in specs:
                if sp.kind == "die":
                    continue
                if gd is None:
                    gd = _GroupData(sem, g, tol_x, tol_y)
                rows = np.flatnonzero(_wafer_mask(dies, ws))
                placed = _on_grid(g, sp, gd.grid, warnings)
                if placed is None:
                    for f in g.features:
                        if f in base.columns:
                            base.loc[rows, f] = np.nan
                    continue
                sp, cells = placed
                m = len(cells)
                nsp = _n_for(sp, n, m)
                pos = spec_positions(sp, nsp, m)
                cr = np.array([c[0] for c in cells] + [-1], dtype=np.int64)
                cc = np.array([c[1] for c in cells] + [-1], dtype=np.int64)
                dsub = dies.iloc[rows]
                # the dies with TEM: the ordinals they have; the dies without: every ordinal of the dataset
                if t is not None and len(t):
                    tw = t.loc[_wafer_mask(t, ws), DIE_KEYS + [ORD]]
                    tw = tw.merge(dsub, on=DIE_KEYS, how="inner")
                else:
                    tw = pd.DataFrame({c: [] for c in DIE_KEYS + [ORD]})
                have = tw[DIE_KEYS].drop_duplicates()
                rest = dsub.merge(have, on=DIE_KEYS, how="left", indicator=True)
                rest = rest.loc[rest["_merge"] == "left_only", DIE_KEYS]
                k = len(rest)
                cross = pd.DataFrame({c: np.repeat(rest[c].to_numpy(), nsp) for c in DIE_KEYS})
                cross[ORD] = np.tile(np.arange(nsp, dtype=np.int64), k)
                pairs = pd.concat([tw.astype({ORD: np.int64}), cross], ignore_index=True)
                o = pairs[ORD].to_numpy(dtype=np.int64)
                p = np.where((o >= 0) & (o < nsp), pos[np.clip(o, 0, max(nsp - 1, 0))], -1)
                pairs[ROW] = cr[p]
                pairs[COL] = cc[p]
                pairs = pairs.loc[p >= 0]
                for c in (XINDEX, YINDEX):
                    pairs[c] = pairs[c].astype(np.int64)
                mm = pairs.merge(gd.cell_means(), on=DIE_KEYS + [ROW, COL], how="inner")
                agg = mm.groupby(DIE_KEYS, observed=True)[list(g.features)].agg(how).reset_index()
                at = dsub.reset_index().merge(agg, on=DIE_KEYS, how="left")
                for f in g.features:
                    if f in base.columns:
                        base.loc[at["index"].to_numpy(), f] = at[f].to_numpy(dtype=np.float64)
        if unaligned:
            warnings.append("Location group%s without an alignment use every position of the die: %s."
                            % ("s" if len(unaligned) > 1 else "", ", ".join(g.name for g in unaligned)))

    tem_mean = np.full(D, np.nan)
    n_tem = np.zeros(D, dtype=np.int64)
    if t is not None and len(t) and D:
        st = t.groupby(DIE_KEYS, observed=True)[TEM].agg(["mean", "count"]).reset_index()
        m = dies.merge(st, on=DIE_KEYS, how="left")
        tem_mean = m["mean"].to_numpy(dtype=np.float64)
        n_tem = m["count"].fillna(0).to_numpy().astype(np.int64)
    out = pd.DataFrame({LOTID: dies[LOTID].astype(str).to_numpy(), WAFERID: dies[WAFERID].astype(str).to_numpy(),
                        XINDEX: dies[XINDEX].to_numpy(dtype=np.int64), YINDEX: dies[YINDEX].to_numpy(dtype=np.int64),
                        STRUCTURE: np.full(D, "", dtype=object), ORD: np.full(D, -1, dtype=np.int64),
                        SITE: _die_sites(sem, dies), TEM: tem_mean, N_TEM: n_tem},
                       columns=TABLE_KEYS + [N_TEM])
    for f in present:
        out[f] = base[f].to_numpy(dtype=np.float64)
    warnings += _tem_without_sem(t, sem, "they are not in the DIE table")
    # D-31: every feature is a die aggregate here; 'aligned' takes the paired positions of aligned groups
    akeys = set()
    if die_features == "aligned":
        akeys = {g.key for g in groups if g not in unaligned}
    enters, ginfo = _enters_report(groups, akeys, alignments, wafer_alignments, present)
    report = {
        "enters": enters,
        "groups": ginfo,
        "n_rows": int(D),
        "n_dies": int(D),
        "n_wafers": int(len(wafers)),
        "missing": {f: (float(np.isnan(out[f].to_numpy()).mean()) if D else 0.0) for f in present},
        "unaligned_groups": [g.name for g in unaligned],
        "site_conflicts": 0,
        "warnings": warnings,
        "die_features": die_features,
    }
    _tem_report(out, report, tem_given=tem is not None)
    return ModelTable(df=out, features=present, target=TEM, level="DIE", report=report)


def build_predict_table(df: pd.DataFrame, features: Sequence[str],
                        alignments: Dict[str, AlignmentSpec],
                        wafer_alignments: Optional[Dict[Tuple[str, str], Dict[str, AlignmentSpec]]] = None,
                        positions: str = "series", tem: Optional[pd.DataFrame] = None,
                        tol_x: Optional[float] = None, tol_y: Optional[float] = None,
                        single_how: str = "mean") -> ModelTable:
    """The STR-level rows of every die, for applying a model (contracts 1.6, Two levels)."""
    check_one_carearea(df, features, "build_predict_table")  # D-27
    if positions not in ("series", "all"):
        raise DataError("positions is 'series' or 'all', not %r." % (positions,))
    alignments = dict(alignments or {})
    wafer_alignments = dict(wafer_alignments or {})
    t, n, names = _prep_tem(tem)
    sem, features, groups = _prep_sem(df, features)
    warnings = [n for g in groups for n in g.notes]   # D-35: a feature's empty cells in its group
    aligned = [g for g in groups if g.key in alignments or any(g.key in d for d in wafer_alignments.values())]
    akeys = {g.key for g in aligned}
    unaligned = [g for g in groups if g.key not in akeys]
    _need_anchor(groups, aligned, "build_predict_table")
    out_features = [f for f in features if any(f in g.features for g in groups)]  # D-31
    if len(sem):
        dies = sem[DIE_KEYS].drop_duplicates().sort_values(DIE_KEYS).reset_index(drop=True)
    else:
        dies = pd.DataFrame({c: [] for c in DIE_KEYS})
    wafers = list(dies[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None))
    data = {g.key: _GroupData(sem, g, tol_x, tol_y) for g in aligned}

    parts = []
    anchor = aligned[0] if aligned else None
    if anchor is None and groups:
        warnings.append("No location group has an alignment: there is nothing to predict along.")
    if anchor is not None:
        ad = data[anchor.key]
        specs = _by_spec(anchor.key, wafers, alignments, wafer_alignments)
        lacking = [w for w in wafers if not any(w in ws for _sp, ws in specs)]
        if lacking:
            warnings.append("%d wafer(s) have no alignment for %s and give no rows: %s."
                            % (len(lacking), anchor.name, ", ".join("%s/%s" % w for w in lacking[:10])))
        for sp, ws in specs:
            dsub = dies.loc[_wafer_mask(dies, ws)]
            k = len(dsub)
            if anchor.kind == "single" or sp.kind == "die":
                oo = np.arange(n, dtype=np.int64) if n > 0 else np.array([-1], dtype=np.int64)
                on = oo >= 0
                rr = np.full(len(oo), -1, dtype=np.int64)
                cc = rr.copy()
                xl = np.full(len(oo), np.nan)
                yl = xl.copy()
                nsp = n
            else:
                placed = _on_grid(anchor, sp, ad.grid, warnings)
                if placed is None:
                    continue
                sp, cells = placed
                m = len(cells)
                nsp = _n_for(sp, n, m)
                sr = np.array([c[0] for c in cells], dtype=np.int64)
                sc = np.array([c[1] for c in cells], dtype=np.int64)
                ordp = _ordinal(sp, np.arange(m), nsp)
                if positions == "series":
                    rr, cc, oo, on = sr, sc, ordp, np.ones(m, dtype=bool)
                else:
                    gcells = ad.grid.cells
                    rr = gcells[ROW].to_numpy(dtype=np.int64)
                    cc = gcells[COL].to_numpy(dtype=np.int64)
                    width = max(ad.grid.n_cols, 1)
                    at = pd.Index(sr * width + sc).get_indexer(rr * width + cc)
                    on = at >= 0
                    oo = np.where(on, ordp[np.clip(at, 0, None)], -1)
                xl = np.asarray(ad.grid.col_centers, dtype=np.float64)[cc]
                yl = np.asarray(ad.grid.row_centers, dtype=np.float64)[rr]
            P = len(oo)
            part = pd.DataFrame({c: np.repeat(dsub[c].to_numpy(), P) for c in DIE_KEYS})
            part[ORD] = np.tile(oo, k)
            part[ROW] = np.tile(rr, k)
            part[COL] = np.tile(cc, k)
            part[XLOCAL] = np.tile(xl, k)
            part[YLOCAL] = np.tile(yl, k)
            part["_on"] = np.tile(on, k)
            part["_n"] = nsp
            parts.append(part)
    if parts:
        rows = pd.concat(parts, ignore_index=True).sort_values(DIE_KEYS, kind="mergesort").reset_index(drop=True)
    else:
        rows = pd.DataFrame({c: pd.Series([], dtype=object if c in (LOTID, WAFERID) else np.int64)
                             for c in DIE_KEYS + [ORD, ROW, COL]})
        rows[XLOCAL] = pd.Series([], dtype=np.float64)
        rows[YLOCAL] = pd.Series([], dtype=np.float64)
        rows["_on"] = pd.Series([], dtype=bool)
        rows["_n"] = pd.Series([], dtype=np.int64)
    N = len(rows)
    on_all = rows["_on"].to_numpy(dtype=bool)
    ordv = rows[ORD].to_numpy(dtype=np.int64)
    n_rows_spec = rows["_n"].to_numpy(dtype=np.int64)

    values = {f: np.full(N, np.nan) for f in out_features}
    group_sites = []
    for g in aligned:
        gd = data[g.key]
        gsite = np.full(N, -1, dtype=np.int64)
        for sp, ws in _by_spec(g.key, wafers, alignments, wafer_alignments):
            sel = _wafer_mask(rows, ws) if N else np.zeros(0, dtype=bool)
            if not sel.any():
                continue
            idx = np.flatnonzero(sel)
            sub = rows.loc[sel, DIE_KEYS].copy()
            sub["_r"] = idx
            if g.kind == "single" or sp.kind == "die":
                mm = sub.merge(gd.die_means(single_how), on=DIE_KEYS, how="left")
            elif g is anchor:
                sub[ROW] = rows[ROW].to_numpy()[idx]
                sub[COL] = rows[COL].to_numpy()[idx]
                mm = sub.merge(gd.cell_means(), on=DIE_KEYS + [ROW, COL], how="left")
            else:
                placed = _on_grid(g, sp, gd.grid, warnings)
                if placed is None:
                    continue
                sp, cells = placed
                mg = len(cells)
                cr = np.array([c[0] for c in cells] + [-1], dtype=np.int64)
                cc = np.array([c[1] for c in cells] + [-1], dtype=np.int64)
                j = ordv[idx]
                ng = np.where(n_rows_spec[idx] > 0, n_rows_spec[idx], _n_for(sp, n, mg))
                i = (ng - 1 - j) if sp.reverse else j
                p = i + int(sp.offset)
                ok = on_all[idx] & (j >= 0) & (j < ng) & (p >= 0) & (p < mg)
                p = np.where(ok, p, -1)
                sub[ROW] = cr[p]
                sub[COL] = cc[p]
                mm = sub.merge(gd.cell_means(), on=DIE_KEYS + [ROW, COL], how="left")
            r = mm["_r"].to_numpy()
            for f in g.features:
                if f in values:
                    values[f][r] = mm[f].to_numpy(dtype=np.float64)
            gsite[r] = pd.to_numeric(mm[SITE]).fillna(-1).to_numpy().astype(np.int64)
        group_sites.append(gsite)

    if group_sites:
        site = group_sites[0]
        conflict = np.zeros(N, dtype=bool)
        for gs in group_sites[1:]:
            conflict |= (site >= 0) & (gs >= 0) & (gs != site)
        n_conflicts = int(conflict.sum())
    else:
        site = np.full(N, -1, dtype=np.int64)
        n_conflicts = 0
    for g in unaligned:  # D-31: the same rule as build_model_table, so a model meets what it was trained on
        got = _site_join(sem, g, rows, site, single_how)
        for f in g.features:
            if f in values:
                values[f] = got[f]
        warnings.append(_site_words(g, single_how if g.layout != "site" else "value"))
    enters, ginfo = _enters_report(groups, akeys, alignments, wafer_alignments, out_features)

    tem_v = np.full(N, np.nan)
    struct = np.full(N, "", dtype=object)
    if t is not None and N:
        has = on_all & (ordv >= 0) & (ordv < n)
        if has.any():
            key = rows.loc[has, DIE_KEYS + [ORD]].copy()
            key["_r"] = np.flatnonzero(has)
            tv = t.groupby(DIE_KEYS + [ORD], as_index=False, observed=True)[TEM].mean()
            mm = key.merge(tv, on=DIE_KEYS + [ORD], how="left")
            tem_v[mm["_r"].to_numpy()] = mm[TEM].to_numpy(dtype=np.float64)
            struct[has] = [names.get(int(o), "") for o in ordv[has]]

    out = pd.DataFrame({LOTID: rows[LOTID].astype(str).to_numpy(), WAFERID: rows[WAFERID].astype(str).to_numpy(),
                        XINDEX: rows[XINDEX].to_numpy(dtype=np.int64), YINDEX: rows[YINDEX].to_numpy(dtype=np.int64),
                        STRUCTURE: struct, ORD: ordv, SITE: site, TEM: tem_v,
                        ROW: rows[ROW].to_numpy(dtype=np.int64), COL: rows[COL].to_numpy(dtype=np.int64),
                        XLOCAL: rows[XLOCAL].to_numpy(dtype=np.float64),
                        YLOCAL: rows[YLOCAL].to_numpy(dtype=np.float64)},
                       columns=TABLE_KEYS + [ROW, COL, XLOCAL, YLOCAL])
    for f in out_features:
        out[f] = values[f]
    warnings += _tem_without_sem(t, sem, "they have no rows here")
    report = {
        "enters": enters,
        "groups": ginfo,
        "n_rows": int(N),
        "n_dies": int(len(out[DIE_KEYS].drop_duplicates())) if N else 0,
        "n_wafers": int(len(out[[LOTID, WAFERID]].drop_duplicates())) if N else 0,
        "missing": {f: (float(np.isnan(values[f]).mean()) if N else 0.0) for f in out_features},
        "unaligned_groups": [g.name for g in unaligned],
        "site_conflicts": n_conflicts,
        "warnings": warnings,
        "positions": positions,
    }
    _tem_report(out, report, tem_given=tem is not None)
    return ModelTable(df=out, features=out_features, target=TEM, level="STR", report=report)
