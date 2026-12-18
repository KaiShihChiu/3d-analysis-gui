"""The model registry, its history and the export of a model (contracts 2.6, decision D-26).

An experiment is a run and there are many; a registered model is the one the user chose to keep and
use, under a name, with versions and at most one version in use. A version keeps a copy of what is
needed to apply it (the FinalModel, metrics, data, config), so it predicts after its experiment was
deleted (`experiment_id` then becomes None, and a history row says so).

Tables in the workspace database, beside the experiment tables:

    model          (id, name UNIQUE, created_at, updated_at, next_version)
    model_version  (id, model_id, version, stage, created_at, experiment_id, level, scheme,
                    model_json, metrics_json, data_json, config_json, extras_json, note)
    model_history  (id, at, model_id, name, version, event, detail, experiment_id)

The history is append-only: no method edits or deletes a history row, and it has no foreign key, so
a deleted model's rows stay. Every change writes its history rows in the same transaction.
Version numbers are never reused within a model (next_version only grows).
"""
import datetime
import json
import os
import re
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .errors import MlError
from .formula import coefficient_table, formula
from .validate import FinalModel

STAGES = ("candidate", "in_use", "archived")
EVENTS = ("registered", "stage", "note", "renamed", "deleted", "exported", "experiment_deleted")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS model (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  next_version INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS model_version (
  id INTEGER PRIMARY KEY, model_id INTEGER NOT NULL, version INTEGER NOT NULL, stage TEXT NOT NULL,
  created_at TEXT NOT NULL, experiment_id INTEGER, level TEXT NOT NULL, scheme TEXT NOT NULL,
  model_json TEXT NOT NULL, metrics_json TEXT NOT NULL, data_json TEXT NOT NULL,
  config_json TEXT NOT NULL DEFAULT '{}', extras_json TEXT NOT NULL DEFAULT '{}',
  note TEXT NOT NULL DEFAULT '', UNIQUE (model_id, version))""",
    """CREATE TABLE IF NOT EXISTS model_history (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, model_id INTEGER, name TEXT NOT NULL, version INTEGER,
  event TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', experiment_id INTEGER)""",
)

MODELS_COLUMNS = ["name", "n_versions", "in_use", "latest", "level", "updated_at", "rmse", "carearea"]
VERSIONS_COLUMNS = ["version", "stage", "created_at", "experiment_id", "level", "scheme", "n_features",
                    "n_wafers", "n_dies", "r2", "rmse", "note", "carearea", "rmse_fold_mean", "rmse_fold_max",
                    "alpha"]
HISTORY_COLUMNS = ["at", "name", "version", "event", "detail", "experiment_id", "model_id"]
_METRIC_ORDER = ("r2", "rmse", "mae", "bias", "pearson_r", "rmse_fold_mean", "rmse_fold_max", "rmse_fold_std",
                 "train_rmse")


@dataclass
class ModelVersion:
    model_id: int
    name: str                       # the registered model's name, unique in the project
    version: int                    # 1, 2, 3 ... per name, never reused
    stage: str                      # one of STAGES; at most one 'in_use' per name
    created_at: str
    experiment_id: Optional[int]    # None once that experiment was deleted
    level: str                      # 'STR' | 'DIE'
    scheme: str                     # the validation the scores come from
    model: Dict[str, Any]           # FinalModel.to_dict(), with train_wafers and train_dies
    metrics: Dict[str, float]       # the experiment's, copied
    data: Dict[str, Any]            # the experiment's `data`, copied (carearea, members, TEM, alignments)
    note: str
    config: Dict[str, Any] = field(default_factory=dict)   # the experiment's ValidationConfig.to_dict()
    worst_group: Optional[str] = None                       # the experiment's, copied (extras)

    @property
    def carearea(self) -> str:
        return _carearea_text((self.data or {}).get("carearea"))

    @property
    def image_recipes(self) -> Dict[str, Dict[str, str]]:
        """The digest, fingerprint text and recipe name its image features were made under, per care area (D-58); {} for a
        model without image features and for one trained before this wave."""
        return dict((self.model or {}).get("image_recipes") or {})


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _plain(o):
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
    return str(o)


def _dumps(o) -> str:
    return json.dumps(o, default=_plain)


def _carearea_text(v) -> str:
    """The care area as text: '' when unknown, a whole number without '.0' (decision D-29)."""
    if v is None:
        return ""
    if isinstance(v, float):
        if not np.isfinite(v):
            return ""
        if v.is_integer():
            return str(int(v))
    return str(v)


def _safe_folder(name: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")
    return s or "model"


def _f(d: Dict[str, Any], k: str) -> float:
    try:
        return float(d.get(k, float("nan")))
    except (TypeError, ValueError):
        return float("nan")


def on_experiment_deleted(con: sqlite3.Connection, exp_id: int) -> None:
    """Called by ExperimentStore.delete inside its transaction: the versions that came from the
    experiment keep everything they need; their experiment_id becomes NULL and each gets a history row."""
    have = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='model_version'").fetchone()
    if have is None:
        return
    rows = con.execute("SELECT v.model_id, m.name, v.version FROM model_version v JOIN model m ON m.id = v.model_id"
                       " WHERE v.experiment_id = ? ORDER BY m.name, v.version", (int(exp_id),)).fetchall()
    if not rows:
        return
    con.execute("UPDATE model_version SET experiment_id = NULL WHERE experiment_id = ?", (int(exp_id),))
    at = _now()
    for mid, name, ver in rows:
        con.execute("INSERT INTO model_history (at, model_id, name, version, event, detail, experiment_id)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (at, int(mid), name, int(ver), "experiment_deleted",
                     "experiment %d was deleted; the version keeps its model" % int(exp_id), int(exp_id)))


class ModelRegistry:
    """Registered models of one workspace (same database and root as ExperimentStore). [thread]"""

    def __init__(self, db_path: str, artifacts_dir: str) -> None:
        self.db_path = os.path.abspath(db_path)
        art = os.path.abspath(artifacts_dir)
        if os.path.basename(os.path.normpath(art)).lower() == "experiments":
            art = os.path.dirname(os.path.normpath(art))
        self.root = art
        self.models_dir = os.path.join(self.root, "models")
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._local = threading.local()
        self._lock = threading.Lock()
        self._all = []   # type: List[sqlite3.Connection]
        con = self._con()
        self._begin(con)
        try:
            for stmt in _SCHEMA:
                con.execute(stmt)
            con.execute("COMMIT")
        except Exception:
            self._rollback(con)
            raise

    # ------------------------------------------------------------------------------ connections
    def _con(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            con = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None)
            con.execute("PRAGMA busy_timeout=5000")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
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

    @staticmethod
    def _begin(con: sqlite3.Connection) -> None:
        con.execute("BEGIN IMMEDIATE")

    @staticmethod
    def _rollback(con: sqlite3.Connection) -> None:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def _write(self, work):
        """Run work(con) in one transaction and return its value."""
        con = self._con()
        self._begin(con)
        try:
            out = work(con)
            con.execute("COMMIT")
        except Exception:
            self._rollback(con)
            raise
        return out

    @staticmethod
    def _history(con, model_id: Optional[int], name: str, version: Optional[int], event: str, detail: str,
                 experiment_id: Optional[int] = None) -> None:
        con.execute("INSERT INTO model_history (at, model_id, name, version, event, detail, experiment_id)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (_now(), model_id, str(name), None if version is None else int(version), event, str(detail),
                     None if experiment_id is None else int(experiment_id)))

    # -------------------------------------------------------------------------------- lookups
    @staticmethod
    def _model_row(con, name: str) -> Optional[tuple]:
        return con.execute("SELECT id, name, next_version FROM model WHERE name = ?", (str(name),)).fetchone()

    def _need_model(self, con, name: str) -> tuple:
        r = self._model_row(con, name)
        if r is None:
            raise MlError("There is no registered model %r." % (name,))
        return r

    def _need_version(self, con, model_id: int, name: str, version: int) -> tuple:
        r = con.execute("SELECT stage, experiment_id FROM model_version WHERE model_id = ? AND version = ?",
                        (int(model_id), int(version))).fetchone()
        if r is None:
            raise MlError("The model %r has no version %s." % (name, version))
        return r

    @staticmethod
    def _version_obj(name: str, r: Dict[str, Any]) -> ModelVersion:
        extras = json.loads(r.get("extras_json") or "{}")
        return ModelVersion(
            model_id=int(r["model_id"]), name=str(name), version=int(r["version"]), stage=r["stage"],
            created_at=r["created_at"], experiment_id=None if r["experiment_id"] is None else int(r["experiment_id"]),
            level=r["level"] or "STR", scheme=r["scheme"] or "", model=json.loads(r["model_json"]),
            metrics=json.loads(r["metrics_json"]), data=json.loads(r["data_json"]), note=r["note"] or "",
            config=json.loads(r.get("config_json") or "{}"), worst_group=extras.get("worst_group"))

    # ------------------------------------------------------------------------------- register
    def register(self, exp_id: int, name: str, note: str = "", stage: str = "candidate") -> ModelVersion:
        """Keep the final model of an experiment under `name`: a new name makes version 1, an existing
        name its next version. stage 'in_use' moves the name's previous in_use version to 'archived'."""
        name = str(name or "").strip()
        if not name:
            raise MlError("A registered model needs a name.")
        if stage not in STAGES:
            raise MlError("Unknown stage %r (use %s)." % (stage, ", ".join(STAGES)))

        def work(con):
            try:
                r = con.execute("SELECT name, scheme, level, config_json, data_json, metrics_json, model_json"
                                " FROM experiment WHERE id = ?", (int(exp_id),)).fetchone()
            except sqlite3.OperationalError:
                r = None
            if r is None:
                raise MlError("There is no experiment %s." % (exp_id,))
            exp_name, scheme, level, cfg, data, metrics, mdl = r
            model = json.loads(mdl or "{}")
            extras = {"worst_group": model.pop("worst_group", None), "warnings": model.pop("warnings", []),
                      "dropped_features": model.pop("dropped_features", {}),
                      "reference_check": model.pop("reference_check", None)}     # D-36, kept beside the model
            if "coef" not in model or "intercept" not in model or "features" not in model:
                raise MlError("Experiment %s (%s) has no final model to register." % (exp_id, exp_name))
            m = self._model_row(con, name)
            now = _now()
            if m is None:
                cur = con.execute("INSERT INTO model (name, created_at, updated_at, next_version) VALUES (?,?,?,1)",
                                  (name, now, now))
                model_id, version = int(cur.lastrowid), 1
            else:
                model_id, version = int(m[0]), int(m[2])
                dup = con.execute("SELECT version FROM model_version WHERE model_id = ? AND experiment_id = ?",
                                  (model_id, int(exp_id))).fetchone()
                if dup is not None:
                    raise MlError("Experiment %s is already registered as %s v%d." % (exp_id, name, int(dup[0])))
            if stage == "in_use":
                self._archive_in_use(con, model_id, name)
            con.execute(
                "INSERT INTO model_version (model_id, version, stage, created_at, experiment_id, level, scheme,"
                " model_json, metrics_json, data_json, config_json, extras_json, note)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (model_id, version, stage, now, int(exp_id), str(level or model.get("level") or "STR"),
                 str(scheme or ""), _dumps(model), metrics or "{}", data or "{}", cfg or "{}", _dumps(extras),
                 str(note or "")))
            con.execute("UPDATE model SET next_version = ?, updated_at = ? WHERE id = ?",
                        (version + 1, now, model_id))
            self._history(con, model_id, name, version, "registered",
                          "from experiment %d (%s), stage %s" % (int(exp_id), exp_name, stage), int(exp_id))
            return version
        version = self._write(work)
        return self.get(name, version)

    def _archive_in_use(self, con, model_id: int, name: str) -> None:
        for (v,) in con.execute("SELECT version FROM model_version WHERE model_id = ? AND stage = 'in_use'",
                                (int(model_id),)).fetchall():
            con.execute("UPDATE model_version SET stage = 'archived' WHERE model_id = ? AND version = ?",
                        (int(model_id), int(v)))
            self._history(con, model_id, name, int(v), "stage", "in_use -> archived")

    # ---------------------------------------------------------------------------------- reads
    def models(self) -> pd.DataFrame:
        """name, n_versions, in_use (version or None), latest, level, updated_at, rmse (of in_use, else
        latest), carearea (of that version)."""
        con = self._con()
        out = []
        for mid, name, updated in con.execute("SELECT id, name, updated_at FROM model ORDER BY name").fetchall():
            vs = con.execute("SELECT version, stage, level, metrics_json, data_json FROM model_version"
                             " WHERE model_id = ? ORDER BY version", (int(mid),)).fetchall()
            if not vs:
                continue
            in_use = [v for v in vs if v[1] == "in_use"]
            show = in_use[0] if in_use else vs[-1]
            out.append({"name": name, "n_versions": len(vs), "in_use": int(in_use[0][0]) if in_use else None,
                        "latest": int(vs[-1][0]), "level": show[2] or "STR", "updated_at": updated,
                        "rmse": _f(json.loads(show[3] or "{}"), "rmse"),
                        "carearea": _carearea_text(json.loads(show[4] or "{}").get("carearea"))})
        df = pd.DataFrame(out, columns=MODELS_COLUMNS)
        df["in_use"] = df["in_use"].astype(object)
        if not out:
            df = df.astype({"n_versions": np.int64, "latest": np.int64, "rmse": float})
        return df

    def versions(self, name: str) -> pd.DataFrame:
        """One row per version, oldest first (VERSIONS_COLUMNS)."""
        con = self._con()
        mid = self._need_model(con, name)[0]
        rows = con.execute("SELECT version, stage, created_at, experiment_id, level, scheme, model_json,"
                           " metrics_json, data_json, note FROM model_version WHERE model_id = ? ORDER BY version",
                           (int(mid),)).fetchall()
        out = []
        for ver, stage, created, exp, level, scheme, mdl, met, data, note in rows:
            md, mt, dt = json.loads(mdl), json.loads(met or "{}"), json.loads(data or "{}")
            out.append({"version": int(ver), "stage": stage, "created_at": created,
                        "experiment_id": None if exp is None else int(exp), "level": level or "STR",
                        "scheme": scheme or "", "n_features": len(md.get("features") or []),
                        "n_wafers": len(md.get("train_wafers") or []), "n_dies": len(md.get("train_dies") or []),
                        "r2": _f(mt, "r2"), "rmse": _f(mt, "rmse"), "note": note or "",
                        "carearea": _carearea_text(dt.get("carearea")),
                        "rmse_fold_mean": _f(mt, "rmse_fold_mean"), "rmse_fold_max": _f(mt, "rmse_fold_max"),
                        "alpha": float(md.get("alpha", float("nan")))})
        df = pd.DataFrame(out, columns=VERSIONS_COLUMNS)
        df["experiment_id"] = df["experiment_id"].astype(object)
        return df

    def get(self, name: str, version: Optional[int] = None) -> ModelVersion:
        """One version; version None: the one in use, else the latest."""
        con = self._con()
        m = self._need_model(con, name)
        cur = con.execute("SELECT * FROM model_version WHERE model_id = ? ORDER BY (stage = 'in_use') DESC,"
                          " version DESC", (int(m[0]),)) if version is None else \
            con.execute("SELECT * FROM model_version WHERE model_id = ? AND version = ?", (int(m[0]), int(version)))
        names = [d[0] for d in cur.description]
        r = cur.fetchone()
        if r is None:
            raise MlError("The model %r has no version %s." % (name, version) if version is not None
                          else "The model %r has no version." % (name,))
        return self._version_obj(m[1], dict(zip(names, r)))

    def final_model(self, name: str, version: Optional[int] = None) -> FinalModel:
        return FinalModel.from_dict(self.get(name, version).model)

    def image_uses(self, name: Optional[str] = None, version: Optional[int] = None) -> List[Tuple[str, str, str]]:
        """[(used_by, digest, carearea)] of the registered versions (one name, one version, or every one): `used_by` is
        "<name> v<version>", what the caller hands to `Workspace.register_digest_use(digest, used_by, carearea)` after
        `register` and to `unregister_digest_use` before `delete` (D-58: a recipe a model's digest belongs to is not
        deleted)."""
        out = []
        names = [name] if name is not None else [str(n) for n in self.models()["name"]]
        for nm in names:
            for v in self.versions(nm).itertuples():
                if version is not None and int(v.version) != int(version):
                    continue
                for ca, rec in sorted(self.get(nm, int(v.version)).image_recipes.items()):
                    if rec.get("digest"):
                        out.append(("%s v%d" % (nm, int(v.version)), str(rec["digest"]), str(ca)))
        return out

    # --------------------------------------------------------------------------------- changes
    def set_stage(self, name: str, version: int, stage: str) -> None:
        """'in_use' moves the name's previous in_use version to 'archived' in the same transaction."""
        if stage not in STAGES:
            raise MlError("Unknown stage %r (use %s)." % (stage, ", ".join(STAGES)))

        def work(con):
            mid, nm, _ = self._need_model(con, name)
            old = self._need_version(con, mid, nm, version)[0]
            if old == stage:
                return
            if stage == "in_use":
                self._archive_in_use(con, mid, nm)
            con.execute("UPDATE model_version SET stage = ? WHERE model_id = ? AND version = ?",
                        (stage, int(mid), int(version)))
            con.execute("UPDATE model SET updated_at = ? WHERE id = ?", (_now(), int(mid)))
            self._history(con, mid, nm, version, "stage", "%s -> %s" % (old, stage))
        self._write(work)

    def update(self, name: str, version: int, note: Optional[str] = None) -> None:
        if note is None:
            return

        def work(con):
            mid, nm, _ = self._need_model(con, name)
            self._need_version(con, mid, nm, version)
            con.execute("UPDATE model_version SET note = ? WHERE model_id = ? AND version = ?",
                        (str(note), int(mid), int(version)))
            con.execute("UPDATE model SET updated_at = ? WHERE id = ?", (_now(), int(mid)))
            self._history(con, mid, nm, version, "note", str(note))
        self._write(work)

    def rename(self, name: str, new_name: str) -> None:
        new_name = str(new_name or "").strip()
        if not new_name:
            raise MlError("A registered model needs a name.")

        def work(con):
            mid, nm, _ = self._need_model(con, name)
            if new_name == nm:
                return
            if self._model_row(con, new_name) is not None:
                raise MlError("There is already a registered model %r." % (new_name,))
            con.execute("UPDATE model SET name = ?, updated_at = ? WHERE id = ?", (new_name, _now(), int(mid)))
            self._history(con, mid, new_name, None, "renamed", "%s -> %s" % (nm, new_name))
        self._write(work)

    def delete(self, name: str, version: Optional[int] = None) -> None:
        """Delete one version, or (version None) the whole model. The history keeps every row; a model
        whose last version is deleted is removed and its name is free again."""
        def work(con):
            mid, nm, _ = self._need_model(con, name)
            if version is None:
                vs = con.execute("SELECT version, stage, experiment_id FROM model_version WHERE model_id = ?"
                                 " ORDER BY version", (int(mid),)).fetchall()
            else:
                st, ex = self._need_version(con, mid, nm, version)
                vs = [(int(version), st, ex)]
            for v, st, ex in vs:
                con.execute("DELETE FROM model_version WHERE model_id = ? AND version = ?", (int(mid), int(v)))
                self._history(con, mid, nm, v, "deleted", "version (stage %s) deleted" % st, ex)
            left = con.execute("SELECT COUNT(*) FROM model_version WHERE model_id = ?", (int(mid),)).fetchone()[0]
            if not left:
                con.execute("DELETE FROM model WHERE id = ?", (int(mid),))
                self._history(con, mid, nm, None, "deleted", "model deleted")
            else:
                con.execute("UPDATE model SET updated_at = ? WHERE id = ?", (_now(), int(mid)))
        self._write(work)

    # --------------------------------------------------------------------------------- history
    def history(self, name: Optional[str] = None) -> pd.DataFrame:
        """at, name, version, event, detail, experiment_id, model_id: append-only, newest first. With a
        name: the rows of that model (under any earlier name too); a deleted model by its last name."""
        con = self._con()
        sql = "SELECT at, name, version, event, detail, experiment_id, model_id FROM model_history"
        args = ()   # type: tuple
        if name is not None:
            m = self._model_row(con, name)
            if m is not None:
                sql += " WHERE model_id = ?"
                args = (int(m[0]),)
            else:
                ids = [r[0] for r in con.execute("SELECT DISTINCT model_id FROM model_history WHERE name = ?",
                                                 (str(name),)).fetchall()]
                if not ids:
                    return self._empty_history()
                sql += " WHERE model_id IN (%s)" % ",".join("?" * len(ids))
                args = tuple(int(i) for i in ids)
        rows = con.execute(sql + " ORDER BY id DESC", args).fetchall()
        if not rows:
            return self._empty_history()
        df = pd.DataFrame(rows, columns=HISTORY_COLUMNS)
        for c in ("version", "experiment_id", "model_id"):
            df[c] = pd.Series([None if v is None or (isinstance(v, float) and np.isnan(v)) else int(v)
                               for v in df[c]], dtype=object)
        return df

    @staticmethod
    def _empty_history() -> pd.DataFrame:
        return pd.DataFrame({c: pd.Series([], dtype=object) for c in HISTORY_COLUMNS}, columns=HISTORY_COLUMNS)

    def in_use_at(self, name: str, at: str) -> Optional[int]:
        """The version of `name` that was in use at the ISO time `at` (from the history), or None."""
        h = self.history(name)
        h = h[h["at"] <= str(at)].iloc[::-1]          # oldest first, up to `at`
        current = None
        for _, r in h.iterrows():
            ev, det = r["event"], str(r["detail"])
            if ev == "registered" and det.endswith("stage in_use"):
                current = r["version"]
            elif ev == "stage" and det.endswith("-> in_use"):
                current = r["version"]
            elif ev == "stage" and det.startswith("in_use ->") and current == r["version"]:
                current = None
            elif ev == "deleted" and (r["version"] is None or current == r["version"]):
                current = None
        return None if current is None else int(current)

    # ------------------------------------------------------------------------------------ diff
    def diff(self, name: str, version: int, against: Optional[int] = None) -> Dict[str, Any]:
        """What changed from `against` (None: the version before) to `version`."""
        after = self.get(name, version)
        if against is None:
            vs = [v for v in self.versions(name)["version"] if int(v) < int(version)]
            if not vs:
                raise MlError("%s v%d has no earlier version to compare with." % (name, int(version)))
            against = int(max(vs))
        before = self.get(name, against)
        mb, ma = FinalModel.from_dict(before.model), FinalModel.from_dict(after.model)
        cb = dict(zip(mb.features, np.asarray(mb.coef, dtype=float)))
        ca = dict(zip(ma.features, np.asarray(ma.coef, dtype=float)))
        feats = list(ma.features) + [f for f in mb.features if f not in ca]
        coefs = pd.DataFrame({"feature": feats,
                              "before": [float(cb.get(f, np.nan)) for f in feats],
                              "after": [float(ca.get(f, np.nan)) for f in feats]},
                             columns=["feature", "before", "after", "change"])
        coefs = coefs.astype({"before": float, "after": float})
        coefs["change"] = coefs["after"] - coefs["before"]
        keys = [k for k in _METRIC_ORDER if k in before.metrics or k in after.metrics]
        keys += sorted(k for k in set(before.metrics) | set(after.metrics) if k not in keys)
        metrics = pd.DataFrame({"metric": keys, "before": [_f(before.metrics, k) for k in keys],
                                "after": [_f(after.metrics, k) for k in keys]},
                               columns=["metric", "before", "after"])
        wb, wa = set(mb.train_wafers), set(ma.train_wafers)
        out = {
            "name": after.name, "version": int(version), "against": int(against),
            "features_added": [f for f in ma.features if f not in cb],
            "features_removed": [f for f in mb.features if f not in ca],
            "coefficients": coefs,
            "intercept": (float(mb.intercept), float(ma.intercept)),
            "wafers_added": sorted(wa - wb), "wafers_removed": sorted(wb - wa),
            "n_dies": (len(mb.train_dies), len(ma.train_dies)),
            "metrics": metrics,
            "alpha": (float(mb.alpha), float(ma.alpha)),
        }
        if before.level != after.level:
            out["level"] = (before.level, after.level)
        if before.scheme != after.scheme:
            out["scheme"] = (before.scheme, after.scheme)
        if before.carearea != after.carearea:
            out["carearea"] = (before.carearea, after.carearea)
        mb_main, ma_main = self._main(before), self._main(after)
        if mb_main != ma_main:
            out["main_feature"] = (mb_main, ma_main)
        cb_by, ca_by = (before.config or {}).get("alpha_by"), (after.config or {}).get("alpha_by")
        if cb_by != ca_by:
            out["alpha_by"] = (cb_by, ca_by)
        return out

    @staticmethod
    def _main(v: ModelVersion) -> Optional[str]:
        m = (v.config or {}).get("main_feature") or (v.data or {}).get("main_feature")
        return None if m in (None, "") else str(m)

    # ------------------------------------------------------------------------- formula, export
    def formula(self, name: str, version: Optional[int] = None, style: str = "text",
                digits: Optional[int] = None, target: str = "TEM",
                names: Optional[Dict[str, str]] = None) -> str:
        """formula() of a version, its comment lines naming the model, version, care area and scores."""
        v = self.get(name, version)
        return formula(FinalModel.from_dict(v.model), style=style, digits=digits, target=target, names=names,
                       info=self._info(v))

    @staticmethod
    def _info(v: ModelVersion) -> Dict[str, Any]:
        by = str((v.config or {}).get("alpha_by") or "")
        by_text = {"rows": "single rows", "scheme": "the unit %s holds out" % v.scheme}.get(by, "")
        return {"name": v.name, "version": v.version, "carearea": v.carearea, "scheme": v.scheme,
                "alpha_by": by_text, "rmse": v.metrics.get("rmse"), "r2": v.metrics.get("r2"),
                "main_feature": ModelRegistry._main(v), "main_feature_rmse": v.metrics.get("main_feature_rmse")}

    def export(self, name: str, version: int, folder: Optional[str] = None) -> List[str]:
        """Write model.json (the ModelVersion), formula.txt (text style, full precision),
        formula_excel.txt, formula_python.py and coefficients.csv (an '(intercept)' row, then one row per
        feature): enough to apply the model without semlab. folder None: <root>/models/<name>/v<version>.
        Returns the paths written."""
        v = self.get(name, version)
        if folder is None:
            folder = os.path.join(self.models_dir, _safe_folder(v.name), "v%d" % v.version)
        os.makedirs(folder, exist_ok=True)
        model = FinalModel.from_dict(v.model)
        info = self._info(v)
        paths = []

        def write(fname: str, text: str) -> None:
            p = os.path.join(folder, fname)
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            os.replace(tmp, p)
            paths.append(p)
        write("model.json", json.dumps(asdict(v), default=_plain, indent=2, ensure_ascii=False) + "\n")
        write("formula.txt", formula(model, "text", info=info) + "\n")
        write("formula_excel.txt", formula(model, "excel", info=info) + "\n")
        write("formula_python.py", formula(model, "python", info=info) + "\n")
        tab = coefficient_table(model)
        head = pd.DataFrame({"feature": ["(intercept)"], "coefficient": [float(model.intercept)]},
                            columns=list(tab.columns))
        tab = pd.concat([head.astype({c: float for c in tab.columns if c != "feature"}), tab], ignore_index=True)
        p = os.path.join(folder, "coefficients.csv")
        tab.to_csv(p + ".tmp", index=False, encoding="utf-8", float_format="%.17g")
        os.replace(p + ".tmp", p)
        paths.append(p)

        def work(con):
            mid = self._need_model(con, v.name)[0]
            self._history(con, mid, v.name, v.version, "exported", os.path.abspath(folder), v.experiment_id)
        self._write(work)
        return paths
