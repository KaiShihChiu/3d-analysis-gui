"""A SEM collection read one member at a time (W3-ui-predict-per-csv; contracts 1.6 D-39, 1.8, D-25, D-27, D-31,
D-35).

Predicting on a collection of many large csv needs each member's rows alone, as they stand in the stack, and
what the stack decides on the whole members, without holding the stack. Both are public calls of semlab.data
since W3-data-collection-plan (W3-ui-align-large moved this module onto them, E-276):

- `plan_collection` is `Workspace.collection_plan`: the feature list (`features="union"`, then D-31), the
  columns, the first member's roles, the merged source names, each member's file stamp, the wafer rules and
  the stack's location groups, read from the collection's facts (warm: no csv row is read; a collection's
  first plan builds the facts once, with the progress of each csv and Cancel between them). Its `warnings`
  are the collection load's; when no member loads it raises `WorkspaceError`.
- `member_table` is `Workspace.load_sem_member`: each member's rows, one at a time, exactly as the stack holds
  them, with a SemTable that `inference_output` reads.

Thread side only.
"""
from typing import Any, Dict, List, Optional, Set, Tuple


class Plan(object):
    """What the stack of a collection decides on its whole members, without its rows. The attributes
    `resolved_alignments` reads (collection, area, groups, dataset_id) are those of a Prepared."""

    def __init__(self) -> None:
        self.dataset_id = 0            # the context's SEM value (negative for a collection)
        self.collection = None         # type: Optional[int]
        self.name = ""
        self.area = ""
        self.area_norm = ""
        self.n_members = 0
        self.features = []             # type: List[str]   after D-31, in the stack's order
        self.union = []                # type: List[str]   before D-31 (the columns are read with it)
        self.columns = []              # type: List[str]   the stack's columns before SOURCE, SOURCEID
        self.meta = []                 # type: List[str]   the metadata columns every member has
        self.roles = None              # type: Any
        self.source_names = {}         # type: Dict[str, str]
        self.sources = []              # type: List[Tuple[int, str]]   the members that give rows
        self.files = {}                # type: Dict[int, Tuple[str, int, int]]
        self.n_dropped = {}            # type: Dict[int, int]
        self.drop_wafers = {}          # type: Dict[int, Set[Tuple[str, str]]]
        self.groups = []               # type: List[Any]   semlab.data LocationGroup (key, name, features, n_rows)
        self.group_of = {}             # type: Dict[str, Any]
        self.warnings = []             # type: List[str]   the collection load's warnings
        self.data_plan = None          # type: Any   semlab.data.CollectionPlan
        self.where = {}                # type: Dict[str, List[str]]   D-48: the scope's Rows condition ({}: every row)


def _ids_and_names(ws: Any, cid: int) -> List[Tuple[int, str]]:
    cl = ws.sem_collections()
    hit = cl.loc[cl["id"] == int(cid)]
    if not len(hit):
        raise KeyError("There is no SEM collection %d." % int(cid))
    names = {int(r.id): str(r.name) for r in ws.sem_datasets().itertuples()}
    return [(int(m), names.get(int(m), str(m))) for m in (hit["members"].iloc[0] or [])]


def plan_collection(ctx: Any, ws: Any, sem_key: int, carearea: Any, frac: Tuple[float, float] = (0.0, 1.0),
                    names: Optional[Tuple[str, int]] = None, where: Any = None) -> Plan:
    """What the stack decides (module docstring), from `Workspace.collection_plan`. `frac` is the share of the
    job's progress this takes. Members that do not load are left out, as the stack leaves them. `where` (D-48):
    the data scope's Rows condition ({} or None: every row); the plan is then the kept rows' and `member_table`
    reads each member under it."""
    from semlab.ui.rows import clean_where
    w = clean_where(where)
    from semlab.data.schema import normalize_carearea
    from semlab.ui.project import collection_id
    cid = collection_id(sem_key)
    plan = Plan()
    plan.dataset_id = int(sem_key)
    plan.collection = cid
    plan.n_members = len(_ids_and_names(ws, cid))
    plan.name = names[0] if names else ""
    cas = list(ws.collection_careareas(cid)) or [""]
    plan.area = carearea if carearea in cas else cas[0]          # as prepare_table names it
    plan.area_norm = normalize_carearea(plan.area)               # as load_sem_collection filters
    a, b = frac
    # progress comes only when the facts are built (the first plan of a collection, or after a csv changed):
    # "Reading LOT03 (3 of 20)" then says why the first Predict takes longer
    more = {"where": w} if w else {}
    cp = ws.collection_plan(cid, carearea=plan.area_norm, features="union", cancel=ctx.cancelled,
                            progress=lambda f, m="": ctx.progress(
                                a + (b - a) * (f or 0.0),
                                ("%s: the collection's facts, built once" % m) if m else "Reading the csv"),
                            **more)
    plan.data_plan = cp
    plan.where = w
    plan.features, plan.union, plan.columns, plan.meta = list(cp.features), list(cp.union), list(cp.columns), list(cp.meta)
    plan.roles, plan.source_names, plan.sources = cp.roles, dict(cp.source_names), list(cp.sources)
    plan.files, plan.n_dropped, plan.drop_wafers = dict(cp.files), dict(cp.n_dropped), dict(cp.drop_wafers)
    plan.groups, plan.group_of, plan.warnings = list(cp.groups), dict(cp.group_of), list(cp.warnings)
    return plan


def member_table(ctx: Any, ws: Any, plan: Plan, did: int, name: str) -> Tuple[Any, Any]:
    """(SemTable for inference_output, frame for the builders) of one member (`Workspace.load_sem_member`,
    warm: from the table cache): its rows as the stack holds them. None, None when it gives no row."""
    w = getattr(plan, "where", None) or {}
    table = ws.load_sem_member(plan.data_plan, did, cancel=ctx.cancelled, **({"where": w} if w else {}))
    if table is None:
        return None, None
    return table, table.df
