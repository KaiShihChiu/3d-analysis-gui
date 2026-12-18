"""Comparison groups of the experiment record: any number of runs kept as one group (E-589, W11-ml-group).

A group has a kind ("image comparison", "level pair" ...), a role for each run (A, B, C), and the facts the runs
share: the validation, n (rows), a digest of the rows, the sentence that was said. Real groups live in two tables of
the workspace database (`experiment_group`, `experiment_group_member`), created beside the old ones; a database
written before them opens unchanged and has no group rows.

Runs written by the UI before this call exist as groups too, and are READ, never rewritten:
  * a run whose `data["comparison"]` holds {"group", "variant", ...} or that carries the tag "comparison <group>"
    belongs to the legacy group of that key; the kind is "image comparison", the role is the variant (a run with only the
    tag has role "?"), the facts come from `data["comparison"]` (scheme -> validation, n), the rest None;
  * two runs that name each other in `data["pair"]` (`link_pair`) are a legacy group of kind "level pair", the roles
    being their levels, and only when neither run is in a comparison group.
A legacy group has `id` None and `legacy` True; its key is "legacy:<group>" / "legacy:pair:<a>-<b>". Deleting one of
its runs just makes it smaller (the group is read from what is left).

Deleting a run of a real group: the run leaves the group; when fewer than two runs would be left the group is
dissolved (a group of one is none) and the lone run stays as an ordinary run. `ExperimentStore.delete` returns that as
a `GroupEffect` (None when the run was in no group) and `ExperimentStore.delete_effect` says it before deleting.
"""
import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .errors import MlError

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS experiment_group (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL,
  facts_json TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS experiment_group_member (
  group_id INTEGER NOT NULL, exp_id INTEGER NOT NULL, role TEXT NOT NULL, position INTEGER NOT NULL,
  PRIMARY KEY (group_id, exp_id))""",
    "CREATE INDEX IF NOT EXISTS experiment_group_member_exp ON experiment_group_member (exp_id)",
)

FACT_KEYS = ("validation", "n", "rows_digest", "sentence")
MIN_RUNS = 2
KIND_IMAGE = "image comparison"
KIND_PAIR = "level pair"


@dataclass
class ExperimentGroup:
    id: Optional[int]                 # None for a legacy group
    key: str                          # "group:<id>" or "legacy:..."
    name: str
    kind: str
    created_at: str
    members: List[Dict[str, Any]]     # [{"exp_id", "role"}] in saved order
    facts: Dict[str, Any]             # validation, n, rows_digest, sentence (None when not told) and any extra
    legacy: bool = False

    @property
    def ids(self) -> List[int]:
        return [int(m["exp_id"]) for m in self.members]

    @property
    def roles(self) -> Dict[str, int]:
        return {str(m["role"]): int(m["exp_id"]) for m in self.members}


@dataclass
class GroupEffect:
    """What deleting one run does to its group."""
    group: str                        # the group's key
    group_id: Optional[int]
    kind: str
    exp_id: int
    role: str
    left: List[int]                   # the runs still in the group (or left alone when it is dissolved)
    dissolved: bool                   # the group no longer exists
    words: str


def rows_digest(labels: Sequence[Any]) -> str:
    """A short digest of the rows a comparison used (their labels in order): equal rows, equal digest."""
    h = hashlib.sha1()
    for v in labels:
        h.update(str(v).encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()[:16]


def _facts(validation, n, digest, sentence, extra) -> Dict[str, Any]:
    f = {"validation": None if validation is None else str(validation),
         "n": None if n is None else int(n),
         "rows_digest": None if digest is None else str(digest),
         "sentence": None if sentence is None else str(sentence)}
    for k, v in (extra or {}).items():
        if k not in f:
            f[str(k)] = v
    return f


def save_group(store, name: str, kind: str, members: Dict[str, int], validation=None, n=None, rows_digest=None,
               sentence=None, facts=None, created_at: str = "") -> int:
    """Keep runs as one group. `members` maps role -> experiment id (A, B, C ...), at least two runs, one role each,
    one run once, and a run in no other real group."""
    roles = [str(r) for r in members]
    ids = [int(members[r]) for r in members]
    if len(ids) < MIN_RUNS:
        raise MlError("A group needs at least %d runs, %d given." % (MIN_RUNS, len(ids)))
    if len(set(ids)) != len(ids):
        raise MlError("A run can be in a group once: %s." % ids)
    if any(not r.strip() for r in roles):
        raise MlError("Every run of a group needs a role.")
    for i in ids:
        store._check_exp(i)
    con = store._con()
    try:
        con.execute("BEGIN IMMEDIATE")
        for i in ids:
            row = con.execute("SELECT group_id FROM experiment_group_member WHERE exp_id = ?", (i,)).fetchone()
            if row is not None:
                raise MlError("Experiment %d is already in group %d." % (i, row[0]))
        cur = con.execute("INSERT INTO experiment_group (name, kind, created_at, facts_json) VALUES (?,?,?,?)",
                          (str(name), str(kind), created_at, json.dumps(
                              _facts(validation, n, rows_digest, sentence, facts))))
        gid = int(cur.lastrowid)
        for pos, (r, i) in enumerate(zip(roles, ids)):
            con.execute("INSERT INTO experiment_group_member (group_id, exp_id, role, position) VALUES (?,?,?,?)",
                        (gid, i, r, pos))
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    return gid


def _real(con, gid: int) -> Optional[ExperimentGroup]:
    r = con.execute("SELECT id, name, kind, created_at, facts_json FROM experiment_group WHERE id = ?",
                    (int(gid),)).fetchone()
    if r is None:
        return None
    mem = con.execute("SELECT exp_id, role FROM experiment_group_member WHERE group_id = ? ORDER BY position",
                      (int(gid),)).fetchall()
    return ExperimentGroup(id=int(r[0]), key="group:%d" % int(r[0]), name=r[1], kind=r[2], created_at=r[3],
                           members=[{"exp_id": int(e), "role": ro} for e, ro in mem],
                           facts=json.loads(r[4] or "{}"))


def _legacy_groups(con, skip_ids) -> List[ExperimentGroup]:
    """Groups read from the UI's own marks (see the module words)."""
    rows = con.execute("SELECT id, name, created_at, data_json, tags, level FROM experiment ORDER BY id").fetchall()
    by_key = {}     # type: Dict[str, List[Any]]
    parsed = {}
    for (i, name, created, dj, tags, level) in rows:
        if int(i) in skip_ids:
            continue
        try:
            d = json.loads(dj or "{}")
        except ValueError:
            d = {}
        parsed[int(i)] = (name, created, d, level or "STR")
        key = None
        c = d.get("comparison") if isinstance(d, dict) else None
        if isinstance(c, dict) and c.get("group"):
            key = str(c["group"])
        else:
            for t in (tags or "").split(","):
                if t.startswith("comparison "):
                    key = t[len("comparison "):].strip() or None
                    break
        if key is not None:
            by_key.setdefault(key, []).append(int(i))
    out = []
    in_comparison = set()
    for key, ids in by_key.items():
        if len(ids) < MIN_RUNS:
            continue
        in_comparison.update(ids)
        members = []
        facts = _facts(None, None, None, None, None)
        for i in ids:
            name, created, d, level = parsed[i]
            c = d.get("comparison") if isinstance(d.get("comparison"), dict) else {}
            members.append({"exp_id": i, "role": str(c.get("variant") or "?")})
            if c.get("scheme") and facts["validation"] is None:
                facts["validation"] = str(c["scheme"])
            if c.get("n") is not None and facts["n"] is None:
                facts["n"] = int(c["n"])
        out.append(ExperimentGroup(id=None, key="legacy:%s" % key, name=key, kind=KIND_IMAGE,
                                   created_at=parsed[ids[0]][1], members=members, facts=facts, legacy=True))
    done = set()
    for i, (name, created, d, level) in parsed.items():
        p = d.get("pair") if isinstance(d, dict) else None
        if p is None or i in in_comparison or i in done:
            continue
        try:
            p = int(p)
        except (TypeError, ValueError):
            continue
        if p not in parsed or p in in_comparison or p in done:
            continue
        if (parsed[p][2] or {}).get("pair") not in (i, str(i)):
            continue
        a, b = sorted((i, p))
        done.update((a, b))
        out.append(ExperimentGroup(
            id=None, key="legacy:pair:%d-%d" % (a, b), name="%s / %s" % (parsed[a][0], parsed[b][0]),
            kind=KIND_PAIR, created_at=parsed[a][1],
            members=[{"exp_id": a, "role": parsed[a][3]}, {"exp_id": b, "role": parsed[b][3]}],
            facts=_facts(None, None, None, None, None), legacy=True))
    return out


def groups(store) -> List[ExperimentGroup]:
    """Every group: the real ones by id, then the ones read from the UI's old marks."""
    con = store._con()
    ids = [int(r[0]) for r in con.execute("SELECT id FROM experiment_group ORDER BY id").fetchall()]
    real = [_real(con, i) for i in ids]
    inside = {m["exp_id"] for g in real for m in g.members}
    return real + _legacy_groups(con, inside)


def get_group(store, group) -> ExperimentGroup:
    """One group by its integer id or its key ("group:3", "legacy:...")."""
    con = store._con()
    if isinstance(group, str) and group.startswith("legacy:"):
        for g in groups(store):
            if g.key == group:
                return g
        raise MlError("There is no group %s." % group)
    gid = int(str(group)[len("group:"):]) if isinstance(group, str) and group.startswith("group:") else int(group)
    g = _real(con, gid)
    if g is None:
        raise MlError("There is no group %s." % (group,))
    return g


def group_of(store, exp_id: int) -> Optional[ExperimentGroup]:
    """The group a run is in (real first, else a legacy one), None when it is in none."""
    store._check_exp(exp_id)
    con = store._con()
    r = con.execute("SELECT group_id FROM experiment_group_member WHERE exp_id = ?", (int(exp_id),)).fetchone()
    if r is not None:
        return _real(con, int(r[0]))
    for g in _legacy_groups(con, set()):
        if int(exp_id) in g.ids:
            return g
    return None


def _effect(g: ExperimentGroup, exp_id: int) -> GroupEffect:
    role = next(m["role"] for m in g.members if m["exp_id"] == int(exp_id))
    left = [i for i in g.ids if i != int(exp_id)]
    dissolved = len(left) < MIN_RUNS
    if g.legacy:
        dissolved = len(left) < MIN_RUNS
        words = ("Run %d (%s) is one of the %d runs of %s \"%s\" (kept by the old tag). %s" %
                 (exp_id, role, len(g.members), g.kind, g.name,
                  "One run is left, so the group is no longer read." if dissolved
                  else "The group stays with runs %s." % ", ".join(str(i) for i in left)))
    else:
        words = ("Run %d (%s) is one of the %d runs of %s \"%s\". %s" %
                 (exp_id, role, len(g.members), g.kind, g.name,
                  "The group is dissolved: run %s stays as an ordinary run." % left[0] if dissolved and left
                  else ("The group is dissolved." if dissolved
                        else "The group stays with runs %s." % ", ".join(str(i) for i in left))))
    return GroupEffect(group=g.key, group_id=g.id, kind=g.kind, exp_id=int(exp_id), role=str(role), left=left,
                       dissolved=dissolved, words=words)


def delete_effect(store, exp_id: int) -> Optional[GroupEffect]:
    """What deleting the run would do to its group, without deleting anything; None when it is in none."""
    g = group_of(store, exp_id)
    return None if g is None else _effect(g, exp_id)


def leave(con, exp_id: int) -> None:
    """Inside the delete's transaction: take the run out of its real group; dissolve a group left with one run."""
    r = con.execute("SELECT group_id FROM experiment_group_member WHERE exp_id = ?", (int(exp_id),)).fetchone()
    if r is None:
        return
    gid = int(r[0])
    con.execute("DELETE FROM experiment_group_member WHERE group_id = ? AND exp_id = ?", (gid, int(exp_id)))
    left = con.execute("SELECT COUNT(*) FROM experiment_group_member WHERE group_id = ?", (gid,)).fetchone()[0]
    if int(left) < MIN_RUNS:
        con.execute("DELETE FROM experiment_group_member WHERE group_id = ?", (gid,))
        con.execute("DELETE FROM experiment_group WHERE id = ?", (gid,))


def delete_group(store, group_id: int) -> None:
    """Remove a real group; its runs stay as they are."""
    con = store._con()
    if _real(con, int(group_id)) is None:
        raise MlError("There is no group %s." % (group_id,))
    with con:
        con.execute("DELETE FROM experiment_group_member WHERE group_id = ?", (int(group_id),))
        con.execute("DELETE FROM experiment_group WHERE id = ?", (int(group_id),))
