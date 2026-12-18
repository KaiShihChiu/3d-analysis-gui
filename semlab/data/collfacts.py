"""Facts of a whole collection for the alignment (W3-data-align-facts).

What the alignment search and suggest_main_feature read from every die of a collection is small: the stack's die
pitch and local shift (add_local_coords), its location groups, and each feature's and each group's position grid.
With the lower bound of each grid cluster per axis, any point of the collection gets the ROW and COL the whole
stack's grid gives it (`np.searchsorted` on the bounds: a cluster of `cluster_1d` is every value from its lowest
up to the next cluster's lowest), and its XLOCAL / YLOCAL by the same operations add_local_coords runs on the
whole stack. So the rows of a few dies (a `dies=` load) give the same search, the same chance level (its number
of candidates comes from the grid) and the same suggestions as every row.

`Workspace.collection_facts` builds and keeps them (cache/tables/facts/collection.<hash>.pkl)."""
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from .align import ONE_CELL
from .features import (LAYOUTS_ATTR, DiePitch, LocationGroup, PositionGrid, _local_numbers, _location_groups,
                       feature_points, features_in_carearea, is_layout_note, position_grid)
from .rows import WHERE_ATTR, carried_where, rows_words, where_of
from .schema import (CAREAREA, COL, DIE_KEYS, LOTID, ROW, SITE, SOURCE, SOURCEID, WAFERID, WAFERXREL, WAFERYREL,
                     XINDEX, XLOCAL, YINDEX, YLOCAL)

# A new field or another meaning moves it: an older file is never used, it is built again.
COLLECTION_FACTS_VERSION = "8"   # 8 (W11-data-mixed-units, E-594): `unit_scale`, the factor each member's positions were
#                                  multiplied by to compare csv written in different units (um and mm) in one unit
#                                  7 (W8-data-pos-features, D-50 part C): the image features at the positions ride
#                                  as the moves do (schema.is_position_feature), a csv's own column so spelled too
#                                  6 (W8-data-refined-store, D-53): IMG_DX / IMG_DY ride on the group of their
#                                  positions (features.is_rider): a csv holding such columns groups them otherwise
#                                  2 (W3-data-collection-plan): union, roles, n_members, files, n_dropped,
#                                  source_names, drop_wafers (what predicting one csv at a time needs)
#                                  3 (W5-data-wafer-by): wafer_by (D-41, D-45; also in the file's name)
#                                  4 (W6-data-sample): a group's notes and `warnings` may hold the layouts note
#                                  (features.LAYOUTS_DIFFER); the grids follow GAP_RULE 2 (also in the name)
#                                  5 (W6-data-scope-rows, D-48): `where`, the condition the facts were built
#                                  under ([] for every row; also in the file's name when there is one)


def _bounds(values: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """The lowest value of each cluster (labels 0..k-1 ascend with the value; -1 is no cluster)."""
    ok = labels >= 0
    k = int(labels[ok].max()) + 1 if ok.any() else 0
    lo = np.full(k, np.inf)
    if k:
        np.minimum.at(lo, labels[ok], values[ok])
    return lo


def _label(values: np.ndarray, lo: np.ndarray) -> np.ndarray:
    """The cluster of each value: the last bound at or under it; -1 for NaN (as cluster_1d)."""
    lab = np.searchsorted(lo, values, side="right") - 1
    return np.where(np.isfinite(values), lab, -1).astype(np.int64)


class CollectionFacts(object):
    """The whole collection's facts in one care area (contracts 1.8, W3-data-align-facts).

    - `features`: the collection load's feature list (decided on the whole members); `filled`: those with a
      value on the stack (features_in_carearea), in that order;
    - `groups`: location_groups of the whole stack on `filled` (D-25, D-35; notes included);
    - `pitch`, `shift`: add_local_coords' die pitch on the whole stack and the minimum it took off each axis;
    - per feature of `filled`, and per group: the PositionGrid of the whole stack's points (automatic
      tolerances; a site-average group also with ONE_CELL, as suggest_main_feature reads it) and its clusters'
      lower bounds per axis;
    - `dies`: every die of the stack (LOTID, WAFERID, XINDEX, YINDEX, SOURCEID, SOURCE), in stack order;
    - `n_rows`, `n_site_rows` (distinct die and site), `warnings`, `sources`, `careareas`, `meta` (the load's
      meta columns), `int_columns` (the key columns the load makes int64), `carearea`, `key` (the file name);
    - for predicting one csv at a time (W3-data-collection-plan, `CollectionPlan`): `union` (the feature list
      before the care area's D-31 cut), `roles` (the first member's), `n_members` (the collection's members),
      and per member that loads (dataset id ->): `files` (its file stamp), `n_dropped` (its dropped rows),
      `drop_wafers` (the (LOTID, WAFERID) the wafer rules leave out of it); `source_names` merged over them;
    - `unit_scale` (W11-data-mixed-units, E-594): {dataset id: factor} of the members whose csv is written in a larger
      unit than the finest of the collection (mm among um: 1000); the stack holds their WAFERXREL, WAFERYREL
      and WAFERRADIUS (and IMG_DX, IMG_DY) multiplied by it, so every position of the collection is in one unit; {} when
      the units agree or cannot be told;
    - `where` (D-48): the condition the facts were built under (`rows.where_key`; [] for every row). Built under one,
      every number above is that of the rows it keeps (`load_sem_collection(..., where=)`), the condition applied
      before anything is computed, as the care area is; `feature_grid` and `group_points` refuse rows read under
      another one, and their points carry it (`rows.WHERE_ATTR`)."""

    def __init__(self) -> None:
        self.version = COLLECTION_FACTS_VERSION
        self.key = ""
        self.carearea = None            # type: Optional[str]
        self.features = []              # type: List[str]
        self.filled = []                # type: List[str]
        self.groups = []                # type: List[LocationGroup]
        self.pitch = DiePitch(0.0, 0.0, True)
        self.shift = (None, None)       # type: Tuple[Optional[float], Optional[float]]
        self._feature_grids = {}        # type: Dict[str, Tuple[PositionGrid, np.ndarray, np.ndarray]]
        self._group_grids = {}          # type: Dict[str, Tuple[PositionGrid, np.ndarray, np.ndarray]]
        self._site_grids = {}           # type: Dict[str, Tuple[PositionGrid, np.ndarray, np.ndarray]]
        self.dies = pd.DataFrame()
        self.n_rows = 0
        self.n_site_rows = 0
        self.warnings = []              # type: List[str]
        self.sources = []               # type: List[Tuple[int, str]]
        self.careareas = []             # type: List[str]
        self.meta = []                  # type: List[str]
        self.int_columns = []           # type: List[str]
        self.union = []                 # type: List[str]
        self.roles = None               # type: Any
        self.n_members = 0
        self.files = {}                 # type: Dict[int, Tuple[str, int, int]]
        self.n_dropped = {}             # type: Dict[int, int]
        self.source_names = {}          # type: Dict[str, str]
        self.drop_wafers = {}           # type: Dict[int, Set[Tuple[str, str]]]
        self.wafer_by = "dataset"       # what a wafer of the collection is (D-41, D-45): 'dataset' or 'ids'
        self.where = []                 # type: list   the condition the facts were built under (D-48)
        self.unit_scale = {}            # type: Dict[int, float]   dataset id -> factor on its WAFERXREL/YREL/RADIUS (E-594)

    # ------------------------------------------------------------------------------------------ reading
    def local(self, df: pd.DataFrame) -> pd.DataFrame:
        """A copy of `df` with the XLOCAL / YLOCAL the whole stack gives its rows (add_local_coords' operations
        with the stack's pitch and shift: the same numbers, bit for bit)."""
        out = df.copy()
        for c, i, p, s, name in ((WAFERXREL, XINDEX, self.pitch.pitch_x, self.shift[0], XLOCAL),
                                 (WAFERYREL, YINDEX, self.pitch.pitch_y, self.shift[1], YLOCAL)):
            if not len(out):
                out[name] = pd.Series([], dtype=np.float64)
                continue
            v = out[c].to_numpy(dtype=np.float64) - p * out[i].to_numpy(dtype=np.float64)
            out[name] = v - s if s is not None else v
        return out

    def layout_note(self, feature: Optional[str] = None, group_key: Optional[str] = None) -> str:
        """The note of the group (or of the group holding `feature`) whose csv read different grids (W6-data-sample,
        features.LAYOUTS_DIFFER), else ""."""
        for g in self.groups:
            if (group_key is not None and g.key == group_key) or (feature is not None and feature in g.features):
                for n in getattr(g, "notes", None) or []:
                    if is_layout_note(n):
                        return n
        return ""

    def _with_note(self, out: Tuple[pd.DataFrame, PositionGrid], note: str) -> Tuple[pd.DataFrame, PositionGrid]:
        if note:
            out[0].attrs[LAYOUTS_ATTR] = note      # search_alignment refuses these points with the note
        # D-48: search_alignment(where=) reads it ([] for facts of every row: a search under a condition refuses
        # those points, W6-data-where-tidy)
        out[0].attrs[WHERE_ATTR] = list(self.where or [])
        return out

    def _check_rows(self, df: pd.DataFrame) -> None:
        """D-48: rows that say they were read under a condition other than the facts' are refused, ConditionError
        naming both (since W6-data-where-tidy also rows of a condition on facts of every row, the D-44 path). Rows
        that say no condition are taken as rows of the facts' own."""
        got = carried_where(df)
        if got is not None and where_of(got) != where_of(self.where or []):
            from .errors import ConditionError
            raise ConditionError("The rows were read on %s, and the collection's facts were built on %s: read both "
                                 "under one condition." % (rows_words(got), rows_words(self.where or [])))

    def grid(self, feature: str) -> PositionGrid:
        """position_grid of `feature`'s points over every die of the collection (automatic tolerances)."""
        return self._get(self._feature_grids, feature, "feature")[0]

    def group_grid(self, group_key: str, site: bool = False) -> PositionGrid:
        """A group's grid over every die (`site`: the ONE_CELL grid of a site-average group)."""
        return self._get(self._site_grids if site else self._group_grids, group_key, "group")[0]

    def feature_grid(self, df: pd.DataFrame, feature: str) -> Tuple[pd.DataFrame, PositionGrid]:
        """What `position_grid(feature_points(whole, feature))` gives on the whole stack (whole: every row with
        add_local_coords), for the rows of `df` (any rows of the collection, such as a `dies=` load): the
        points with XLOCAL, YLOCAL, ROW, COL, value, and the whole stack's grid."""
        g = self._get(self._feature_grids, feature, "feature")
        self._check_rows(df)
        pts = feature_points(self.local(df), feature)
        return self._with_note(self._labelled(pts, g), self.layout_note(feature=feature))

    def group_points(self, base: pd.DataFrame, group_key: str, site: bool = False) -> Tuple[pd.DataFrame, PositionGrid]:
        """position_grid of a group's points as on the whole stack: `base` (rows of the collection with XLOCAL
        and YLOCAL from `local`) with ROW and COL, and the group's grid."""
        g = self._get(self._site_grids if site else self._group_grids, group_key, "group")
        self._check_rows(base)
        return self._with_note(self._labelled(base, g), self.layout_note(group_key=group_key))

    @staticmethod
    def _labelled(points: pd.DataFrame, g) -> Tuple[pd.DataFrame, PositionGrid]:
        grid, lo_x, lo_y = g
        out = points.copy()
        out[ROW] = _label(points[YLOCAL].to_numpy(dtype=np.float64), lo_y)
        out[COL] = _label(points[XLOCAL].to_numpy(dtype=np.float64), lo_x)
        return out, grid

    @staticmethod
    def _get(d, key, what):
        from .errors import DataError
        if key not in d:
            raise DataError("The collection's facts have no %s %s." % (what, key))
        return d[key]

    def groups_for(self, features: Sequence[str]) -> List[LocationGroup]:
        """The collection's groups restricted to `features` (a group none of them is in is left out)."""
        import copy
        want = set(features)
        out = []
        for g in self.groups:
            fs = [f for f in g.features if f in want]
            if not fs:
                continue
            if len(fs) == len(g.features):
                out.append(g)
            else:
                h = copy.copy(g)
                h.features = fs
                out.append(h)
        return out


def build_collection_facts(lean: pd.DataFrame, features: Sequence[str]) -> CollectionFacts:
    """The facts of a stacked collection frame `lean` (load_sem_collection's rows, every row; the feature columns
    need only say where a value is): what the whole path reads, computed once."""
    f = CollectionFacts()
    f.features = list(features)
    df = lean            # the caller's frame, not used again by it: XLOCAL / YLOCAL are added in place
    if len(df):
        # add_local_coords' numbers and the minimum it takes off each axis, without a copy of the 2.4 million
        # rows (W3-data-facts-grid; the same operations, so the same numbers)
        # (die_codes reads the die keys and CAREAREA only, as on the columns add_local_coords was given)
        xl, yl, f.pitch, f.shift = _local_numbers(df, None, None)
        df[XLOCAL] = xl
        df[YLOCAL] = yl
        del xl, yl
    else:
        df[XLOCAL] = pd.Series([], dtype=np.float64)
        df[YLOCAL] = pd.Series([], dtype=np.float64)
    f.filled = features_in_carearea(df, list(features))
    # W3-data-facts-grid: location_groups labels each group's points on the grid position_grid gives them; it
    # keeps those grids (and the clusters' lowest values) instead of position_grid clustering them again
    made = {}
    f.groups = _location_groups(df, f.filled, grids=made) if len(df) and f.filled else []
    seen = {}       # the same rows give the same grid: one position_grid per distinct mask

    def grid_of(points, mask: np.ndarray, tol: Optional[float]):
        """`points`: the frame, or a callable giving it (made only for a mask not seen yet)."""
        k = (np.packbits(mask).tobytes(), tol)
        if k not in seen:
            pts, grid = position_grid(points() if callable(points) else points, tol, tol)
            seen[k] = (grid, _bounds(pts[XLOCAL].to_numpy(dtype=np.float64), pts[COL].to_numpy()),
                       _bounds(pts[YLOCAL].to_numpy(dtype=np.float64), pts[ROW].to_numpy()))
        return seen[k]

    wcols = [c for c in (WAFERXREL, WAFERYREL) if c in df.columns]
    for g in f.groups:
        mask = df[list(g.features)].notna().any(axis=1).to_numpy()
        held = {}

        def base(mask=mask, held=held):
            if "b" not in held:
                held["b"] = df.loc[mask, DIE_KEYS + wcols + [XLOCAL, YLOCAL]]
            return held["b"]
        k = (np.packbits(mask).tobytes(), None)
        if k not in seen and g.key in made:
            seen[k] = made[g.key]
        f._group_grids[g.key] = grid_of(base, mask, None)
        if g.layout == "site":
            f._site_grids[g.key] = grid_of(base, mask, ONE_CELL)
        held.clear()
    for feat in f.filled:
        mask = df[feat].notna().to_numpy()
        # W3-data-facts-grid: feature_points copies every key column (1.2 s and the build's peak at 20 csv of
        # 238,000 rows); a feature on the rows of a grid already made shares it
        f._feature_grids[feat] = grid_of(lambda feat=feat: feature_points(df, feat), mask, None)
    keys = [c for c in DIE_KEYS + [SOURCEID, SOURCE] if c in df.columns]
    d = df[keys].drop_duplicates(DIE_KEYS).reset_index(drop=True)
    for c in (LOTID, WAFERID, SOURCE):
        if c in d.columns:
            d[c] = d[c].astype(str)
    f.dies = d
    f.n_rows = int(len(df))
    if SITE in df.columns and len(df):
        f.n_site_rows = int(len(df[DIE_KEYS + [SITE]].drop_duplicates()))
    return f


class CollectionPlan(object):
    """What a collection decides on its whole members, for predicting it one csv at a time (decision D-39,
    contracts 1.6 and 1.8; W3-data-collection-plan). `Workspace.collection_plan` makes it from the collection's
    facts (no csv row is read when they are kept); `Workspace.load_sem_member(plan, dataset_id)` gives each
    member's rows as `load_sem_collection(collection_id, features, carearea=plan.carearea).df` holds them.

    - `collection_id`, `carearea` (the one care area, as normalize_carearea spells it), `n_members`;
    - `features`: the stack's features after D-31 (with a value in the care area), in the stack's order; `union`:
      before D-31; `columns`: the stack's columns before SOURCE and SOURCEID; `meta`; `roles` (the first member's);
    - `groups`: the stack's location groups (LocationGroup: key, name, features, n_rows, kind, layout, notes),
      `group_of`: feature -> its group;
    - `sources`: [(dataset id, name)] of the members that give rows, in stack order; `drop_wafers`: dataset id ->
      the (LOTID, WAFERID) the wafer rules leave out of that member; `files`, `n_dropped`: per member that loads;
      `source_names`: merged over them; `warnings`: the collection load's warnings;
    - `facts`: the CollectionFacts the plan is read from (the alignment's grids and groups: one structure);
    - `where` (D-48): the condition the plan was made under (`Workspace.collection_plan(..., where=)`; [] for every
      row): `load_sem_member(plan, ...)` then keeps the rows it keeps;
    - `labels` (D-49): {dataset id: display name} of the members that have one, read by `collection_plan` when it
      is called (not part of the facts; `Workspace.csv_labels` gives them fresh, with the wafers)."""

    def __init__(self, facts: CollectionFacts, collection_id: int) -> None:
        from .schema import KEY_COLUMNS, SRCROW
        self.facts = facts
        self.collection_id = int(collection_id)
        self.carearea = facts.carearea
        self.n_members = int(facts.n_members)
        self.features = list(facts.filled)
        self.union = list(facts.union)
        self.meta = list(facts.meta)
        self.roles = facts.roles
        gone = set(self.union) - set(self.features)
        self.columns = [c for c in list(KEY_COLUMNS) + self.union + self.meta + [SRCROW] if c not in gone]
        import copy
        self.groups = [copy.copy(g) for g in facts.groups]    # label_groups sets `label` in place
        self.group_of = {f: g for g in self.groups for f in g.features}
        self.sources = [(int(d), str(n)) for d, n in facts.sources]
        self.drop_wafers = {int(d): set(w) for d, w in facts.drop_wafers.items()}
        self.files = dict(facts.files)
        self.n_dropped = dict(facts.n_dropped)
        self.unit_scale = {int(d): float(f) for d, f in getattr(facts, "unit_scale", {}).items()}
        self.source_names = dict(facts.source_names)
        self.warnings = list(facts.warnings)
        self.wafer_by = str(getattr(facts, "wafer_by", "dataset"))
        self.where = list(getattr(facts, "where", None) or [])    # D-48: the condition the plan was made under
        self.labels = {}      # type: Dict[int, str]   # D-49: dataset id -> display name (Workspace.collection_plan)

    def __repr__(self) -> str:
        return "CollectionPlan(%d: %d csv, %d features, %d groups, care area %r)" % (
            self.collection_id, len(self.sources), len(self.features), len(self.groups), self.carearea)
