"""Small synthetic frames for the semlab.data tests, after the geometry of data-formats.md section 4.

Die pitch 10 x 12, lower-left corner of die (xi, yi) at (10 xi, 12 yi). Group A: 2 rows x 6 columns at
x = 1 + 0.8 c, y = 2 + 1.5 r. Group B: one column of 4 at x = 7.5, y = 1 + 2 k. Group C: one point (5, 9).
TEM follows row 0 of group A through a profile that is neither monotonic nor symmetric."""
import atexit
import concurrent.futures
import copy
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import threading

import numpy as np
import pandas as pd

_TREES = {}     # (preset, seed) -> (root, truth): one fixture tree a process
_FUTURES = {}   # (preset, seed) -> (root, future of the truth): a tree a child process is writing (`prefetch`)
_POOL = []      # the one thread pool a process starts: each thread waits for one child process
_LOCK = threading.RLock()
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CHILD = ("import pickle, sys\n"
          "from tools.synth import make_fixtures\n"
          "truth = make_fixtures(sys.argv[1], preset=sys.argv[2], seed=int(sys.argv[3]))\n"
          "with open(sys.argv[4], 'wb') as fh:\n"
          "    pickle.dump(truth, fh)\n")
WORKERS = 4     # trees written at once (the 90 s of the suite's seven heavy trees, one after the other, are what it saves)


def _child_truth(top, root, preset, seed):
    """The truth of a tree written by a child process (same code, same seed: the tree a test of this process would write)."""
    pkl = os.path.join(top, preset + ".truth.pkl")
    subprocess.run([sys.executable, "-B", "-c", _CHILD, root, preset, str(seed), pkl], cwd=_ROOT, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with open(pkl, "rb") as fh:
        return pickle.load(fh)


def _root_of(preset, seed):
    top = tempfile.mkdtemp(prefix="semlab_tree_")
    atexit.register(shutil.rmtree, top, True)
    return top, os.path.join(top, preset)


def prefetch(*presets, seed=7):
    """Start writing these trees in child processes (WORKERS at once) so the tests that read them find them written: the
    seven heavy trees took 90 s one after the other inside the first test to want each. Nothing is waited for here;
    `fixture_tree` takes the tree when asked (and writes it itself if its child failed). SEMLAB_NO_PREFETCH=1 turns it off."""
    if os.environ.get("SEMLAB_NO_PREFETCH"):
        return
    with _LOCK:
        if not _POOL:
            _POOL.append(concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS))
        for preset in presets:
            if (preset, seed) in _TREES or (preset, seed) in _FUTURES:
                continue
            top, root = _root_of(preset, seed)
            _FUTURES[(preset, seed)] = (root, _POOL[0].submit(_child_truth, top, root, preset, seed))


def prefetching(*presets, seed=7):
    """A module's `load_tests = synth.prefetching("per_wafer")`: the loader calls it for a module it loads by name or by
    discovery (not for one another module only imports from), and the module's trees start being written."""
    def load_tests(loader, tests, pattern):
        prefetch(*presets, seed=seed)
        return tests
    return load_tests


def fixture_tree(preset, seed=7):
    """(root, truth) of `tools.synth.make_fixtures(preset, seed)`, written once a test process and shared (each
    per_wafer tree took 7 s and five tests wrote one: the suite's 240 s budget). The tree is read only: a test that
    changes a file writes a tree of its own."""
    key = (preset, seed)
    with _LOCK:
        hit = _TREES.get(key)
        pending = None if hit else _FUTURES.pop(key, None)
    if hit is None and pending is not None:
        root, fut = pending
        try:
            hit = (root, fut.result())
        except Exception:                       # the child failed: write the tree here, as before prefetch
            shutil.rmtree(root, ignore_errors=True)
        with _LOCK:
            if hit is not None:
                _TREES[key] = hit
    if hit is None:
        from tools.synth import make_fixtures
        top, root = _root_of(preset, seed)
        hit = (root, make_fixtures(root, preset=preset, seed=seed))
        with _LOCK:
            _TREES[key] = hit
    return hit[0], copy.deepcopy(hit[1])

_MASTERS = {}   # (preset, seed) -> folder of a workspace that scanned the tree's sem folder and read each care area's whole collection


def workspace_copy(preset, dest, seed=7, careareas=("500", "1000")):
    """Folder `dest` holds a copy of the workspace of `fixture_tree(preset)`'s sem folder, made once a process: scanned, and
    the whole collection of each care area read once (the member tables, keys and summaries of those loads are in its cache,
    as they are in the test's workspace once its first load has run; the facts of a `dies=` load and the collection facts
    are not: a test builds them). The master is never opened by a test, so a test that writes (a TEM dataset, a collection
    setting, a cache file) writes into its copy and no test depends on another or on the order. Returns `dest`."""
    from semlab.data import ALL_SEM, Workspace
    key = (preset, seed)
    with _LOCK:
        master = _MASTERS.get(key)
        if master is None:
            root, _ = fixture_tree(preset, seed)
            top = tempfile.mkdtemp(prefix="semlab_master_")
            atexit.register(shutil.rmtree, top, True)
            master = os.path.join(top, "ws")
            ws = Workspace(master)
            try:
                ws.scan_source(ws.add_source(os.path.join(root, "sem")))
                for ca in careareas:
                    ws.load_sem_collection(ALL_SEM, carearea=ca)
            finally:
                ws.close()
            _MASTERS[key] = master
    shutil.copytree(master, dest)
    return dest


A_FEATURES = ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_TCD_L0", "GLR_BCD_L0", "GLR_HGT_L0", "GLR_SWA_L0"]
B_FEATURES = ["EDGE_RGH_L1", "EDGE_LWR_L1", "EDGE_LER_L1", "EDGE_CDU_L1"]
C_FEATURES = ["OVL_X", "OVL_Y"]
FEATURES = A_FEATURES + B_FEATURES + C_FEATURES
SHAPE = np.array([0.0, 1.6, 0.4, -1.2, 0.9, -0.5])
PITCH_X, PITCH_Y = 10.0, 12.0


def dies_within(radius):
    out = []
    for xi in range(-6, 7):
        for yi in range(-6, 7):
            if np.hypot(PITCH_X * xi + 5.0, PITCH_Y * yi + 6.0) <= radius:
                out.append((xi, yi))
    return out


def make_data(wafers=(("LOT01", "W01"),), radius=25.0, seed=7, careareas=("LE500",), jitter=0.005,
              die_relative=False, drop=None, noise=0.15, sites="die"):
    """(sem frame in csv shape with -999, tem long frame with T1..T6).

    drop: optional set of (lot, wafer, xi, yi, group, r, c) points to leave out.
    sites: 'die' (one SITE per die, the owner's current data), 'multi' (row 0 of group A in one site,
    everything else in a second), 'group' (one site per row of A, one for B, one for C)."""
    rng = np.random.RandomState(seed)
    rows = []
    tem_rows = []
    drop = drop or set()
    for lot, waf in wafers:
        site = 0
        for xi, yi in dies_within(radius):
            amp = rng.uniform(0.7, 1.3)
            off = rng.normal(0, 1.0)
            latent = SHAPE * amp + off
            row1 = rng.normal(0, 1.0, 6)
            fsw = 40 + latent + rng.normal(0, noise, 6)
            bsw = 38 + 0.6 * latent + rng.normal(0, noise, 6)
            tem = 20 + 3.0 * (fsw - 40) - 2.0 * (bsw - 38) + rng.normal(0, 0.30, 6)
            for j in range(6):
                tem_rows.append((lot, waf, xi, yi, "T%d" % (j + 1), j, tem[j]))
            ox, oy = (0.0, 0.0) if die_relative else (PITCH_X * xi, PITCH_Y * yi)
            if sites == "die":
                site_of = [site + 1] * 4
                site += 1
            elif sites == "multi":
                site_of = [site + 1, site + 2, site + 2, site + 2]
                site += 2
            else:
                site_of = [site + 1, site + 2, site + 3, site + 4]
                site += 4
            relid = 0
            pts = []
            for r in range(2):
                for c in range(6):
                    vals = {}
                    if r == 0:
                        vals["GLR_FSW_L0"], vals["GLR_BSW_L0"] = fsw[c], bsw[c]
                    else:
                        vals["GLR_FSW_L0"], vals["GLR_BSW_L0"] = 40 + row1[c], 38 + 0.5 * row1[c]
                    base = rng.normal(0, 1)
                    vals["GLR_TCD_L0"] = 30 + base
                    vals["GLR_BCD_L0"] = 32 + base + rng.normal(0, 0.05)
                    vals["GLR_HGT_L0"] = 60 + rng.normal(0, 1)
                    vals["GLR_SWA_L0"] = 88 + rng.normal(0, 1)
                    pts.append(("A", r, c, 1.0 + 0.8 * c, 2.0 + 1.5 * r, site_of[r], vals))
            for k in range(4):
                vals = {f: rng.normal(5, 1) for f in B_FEATURES}
                pts.append(("B", k, 0, 7.5, 1.0 + 2.0 * k, site_of[2], vals))
            pts.append(("C", 0, 0, 5.0, 9.0, site_of[3], {f: rng.normal(0, 1) for f in C_FEATURES}))
            for g, r, c, x, y, s, vals in pts:
                relid += 1
                if (lot, waf, xi, yi, g, r, c) in drop:
                    continue
                for ca_i, ca in enumerate(careareas):
                    if g == "C" and ca_i > 0:
                        continue
                    jx, jy = rng.uniform(-jitter, jitter, 2)
                    row = {"LOTID": lot, "WAFERID": waf, "SITE": s, "XINDEX": xi, "YINDEX": yi,
                           "RELATIVEID": relid, "CAREAREA": ca,
                           "WAFERXREL": ox + x + jx, "WAFERYREL": oy + y + jy}
                    row["WAFERRADIUS"] = float(np.hypot(row["WAFERXREL"], row["WAFERYREL"]))
                    for f in FEATURES:
                        v = vals.get(f, -999.0)
                        row[f] = v * (1.03 if (ca_i > 0 and v != -999.0) else 1.0)
                    rows.append(row)
    sem = pd.DataFrame(rows, columns=["LOTID", "WAFERID", "SITE", "XINDEX", "YINDEX", "RELATIVEID", "CAREAREA",
                                      "WAFERXREL", "WAFERYREL", "WAFERRADIUS"] + FEATURES)
    tem = pd.DataFrame(tem_rows, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM"])
    tem = tem.astype({"XINDEX": np.int64, "YINDEX": np.int64, "ORD": np.int64})
    return sem, tem


def as_loaded(sem):
    """The frame as load_sem_csv would return it: -999 read as NaN."""
    out = sem.copy()
    for f in FEATURES:
        out[f] = out[f].where(out[f] != -999.0, np.nan).astype(float)
    return out


def tem_variant(tem, kind):
    """Long TEM frames for the alignment cases of data-formats.md section 4."""
    t = tem.copy()
    if kind == "forward":
        return t
    if kind == "reversed":
        t["ORD"] = 5 - t["ORD"]
        t["STRUCTURE"] = ["T%d" % (o + 1) for o in t["ORD"]]
        return t.sort_values(["LOTID", "WAFERID", "XINDEX", "YINDEX", "ORD"]).reset_index(drop=True)
    if kind == "short":  # structures 1..4 of the six
        t = t.loc[t["ORD"].between(1, 4)].copy()
        t["ORD"] = t["ORD"] - 1
        t["STRUCTURE"] = ["T%d" % (o + 1) for o in t["ORD"]]
        return t.reset_index(drop=True)
    if kind == "long":  # one invented value before and after the six
        rng = np.random.RandomState(3)
        extra = []
        for key, g in t.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"]):
            extra.append(key + ("T0", -1, float(rng.normal(20, 3))))
            extra.append(key + ("T7", 6, float(rng.normal(20, 3))))
        t = pd.concat([t, pd.DataFrame(extra, columns=t.columns)], ignore_index=True)
        t["ORD"] = t["ORD"] + 1
        t["STRUCTURE"] = ["T%d" % (o + 1) for o in t["ORD"]]
        return t.sort_values(["LOTID", "WAFERID", "XINDEX", "YINDEX", "ORD"]).reset_index(drop=True)
    raise ValueError(kind)


def write_csv(df, path, sep=","):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False, sep=sep)
    return path


def on_collection(ws, tem, collection_id=0, name=None):
    """A TEM long form as the collection spells its wafers (W5, D-41..D-45): the values stored as a TEM dataset
    of their own and read back through `Workspace.tem_for` (by dataset a wafer is the csv's name)."""
    names = set(ws.tem_datasets()["name"]) if len(ws.tem_datasets()) else set()
    k = 0
    while (name or "tem %d" % k) in names:
        k += 1
    structs = list(tem.attrs.get("structures") or [])
    if not structs:
        structs = (tem.sort_values("ORD", kind="mergesort")["STRUCTURE"].drop_duplicates().tolist() if "ORD" in tem
                   else sorted(tem["STRUCTURE"].unique()))
    tid = ws.create_tem_dataset(name or "tem %d" % k, tem, structs)
    return ws.tem_for(tid, collection_id)


def by_ids(ws, *collection_ids):
    """Pin a workspace's ALL_SEM (and the collections named) to wafer_by 'ids': a test of the lot + wafer id rules
    (the rule of a wafer held twice, an empty lot and wafer) as they were before W5."""
    ws.set_sem_collection(0, wafer_by="ids")
    for c in collection_ids:
        ws.set_sem_collection(c, wafer_by="ids")
    return ws


def tiny_tiff(path, size=(16, 12), mode="L", value=None):
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    w, h = size
    if mode == "I;16":
        arr = (np.arange(w * h, dtype=np.uint16).reshape(h, w) * 100) if value is None else np.full((h, w), value, np.uint16)
        Image.fromarray(arr).save(path)  # uint16 -> mode I;16
    elif mode == "RGB":
        arr = np.zeros((h, w, 3), dtype=np.uint8)
        arr[..., 0] = 255
        Image.fromarray(arr).save(path)
    else:
        arr = (np.arange(w * h).reshape(h, w) % 256).astype(np.uint8)
        Image.fromarray(arr).save(path)
    return path


# ------------------------------------------------------------------- names that differ (D-15, `renamed/`)

RENAMED_KEYS = {"WAFERXREL": "X_REL", "WAFERYREL": "Y_REL", "XINDEX": "DIE_X", "YINDEX": "DIE_Y",
                "LOTID": "LOT", "WAFERID": "WAFER", "SITE": "FOV", "CAREAREA": "CA"}


def renamed_sem(sem):
    """The csv of data-formats.md `renamed/sem_other_names.csv` from a standard frame in csv shape: other
    key headers, every feature with the prefix M1_, OVL_X and OVL_Y called M1_OVL_DX and M1_OVL_DY;
    RELATIVEID and WAFERRADIUS left out. The values are the standard file's."""
    out = sem.drop(columns=[c for c in ("RELATIVEID", "WAFERRADIUS") if c in sem.columns])
    ren = dict(RENAMED_KEYS)
    for f in FEATURES:
        ren[f] = "M1_" + {"OVL_X": "OVL_DX", "OVL_Y": "OVL_DY"}.get(f, f)
    return out.rename(columns=ren)


def renamed_name_map():
    """The NameMap of truth.json "renamed": the key aliases, the rule ^M1_ to nothing, two exact aliases."""
    from semlab.data import NameMap
    roles = {"WAFERXREL": "x", "WAFERYREL": "y", "XINDEX": "xindex", "YINDEX": "yindex", "LOTID": "lot",
             "WAFERID": "wafer", "SITE": "site", "CAREAREA": "carearea"}
    return NameMap(key_aliases={roles[k]: [v] for k, v in RENAMED_KEYS.items()},
                   feature_rules=[("^M1_", "")],
                   feature_aliases={"OVL_DX": "OVL_X", "OVL_DY": "OVL_Y"})


# ------------------------------------------------------------------------------------- the `real` preset

REAL_WAFERS = (("LOT01", "W01"), ("LOT01", "W02"))
REAL_DIES = [(xi, yi) for yi in range(-2, 3) for xi in range(-2, 3)]  # 25 per wafer


GRID_ROWS, GRID_COLS = 30, 20  # the owner's grid (D-13)


class Real(object):
    """The `real` preset of data-formats.md section 4, built with numpy (no loop over rows).

    layout 'grid': group A is 30 rows x 20 columns at x = 0.5 + 0.45 c, y = 0.5 + 0.35 r;
    layout 'line': group A is 1 row x 600 columns at x = 0.01 + 0.015 c, y = 5.0.
    Group B: 6 x 10 positions at x = 0.5 + 0.9 c, y = 10.6 + 0.2 r; group C: one point (9.8, 11.8).
    Attributes: sem (csv shape with -999), keys (one row per die), rc (A's (row, col) per position),
    tem (dies x 600 TEM matrix following the relation of FSW and BSW)."""

    def __init__(self, layout="grid", careareas=("LE500", "LE1000"), jitter=0.005, seed=7, sites="die",
                 relation=True, wafers=REAL_WAFERS, dies=REAL_DIES, profile_seed=None, rows=None):
        """profile_seed: draw the per-row latent profile from its own seed (the same profile in another
        csv of the project: Real(seed=8, profile_seed=7, wafers=LOT02_WAFERS) shares Real()'s profile).
        rows: keep only these rows of group A's grid (LOT03_fewer_rows keeps 2..29)."""
        rng = np.random.RandomState(seed)
        prng = np.random.RandomState(profile_seed) if profile_seed is not None else rng
        self.layout = layout
        keys = [(lot, waf, xi, yi) for lot, waf in wafers for xi, yi in dies]
        self.keys = pd.DataFrame(keys, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX"])
        D = len(keys)
        if layout == "grid":
            r, c = np.divmod(np.arange(600), GRID_COLS)
            ax, ay = 0.5 + 0.45 * c, 0.5 + 0.35 * r
            prof = prng.normal(0, 1.0, (GRID_ROWS, GRID_COLS)).ravel()
        else:
            r, c = np.zeros(600, dtype=int), np.arange(600)
            ax, ay = 0.01 + 0.015 * c, np.full(600, 5.0)
            prof = prng.normal(0, 1.0, 600)
        self.rc = np.stack([r, c], axis=1)
        amp = rng.uniform(0.7, 1.3, D)
        off = rng.normal(0, 1.0, D)
        latent = prof[None, :] * amp[:, None] + off[:, None]
        fsw = 40 + latent + rng.normal(0, 0.15, (D, 600))
        bsw = 38 + 0.6 * latent + rng.normal(0, 0.15, (D, 600))
        # D-12: a die-wide TEM offset carried by GLR_HGT_L0 (+0.5 d at every position, TEM +0.75 d)
        self.die_offset = rng.normal(0, 0.6, D)
        if relation:
            self.tem = (20 + 3.0 * (fsw - 40) - 2.0 * (bsw - 38) + 0.75 * self.die_offset[:, None]
                        + rng.normal(0, 0.30, (D, 600)))
        else:
            self.tem = 20 + rng.normal(0, 1.0, (D, 600))
        base = rng.normal(0, 1, (D, 600))
        a_vals = {"GLR_FSW_L0": fsw, "GLR_BSW_L0": bsw, "GLR_TCD_L0": 30 + base,
                  "GLR_BCD_L0": 32 + base + rng.normal(0, 0.05, (D, 600)),
                  "GLR_HGT_L0": 60 + 0.5 * self.die_offset[:, None] + rng.normal(0, 1, (D, 600)),
                  "GLR_SWA_L0": 88 + rng.normal(0, 1, (D, 600))}
        br, bc = np.divmod(np.arange(60), 10)
        bx, by = 0.5 + 0.9 * bc, 10.6 + 0.2 * br
        b_vals = {f: rng.normal(5, 1, (D, 60)) for f in B_FEATURES}
        c_vals = {f: rng.normal(0, 1, (D, 1)) for f in C_FEATURES}
        # sites: one per die, or row 0 of group A in its own site
        die_no = np.tile(np.arange(len(dies)), len(wafers))
        if sites == "die":
            a_site = np.repeat(die_no[:, None] + 1, 600, axis=1)
            other_site = die_no + 1
        else:
            a_site = np.repeat(2 * die_no[:, None] + 2, 600, axis=1)
            a_site[:, r == 0] = (2 * die_no + 1)[:, None]
            other_site = 2 * die_no + 2
        parts = []
        for ca_i, ca in enumerate(careareas):
            scale = 1.03 if ca_i else 1.0
            for g, px, py, vals, site in (("A", ax, ay, a_vals, a_site),
                                          ("B", bx, by, b_vals, np.repeat(other_site[:, None], 60, axis=1)),
                                          ("C", np.array([9.8]), np.array([11.8]), c_vals, other_site[:, None])):
                if g == "C" and ca_i:
                    continue
                P = len(px)
                d = np.repeat(np.arange(D), P)
                p = np.tile(np.arange(P), D)
                n = len(d)
                xi = self.keys["XINDEX"].to_numpy()[d]
                yi = self.keys["YINDEX"].to_numpy()[d]
                x = PITCH_X * xi + px[p] + rng.uniform(-jitter, jitter, n)
                y = PITCH_Y * yi + py[p] + rng.uniform(-jitter, jitter, n)
                cols = {"LOTID": self.keys["LOTID"].to_numpy()[d], "WAFERID": self.keys["WAFERID"].to_numpy()[d],
                        "SITE": site.ravel(), "XINDEX": xi, "YINDEX": yi,
                        "RELATIVEID": p + 1 + {"A": 0, "B": 600, "C": 660}[g], "CAREAREA": ca,
                        "WAFERXREL": x, "WAFERYREL": y, "WAFERRADIUS": np.hypot(x, y)}
                for f in FEATURES:
                    cols[f] = vals[f].ravel() * scale if f in vals else np.full(n, -999.0)
                parts.append(pd.DataFrame(cols))
        self.sem = pd.concat(parts, ignore_index=True)
        if rows is not None:
            rid = self.sem["RELATIVEID"].to_numpy()
            is_a = rid <= 600
            a_row = self.rc[np.clip(rid - 1, 0, 599), 0]
            keep = ~is_a | np.isin(a_row, list(rows))
            self.sem = self.sem.loc[keep].reset_index(drop=True)
        self.rng = rng

    def loaded(self, carearea="LE500"):
        """The frame after load_sem_csv, filtered to one care area (None keeps both)."""
        df = as_loaded(self.sem)
        if carearea is not None:
            df = df.loc[df["CAREAREA"] == carearea].reset_index(drop=True)
        return df

    def _long(self, die_idx, positions, values=None):
        """Long TEM: for each die in die_idx, structure k is A position positions[k] (or values[:, k])."""
        n = len(positions)
        d = np.repeat(np.asarray(die_idx), n)
        k = np.tile(np.arange(n), len(die_idx))
        if values is None:
            v = self.tem[np.asarray(die_idx)][:, positions].ravel()
        else:
            v = values.ravel()
        out = pd.DataFrame({"LOTID": self.keys["LOTID"].to_numpy()[d], "WAFERID": self.keys["WAFERID"].to_numpy()[d],
                            "XINDEX": self.keys["XINDEX"].to_numpy()[d].astype(np.int64),
                            "YINDEX": self.keys["YINDEX"].to_numpy()[d].astype(np.int64),
                            "STRUCTURE": ["T%d" % (j + 1) for j in k], "ORD": k.astype(np.int64), "TEM": v})
        return out

    def tem_dies(self, per_wafer=12):
        """12 dies per wafer, spread over the wafer (every other die)."""
        n = len(REAL_DIES)
        pick = np.linspace(0, n - 1, per_wafer).round().astype(int)
        return np.concatenate([pick + w * n for w in range(len(self.keys) // n)])

    def position(self, row, col):
        hit = np.flatnonzero((self.rc[:, 0] == row) & (self.rc[:, 1] == col))
        return int(hit[0])

    def case(self, name):
        """(long TEM frame, expected AlignmentSpec as a tuple kind, axis, index, reverse, offset).
        The grid cases follow data-formats.md "The real preset" (30 rows by 20 columns)."""
        dies = self.tem_dies()
        row7 = [self.position(7, c) for c in range(GRID_COLS)] if self.layout == "grid" else list(range(600))
        if name == "grid_row":
            pos = [self.position(7, c) for c in range(2, 18)]
            return self._long(dies, pos), ("series", "row", 7, False, 2)
        if name == "grid_row_reversed":
            pos = [self.position(7, c) for c in range(17, 1, -1)]
            return self._long(dies, pos), ("series", "row", 7, True, 2)
        if name == "grid_col":
            pos = [self.position(r, 11) for r in range(3, 27)]
            return self._long(dies, pos), ("series", "col", 11, False, 3)
        if name == "grid_row_2dies":
            n = len(REAL_DIES)
            two = np.array([w * n + n // 2 for w in range(min(2, len(self.keys) // n))])
            return self._long(two, row7), ("series", "row", 7, False, 0)
        if name == "grid_row_full":
            return self._long(dies, row7), ("series", "row", 7, False, 0)
        if name == "grid_long":
            pos = row7
            inner = self.tem[dies][:, pos]
            rng = np.random.RandomState(11)
            vals = np.hstack([rng.normal(20, 3, (len(dies), 2)), inner, rng.normal(20, 3, (len(dies), 2))])
            return self._long(dies, list(range(len(pos) + 4)), vals), ("series", "row", 7, False, -2)
        if name == "line_part":
            return self._long(dies, list(range(200, 280))), ("series", "row", 0, False, 200)
        if name == "line_full":
            return self._long(np.arange(len(self.keys)), list(range(600))), ("series", "row", 0, False, 0)
        if name == "per_die":
            vals = self.tem[:, row7].mean(axis=1)[:, None]  # the mean of row 7's 20 structures
            return self._long(np.arange(len(self.keys)), [0], vals), ("die", "row", 0, False, 0)
        raise ValueError(name)


LOT02_WAFERS = (("LOT02", "W01"), ("LOT02", "W02"))
LOT03_WAFERS = (("LOT03", "W01"),)


def project_csvs(seed=7):
    """The three grid csv files of one project (data-formats.md section 4): LOT01_grid, LOT02_grid (same
    profile per row, its own amplitudes, offsets and noise) and LOT03_fewer_rows (rows 2..29 only, so the
    project's row 7 is its own row 5)."""
    lot01 = Real("grid", seed=seed)
    lot02 = Real("grid", seed=seed + 1, profile_seed=seed, wafers=LOT02_WAFERS)
    lot03 = Real("grid", seed=seed + 2, profile_seed=seed, wafers=LOT03_WAFERS, rows=range(2, GRID_ROWS))
    return lot01, lot02, lot03
