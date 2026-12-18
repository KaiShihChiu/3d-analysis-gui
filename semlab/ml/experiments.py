"""The ML experiment record: every modelling run and every image feature set, kept in the workspace
database (contracts 2.5, architecture 3 and 4).

`ExperimentStore` opens the workspace database itself, one connection per thread, and creates only its
own two tables. The csv artifacts live beside the database:

    <root>/experiments/<id>/predictions.csv, folds.csv, fold_features.csv, baselines.csv,
                            predictions_cross.csv (with a cross score), permutation.csv (when tested)
    <root>/imgfeat/<id>.csv
    <root>/combinations/<id>.csv

`artifacts_dir` is the workspace folder (<root>). When it is given as `<root>/experiments`, the store
recognises that and uses its parent as <root>, so both readings of the contract lead to the layout above.
"""
import datetime
import json
import os
import platform
import shutil
import sqlite3
import threading
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from . import expgroups
from .errors import MlError
from .imgfeat import ImageFeatureConfig, ImageFeatureResult
from .validate import ValidationResult

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS experiment (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  scheme TEXT NOT NULL, config_json TEXT NOT NULL, data_json TEXT NOT NULL,
  metrics_json TEXT NOT NULL, features_json TEXT NOT NULL, model_json TEXT NOT NULL,
  versions_json TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
  duration_s REAL NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS image_feature_set (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  config_json TEXT NOT NULL, n_images INTEGER NOT NULL, columns_json TEXT NOT NULL,
  info_json TEXT NOT NULL)""",
    # decision D-14: a combination run is an exploration, its own record, never among the experiments
    """CREATE TABLE IF NOT EXISTS combination_run (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  scheme TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'STR', config_json TEXT NOT NULL,
  combos_json TEXT NOT NULL, data_json TEXT NOT NULL, n_combinations INTEGER NOT NULL,
  sizes TEXT NOT NULL, best_rmse REAL)""",
)

# Columns read back from the csv artifacts as text, so '007' stays '007'.
_TEXT_COLUMNS = ("group", "LOTID", "WAFERID", "STRUCTURE", "CAREAREA", "feature", "path", "channel",
                 "selected", "name", "features", "kind", "pruned")

COMBINATION_RUN_COLUMNS = ["id", "name", "created_at", "scheme", "level", "n_combinations", "sizes", "best_rmse"]
_FOLD_FEATURE_COLUMNS = ["group", "feature", "selected", "rank", "coef", "coef_std"]
_BASELINE_COLUMNS = ["name", "r2", "rmse", "mae"]
CI_KEYS = ("r2_lo", "r2_hi", "rmse_lo", "rmse_hi")

LIST_COLUMNS = ["id", "name", "created_at", "scheme", "r2", "rmse", "mae", "n_rows", "n_groups",
                "n_features", "selection", "tags", "notes", "level", "cross_r2", "cross_rmse"]

# Columns added after the first schema (decision D-12); an older database gains them on open.
_ADDED_COLUMNS = (
    ("level", "TEXT NOT NULL DEFAULT 'STR'"),
    ("cross_json", "TEXT"),
)

_CROSS_COLUMNS = ["row", "group", "y", "y_pred", "residual"]


@dataclass
class ExperimentRecord:
    id: int
    name: str
    created_at: str                 # ISO 8601, local time
    scheme: str
    config: Dict[str, Any]          # ValidationConfig.to_dict()
    data: Dict[str, Any]            # what the run was fed
    metrics: Dict[str, float]
    features: List[Dict[str, Any]]  # rows of ValidationResult.selection
    model: Dict[str, Any]           # FinalModel.to_dict()
    versions: Dict[str, str]        # python, numpy, pandas, scipy, sklearn, semlab
    notes: str
    tags: List[str]
    duration_s: float
    level: str = "STR"              # 'STR' for records written before the two levels
    cross: Optional[Dict[str, Any]] = None   # level, how, metrics, warnings; None without a cross score


def _plain(o):
    """json.dumps default: numpy scalars and arrays, and anything else as its text."""
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (set, tuple)):
        return list(o)
    if hasattr(o, "to_dict"):
        return o.to_dict()
    return str(o)


def _dumps(o) -> str:
    return json.dumps(o, default=_plain)


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _clean_tags(tags: Optional[Sequence[str]]) -> List[str]:
    out = []
    for t in tags or ():
        t = str(t).replace(",", " ").strip()
        if t and t not in out:
            out.append(t)
    return out


def _versions() -> Dict[str, str]:
    import scipy
    import sklearn
    try:
        import semlab
        sem = str(getattr(semlab, "__version__", ""))
    except Exception:
        sem = ""
    return {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
            "scipy": scipy.__version__, "sklearn": sklearn.__version__, "semlab": sem}


def _write_csv(df: pd.DataFrame, path: str) -> None:
    df.to_csv(path, index=False, encoding="utf-8")


def _read_csv(path: str) -> pd.DataFrame:
    if not os.path.isfile(path):
        raise MlError("The artifact %s is missing." % path)
    header = pd.read_csv(path, nrows=0, encoding="utf-8")
    text = [c for c in header.columns if c in _TEXT_COLUMNS]
    dtype = {c: str for c in text}
    df = pd.read_csv(path, dtype=dtype, keep_default_na=False,
                     na_values={c: ["", "nan", "NaN", "NA"] for c in header.columns if c not in text},
                     encoding="utf-8")
    return df


class ExperimentStore:
    """Experiments and image feature sets of one workspace. Call from worker threads only."""

    def __init__(self, db_path: str, artifacts_dir: str) -> None:
        self.db_path = os.path.abspath(db_path)
        art = os.path.abspath(artifacts_dir)
        if os.path.basename(os.path.normpath(art)).lower() == "experiments":
            self.root = os.path.dirname(os.path.normpath(art))
            self.experiments_dir = art
        else:
            self.root = art
            self.experiments_dir = os.path.join(art, "experiments")
        self.imgfeat_dir = os.path.join(self.root, "imgfeat")
        self.artifacts_dir = art
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        os.makedirs(self.experiments_dir, exist_ok=True)
        os.makedirs(self.imgfeat_dir, exist_ok=True)
        self._local = threading.local()
        self._lock = threading.Lock()
        self._all = []   # type: List[sqlite3.Connection]
        con = self._con()
        with con:
            for stmt in _SCHEMA + expgroups.SCHEMA:
                con.execute(stmt)
            have = {r[1] for r in con.execute("PRAGMA table_info(experiment)").fetchall()}
            for name, decl in _ADDED_COLUMNS:
                if name not in have:
                    con.execute("ALTER TABLE experiment ADD COLUMN %s %s" % (name, decl))

    # ------------------------------------------------------------------------------ connections
    def _con(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            # autocommit mode: every write below is one explicit transaction or one statement
            con = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None)
            con.execute("PRAGMA busy_timeout=5000")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA foreign_keys=ON")
            self._local.con = con
            with self._lock:
                self._all.append(con)
        return con

    def close(self) -> None:
        """Close the calling thread's connection."""
        con = getattr(self._local, "con", None)
        if con is not None:
            self._local.con = None
            with self._lock:
                if con in self._all:
                    self._all.remove(con)
            con.close()

    def _exp_dir(self, exp_id: int) -> str:
        return os.path.join(self.experiments_dir, str(int(exp_id)))

    def _imgfeat_path(self, set_id: int) -> str:
        return os.path.join(self.imgfeat_dir, "%d.csv" % int(set_id))

    def _row(self, sql: str, args) -> Optional[Dict[str, Any]]:
        con = self._con()
        cur = con.execute(sql, args)
        names = [d[0] for d in cur.description]
        r = cur.fetchone()
        return None if r is None else dict(zip(names, r))

    # ------------------------------------------------------------------------------ experiments
    def save(self, name: str, result: ValidationResult, data: Dict[str, Any],
             notes: str = "", tags: Sequence[str] = ()) -> int:
        """Store one run; returns its id. The csv artifacts are written before the row commits."""
        metrics = {k: float(v) for k, v in result.metrics.items()}
        metrics["n_rows"] = float(result.n_rows)
        metrics["n_groups"] = float(result.n_groups)
        metrics["n_features_in"] = float(result.n_features_in)
        ci = getattr(result, "ci", None) or {}
        for k in CI_KEYS:
            metrics[k] = float(ci.get(k, float("nan")))
        fold_features = getattr(result, "fold_features", None)
        baselines = getattr(result, "baselines", None)
        if baselines is not None and len(baselines):
            # decision D-32: the main feature alone, the number a model is read against
            mrow = baselines[baselines["name"].astype(str).str.startswith("main_feature:")]
            if len(mrow):
                metrics["main_feature_r2"] = float(mrow["r2"].iloc[0])
                metrics["main_feature_rmse"] = float(mrow["rmse"].iloc[0])
        sel = result.selection
        features = []
        for rec in sel.to_dict(orient="records"):
            features.append({k: _plain(v) if isinstance(v, (np.generic, np.ndarray)) else v
                             for k, v in rec.items()})
        config = result.config.to_dict()
        model = result.final_model.to_dict()
        model["warnings"] = list(result.warnings)
        model["dropped_features"] = dict(result.dropped_features)
        model["worst_group"] = getattr(result, "worst_group", None)
        rc = getattr(result, "reference_check", None)
        model["reference_check"] = rc.to_dict() if rc is not None else None     # decision D-36
        level = str(getattr(result, "level", "STR") or "STR")
        cross = getattr(result, "cross", None)
        cross_json = None
        if cross is not None:
            cross_json = _dumps({"level": cross.level, "how": cross.how,
                                 "metrics": {k: float(v) for k, v in cross.metrics.items()},
                                 "warnings": list(cross.warnings),
                                 "spread": float(getattr(cross, "spread", float("nan"))),
                                 "outside": float(getattr(cross, "outside", float("nan")))})
        con = self._con()
        tmp = None
        try:
            con.execute("BEGIN IMMEDIATE")
            cur = con.execute(
                "INSERT INTO experiment (name, created_at, scheme, config_json, data_json, metrics_json,"
                " features_json, model_json, versions_json, notes, tags, duration_s, level, cross_json)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (str(name), _now(), str(result.scheme), _dumps(config), _dumps(data or {}), _dumps(metrics),
                 _dumps(features), _dumps(model), _dumps(_versions()), str(notes or ""),
                 ",".join(_clean_tags(tags)), float(result.duration_s), level, cross_json))
            exp_id = int(cur.lastrowid)
            final = self._exp_dir(exp_id)
            tmp = final + ".tmp"
            if os.path.isdir(tmp):
                shutil.rmtree(tmp)
            os.makedirs(tmp)
            _write_csv(result.predictions, os.path.join(tmp, "predictions.csv"))
            _write_csv(result.folds, os.path.join(tmp, "folds.csv"))
            if cross is not None:
                _write_csv(cross.predictions, os.path.join(tmp, "predictions_cross.csv"))
            if fold_features is not None:
                _write_csv(fold_features, os.path.join(tmp, "fold_features.csv"))
            if baselines is not None:
                _write_csv(baselines, os.path.join(tmp, "baselines.csv"))
            if os.path.isdir(final):
                shutil.rmtree(final)     # left over by an id sqlite reused
            os.replace(tmp, final)
            tmp = None
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if tmp is not None and os.path.isdir(tmp):
                shutil.rmtree(tmp, ignore_errors=True)
            raise
        return exp_id

    def list(self) -> pd.DataFrame:
        con = self._con()
        rows = con.execute("SELECT id, name, created_at, scheme, config_json, metrics_json, model_json,"
                           " tags, notes, level, cross_json FROM experiment ORDER BY id").fetchall()
        out = []
        for (i, name, created, scheme, cfg, met, mdl, tags, notes, level, cross_json) in rows:
            m = json.loads(met)
            c = json.loads(cfg)
            md = json.loads(mdl)
            cm = (json.loads(cross_json) or {}).get("metrics", {}) if cross_json else {}
            out.append({
                "id": int(i), "name": name, "created_at": created, "scheme": scheme,
                "r2": float(m.get("r2", float("nan"))), "rmse": float(m.get("rmse", float("nan"))),
                "mae": float(m.get("mae", float("nan"))),
                "n_rows": int(m.get("n_rows", 0)), "n_groups": int(m.get("n_groups", 0)),
                "n_features": len(md.get("features") or []),
                "selection": str((c.get("selection") or {}).get("method", "")),
                "tags": ", ".join(t for t in (tags or "").split(",") if t),
                "notes": notes or "",
                "level": level or "STR",
                "cross_r2": float(cm.get("r2", float("nan"))),
                "cross_rmse": float(cm.get("rmse", float("nan"))),
            })
        df = pd.DataFrame(out, columns=LIST_COLUMNS)
        if not out:
            df = df.astype({"id": np.int64, "r2": float, "rmse": float, "mae": float,
                            "n_rows": np.int64, "n_groups": np.int64, "n_features": np.int64,
                            "cross_r2": float, "cross_rmse": float})
        return df

    def get(self, exp_id: int) -> ExperimentRecord:
        r = self._row("SELECT * FROM experiment WHERE id = ?", (int(exp_id),))
        if r is None:
            raise MlError("There is no experiment %s." % (exp_id,))
        model = json.loads(r["model_json"])
        model.pop("warnings", None)
        model.pop("dropped_features", None)
        model.pop("worst_group", None)
        model.pop("reference_check", None)
        return ExperimentRecord(
            id=int(r["id"]), name=r["name"], created_at=r["created_at"], scheme=r["scheme"],
            config=json.loads(r["config_json"]), data=json.loads(r["data_json"]),
            metrics=json.loads(r["metrics_json"]), features=json.loads(r["features_json"]),
            model=model, versions=json.loads(r["versions_json"]), notes=r["notes"] or "",
            tags=[t for t in (r["tags"] or "").split(",") if t], duration_s=float(r["duration_s"]),
            level=r.get("level") or "STR",
            cross=json.loads(r["cross_json"]) if r.get("cross_json") else None)

    def cross_predictions(self, exp_id: int) -> pd.DataFrame:
        """The predictions at the other level (predictions_cross.csv); an empty frame when there are none."""
        self._check_exp(exp_id)
        path = os.path.join(self._exp_dir(exp_id), "predictions_cross.csv")
        if not os.path.isfile(path):
            return pd.DataFrame({"row": pd.Series([], dtype=np.int64), "group": pd.Series([], dtype=object),
                                 "y": pd.Series([], dtype=float), "y_pred": pd.Series([], dtype=float),
                                 "residual": pd.Series([], dtype=float)}, columns=_CROSS_COLUMNS)
        return _read_csv(path)

    def link_pair(self, exp_a: int, exp_b: int) -> None:
        """Make two experiments of one comparison run name each other: data["pair"] of each becomes the
        other's id (the second id is only known after the first is saved)."""
        self._check_exp(exp_a)
        self._check_exp(exp_b)
        con = self._con()
        try:
            con.execute("BEGIN IMMEDIATE")
            for me, other in ((exp_a, exp_b), (exp_b, exp_a)):
                d = json.loads(con.execute("SELECT data_json FROM experiment WHERE id = ?",
                                           (int(me),)).fetchone()[0] or "{}")
                d["pair"] = int(other)
                con.execute("UPDATE experiment SET data_json = ? WHERE id = ?", (_dumps(d), int(me)))
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    # ------------------------------------------------------------------------------ groups (E-589)
    def save_group(self, name: str, kind: str, members: Dict[str, int], validation: Optional[str] = None,
                   n: Optional[int] = None, rows_digest: Optional[str] = None, sentence: Optional[str] = None,
                   facts: Optional[Dict[str, Any]] = None) -> int:
        """Keep two or more saved runs as one group: `kind` ("image comparison"), `members` {role: experiment id}
        ({"A": 3, "B": 4, "C": 5}), the shared facts (validation, n, rows_digest, sentence; `facts` adds more).
        One run is in one group. Returns the group id. See `expgroups`."""
        return expgroups.save_group(self, name, kind, members, validation, n, rows_digest, sentence, facts, _now())

    def groups(self) -> List[expgroups.ExperimentGroup]:
        """Every group: kept by `save_group` (id), then the runs the UI tagged "comparison <group>" before (id None,
        legacy True)."""
        return expgroups.groups(self)

    def group(self, group: Any) -> expgroups.ExperimentGroup:
        """One group by id (int) or key ("group:3", "legacy:<name>"); MlError when there is none."""
        return expgroups.get_group(self, group)

    def group_of(self, exp_id: int) -> Optional[expgroups.ExperimentGroup]:
        """The group of a run, None when it is in none."""
        return expgroups.group_of(self, exp_id)

    def delete_group(self, group_id: int) -> None:
        """Remove a kept group; its runs stay."""
        expgroups.delete_group(self, group_id)

    def delete_effect(self, exp_id: int) -> Optional[expgroups.GroupEffect]:
        """What `delete(exp_id)` does to the run's group (words included), without deleting; None when none."""
        return expgroups.delete_effect(self, exp_id)

    def extras(self, exp_id: int) -> Dict[str, Any]:
        """Warnings, dropped features, the group of the largest fold RMSE (worst_group, None for a run
        saved before it was kept) and the D-36 check against one feature alone (reference_check: the
        plain dict of ReferenceCheck.to_dict(), NaN as None, ReferenceCheck.from_dict reads it; None for
        a run saved before D-36) of a run, kept beside the model."""
        r = self._row("SELECT model_json FROM experiment WHERE id = ?", (int(exp_id),))
        if r is None:
            raise MlError("There is no experiment %s." % (exp_id,))
        m = json.loads(r["model_json"])
        return {"warnings": m.get("warnings", []), "dropped_features": m.get("dropped_features", {}),
                "worst_group": m.get("worst_group"),
                "reference_check": m.get("reference_check")}

    def _check_exp(self, exp_id: int) -> None:
        if self._row("SELECT id FROM experiment WHERE id = ?", (int(exp_id),)) is None:
            raise MlError("There is no experiment %s." % (exp_id,))

    def predictions(self, exp_id: int) -> pd.DataFrame:
        self._check_exp(exp_id)
        return _read_csv(os.path.join(self._exp_dir(exp_id), "predictions.csv"))

    def folds(self, exp_id: int) -> pd.DataFrame:
        self._check_exp(exp_id)
        return _read_csv(os.path.join(self._exp_dir(exp_id), "folds.csv"))

    def fold_features(self, exp_id: int) -> pd.DataFrame:
        """fold_features.csv: one row per fold and offered feature (group, feature, selected, rank,
        coef, coef_std); an empty frame for a run saved before it was written."""
        self._check_exp(exp_id)
        path = os.path.join(self._exp_dir(exp_id), "fold_features.csv")
        if not os.path.isfile(path):
            return pd.DataFrame({"group": pd.Series([], dtype=object), "feature": pd.Series([], dtype=object),
                                 "selected": pd.Series([], dtype=bool), "rank": pd.Series([], dtype=float),
                                 "coef": pd.Series([], dtype=float), "coef_std": pd.Series([], dtype=float)},
                                columns=_FOLD_FEATURE_COLUMNS)
        df = _read_csv(path)
        if "selected" in df.columns:
            df["selected"] = df["selected"].astype(str).str.lower().isin(["true", "1"])
        return df

    def baselines(self, exp_id: int) -> pd.DataFrame:
        """baselines.csv: name, r2, rmse, mae; an empty frame for a run saved before it was written."""
        self._check_exp(exp_id)
        path = os.path.join(self._exp_dir(exp_id), "baselines.csv")
        if not os.path.isfile(path):
            return pd.DataFrame({"name": pd.Series([], dtype=object), "r2": pd.Series([], dtype=float),
                                 "rmse": pd.Series([], dtype=float), "mae": pd.Series([], dtype=float)},
                                columns=_BASELINE_COLUMNS)
        return _read_csv(path)

    def save_permutation(self, exp_id: int, result: Any) -> None:
        """Write experiments/<id>/permutation.csv (kind 'observed' or 'null', r2); replaces an earlier one."""
        self._check_exp(exp_id)
        null = np.asarray(result.null_r2, dtype=float).ravel()
        df = pd.DataFrame({"kind": ["observed"] + ["null"] * null.size,
                           "r2": np.concatenate([[float(result.observed_r2)], null])}, columns=["kind", "r2"])
        folder = self._exp_dir(exp_id)
        os.makedirs(folder, exist_ok=True)
        final = os.path.join(folder, "permutation.csv")
        tmp = final + ".tmp"
        _write_csv(df, tmp)
        os.replace(tmp, final)

    def permutation(self, exp_id: int) -> Optional[Any]:
        """The stored permutation test of an experiment (PermutationResult), or None."""
        from .permute import permutation_result
        self._check_exp(exp_id)
        path = os.path.join(self._exp_dir(exp_id), "permutation.csv")
        if not os.path.isfile(path):
            return None
        df = _read_csv(path)
        obs = df.loc[df["kind"] == "observed", "r2"].to_numpy(dtype=float)
        null = df.loc[df["kind"] == "null", "r2"].to_numpy(dtype=float)
        return permutation_result(float(obs[0]) if obs.size else float("nan"), null)

    # ------------------------------------------------------------------------- combination runs
    def _combo_path(self, run_id: int) -> str:
        return os.path.join(self.root, "combinations", "%d.csv" % int(run_id))

    def save_combinations(self, name: str, table: pd.DataFrame, data: Dict[str, Any],
                          config: Any, combos: Any) -> int:
        """Store a combination table (evaluate_combinations) as its own record: table combination_run,
        file <root>/combinations/<id>.csv. Returns its id."""
        cfg = config.to_dict()
        combos_d = {"sizes": [int(s) for s in combos.sizes],
                    "must_include": [str(f) for f in combos.must_include or ()],
                    "max_combinations": int(combos.max_combinations)}
        rm = pd.to_numeric(table["rmse"], errors="coerce") if "rmse" in table.columns else pd.Series([], dtype=float)
        best = float(rm.min()) if rm.notna().any() else None
        sizes = ",".join(str(int(s)) for s in sorted(set(int(s) for s in combos.sizes)))
        os.makedirs(os.path.join(self.root, "combinations"), exist_ok=True)
        con = self._con()
        tmp = None
        try:
            con.execute("BEGIN IMMEDIATE")
            cur = con.execute(
                "INSERT INTO combination_run (name, created_at, scheme, level, config_json, combos_json,"
                " data_json, n_combinations, sizes, best_rmse) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (str(name), _now(), str(cfg.get("scheme", "")).upper(), str(cfg.get("level") or "STR"),
                 _dumps(cfg), _dumps(combos_d), _dumps(data or {}), int(len(table)), sizes, best))
            run_id = int(cur.lastrowid)
            final = self._combo_path(run_id)
            tmp = final + ".tmp"
            _write_csv(table, tmp)
            os.replace(tmp, final)
            tmp = None
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if tmp is not None and os.path.exists(tmp):
                os.remove(tmp)
            raise
        return run_id

    def combination_runs(self) -> pd.DataFrame:
        """id, name, created_at, scheme, level, n_combinations, sizes, best_rmse."""
        con = self._con()
        rows = con.execute("SELECT id, name, created_at, scheme, level, n_combinations, sizes, best_rmse"
                           " FROM combination_run ORDER BY id").fetchall()
        out = [{"id": int(i), "name": n, "created_at": c, "scheme": s, "level": lv or "STR",
                "n_combinations": int(k), "sizes": sz, "best_rmse": float("nan") if b is None else float(b)}
               for (i, n, c, s, lv, k, sz, b) in rows]
        df = pd.DataFrame(out, columns=COMBINATION_RUN_COLUMNS)
        if not out:
            df = df.astype({"id": np.int64, "n_combinations": np.int64, "best_rmse": float})
        return df

    def _check_combo(self, run_id: int) -> None:
        if self._row("SELECT id FROM combination_run WHERE id = ?", (int(run_id),)) is None:
            raise MlError("There is no combination run %s." % (run_id,))

    def load_combinations(self, run_id: int) -> pd.DataFrame:
        """The stored table, with attrs['note'] as evaluate_combinations gives it."""
        from .combos import NOTE
        self._check_combo(run_id)
        df = _read_csv(self._combo_path(run_id))
        df.attrs["note"] = NOTE
        return df

    def delete_combinations(self, run_id: int) -> None:
        self._check_combo(run_id)
        con = self._con()
        with con:
            con.execute("DELETE FROM combination_run WHERE id = ?", (int(run_id),))
        p = self._combo_path(run_id)
        if os.path.exists(p):
            os.remove(p)

    def update(self, exp_id: int, name: Optional[str] = None, notes: Optional[str] = None,
               tags: Optional[Sequence[str]] = None) -> None:
        self._check_exp(exp_id)
        sets, args = [], []
        if name is not None:
            sets.append("name = ?")
            args.append(str(name))
        if notes is not None:
            sets.append("notes = ?")
            args.append(str(notes))
        if tags is not None:
            sets.append("tags = ?")
            args.append(",".join(_clean_tags(tags)))
        if not sets:
            return
        con = self._con()
        with con:
            con.execute("UPDATE experiment SET %s WHERE id = ?" % ", ".join(sets), args + [int(exp_id)])

    def delete(self, exp_id: int) -> Optional[expgroups.GroupEffect]:
        """Delete a run and its folder. Registered versions that came from it stay whole: their
        experiment_id becomes None and the model history says so, in the same transaction."""
        from .registry import on_experiment_deleted
        self._check_exp(exp_id)
        effect = expgroups.delete_effect(self, exp_id)
        con = self._con()
        try:
            con.execute("BEGIN IMMEDIATE")
            on_experiment_deleted(con, int(exp_id))
            expgroups.leave(con, int(exp_id))
            con.execute("DELETE FROM experiment WHERE id = ?", (int(exp_id),))
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        shutil.rmtree(self._exp_dir(exp_id), ignore_errors=True)
        return effect

    # --------------------------------------------------------------------------- image features
    def save_image_features(self, name: str, result: ImageFeatureResult,
                            config: ImageFeatureConfig) -> int:
        info = {"failed": dict(result.failed), "n_failed": len(result.failed)}
        if result.pca is not None:
            info["explained_variance_ratio"] = [float(v) for v in result.pca.explained_variance_ratio]
        con = self._con()
        tmp = None
        try:
            con.execute("BEGIN IMMEDIATE")
            cur = con.execute(
                "INSERT INTO image_feature_set (name, created_at, config_json, n_images, columns_json, info_json)"
                " VALUES (?,?,?,?,?,?)",
                (str(name), _now(), _dumps(config.to_dict()), int(len(result.features)),
                 _dumps(list(result.columns)), _dumps(info)))
            set_id = int(cur.lastrowid)
            final = self._imgfeat_path(set_id)
            tmp = final + ".tmp"
            _write_csv(result.features, tmp)
            os.replace(tmp, final)
            tmp = None
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if tmp is not None and os.path.exists(tmp):
                os.remove(tmp)
            raise
        return set_id

    def image_feature_sets(self) -> pd.DataFrame:
        con = self._con()
        rows = con.execute("SELECT id, name, created_at, n_images, columns_json FROM image_feature_set"
                           " ORDER BY id").fetchall()
        out = [{"id": int(i), "name": n, "created_at": c, "n_images": int(k), "n_columns": len(json.loads(cols))}
               for (i, n, c, k, cols) in rows]
        df = pd.DataFrame(out, columns=["id", "name", "created_at", "n_images", "n_columns"])
        if not out:
            df = df.astype({"id": np.int64, "n_images": np.int64, "n_columns": np.int64})
        return df

    def image_feature_set(self, set_id: int) -> Dict[str, Any]:
        """One image feature set's settings and info (E-192): {id, name, created_at, n_images, n_columns,
        columns (the feature column names), config (ImageFeatureConfig.to_dict() as saved), info
        ({'failed': {path: reason}, 'n_failed': int, and 'explained_variance_ratio' with PCA})}.
        A field that does not parse as JSON reads as empty. MlError when there is no such set."""
        r = self._row("SELECT id, name, created_at, n_images, config_json, columns_json, info_json"
                      " FROM image_feature_set WHERE id = ?", (int(set_id),))
        if r is None:
            raise MlError("There is no image feature set %s." % (set_id,))

        def load(text: Any, default: Any) -> Any:
            try:
                v = json.loads(text) if text else default
            except ValueError:
                return default
            return v if isinstance(v, type(default)) else default
        columns = [str(c) for c in load(r.get("columns_json"), [])]
        return {"id": int(r["id"]), "name": str(r["name"]), "created_at": str(r["created_at"]),
                "n_images": int(r["n_images"] or 0), "n_columns": len(columns), "columns": columns,
                "config": load(r.get("config_json"), {}), "info": load(r.get("info_json"), {})}

    def load_image_features(self, set_id: int) -> pd.DataFrame:
        r = self._row("SELECT id FROM image_feature_set WHERE id = ?", (int(set_id),))
        if r is None:
            raise MlError("There is no image feature set %s." % (set_id,))
        return _read_csv(self._imgfeat_path(set_id))

    def delete_image_features(self, set_id: int) -> None:
        r = self._row("SELECT id FROM image_feature_set WHERE id = ?", (int(set_id),))
        if r is None:
            raise MlError("There is no image feature set %s." % (set_id,))
        con = self._con()
        with con:
            con.execute("DELETE FROM image_feature_set WHERE id = ?", (int(set_id),))
        p = self._imgfeat_path(set_id)
        if os.path.exists(p):
            os.remove(p)
