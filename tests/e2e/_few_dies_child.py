"""Child process of E26's large case (test_e_few_dies.LargeFewDiesTest): one step per process, so the
process peak it reports is that step's alone. No window.

    python -m tests.e2e._few_dies_child warm    ROOT WS     scan, the TEM dataset, a load to fill the caches
    python -m tests.e2e._few_dies_child measure ROOT WS     the warm dies= load and the two tables, timed

Prints one line `E26_RESULT <json>`.
"""
import json
import os
import sys
import time

KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]


def peak_mb():
    """The process's peak working set in MB (Windows; NaN elsewhere)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        c = PMC()
        c.cb = ctypes.sizeof(PMC)
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.GetCurrentProcess.argtypes = []
        info = ctypes.windll.psapi.GetProcessMemoryInfo
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        info.restype = wintypes.BOOL
        if not info(k.GetCurrentProcess(), ctypes.byref(c), c.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return c.PeakWorkingSetSize / 1e6
    return float("nan")          # the owner's machine is Windows; elsewhere the peak is not shown


def main(mode, root, wsdir):
    from semlab import data
    with open(os.path.join(root, "truth.json")) as f:
        truth = json.load(f)
    ca = truth["carearea"]
    out = {"mode": mode}
    ws = data.Workspace(wsdir)
    if mode == "warm":
        t0 = time.perf_counter()
        src = ws.add_source(os.path.join(root, "sem"))
        ws.scan_source(src)
        path = os.path.join(root, truth["tem"]["path"])
        tem = data.load_tem_csv(path, data.sniff_tem_csv(path).mapping)
        ws.create_tem_dataset("few dies", tem, truth["tem"]["structures"], origin="file")
        ws.load_sem_collection(data.ALL_SEM, carearea=ca, dies=tem)         # cold: fills the caches
        out["cold_s"] = time.perf_counter() - t0
    else:
        tid = int(ws.tem_datasets()["id"].iloc[0])
        tem = ws.tem_values(tid)
        t0 = time.perf_counter()
        tbl = ws.load_sem_collection(data.ALL_SEM, carearea=ca, dies=tem)
        t1 = time.perf_counter()
        df, _ = data.add_local_coords(tbl.df)
        feats = data.features_in_carearea(df, list(tbl.features))
        t2 = time.perf_counter()
        spec = data.AlignmentSpec(**truth["tem"]["spec"])
        al = {g.key: (spec if "GLR_FSW_L0" in g.features else data.AlignmentSpec(kind="die"))
              for g in data.location_groups(df, feats)}
        t3 = time.perf_counter()
        mt = data.build_model_table(df, feats, tem, al)
        dt = data.build_die_table(df, feats, tem, alignments=al)
        t4 = time.perf_counter()
        out.update({
            "load_s": t1 - t0, "coords_s": t2 - t1, "groups_s": t3 - t2, "tables_s": t4 - t3,
            "total_s": (t1 - t0) + (t2 - t1) + (t4 - t3),
            "rows": int(len(tbl.df)), "warnings": list(tbl.warnings),
            "frame_dies": [list(map(str, k)) for k in tbl.df[KEYS].drop_duplicates().itertuples(index=False)],
            "str_rows": int(len(mt.df)), "str_dies": int(len(mt.df[KEYS].drop_duplicates())),
            "str_with_tem": int(mt.df["TEM"].notna().sum()),
            "str_with_fsw": int(mt.df["GLR_FSW_L0"].notna().sum()) if "GLR_FSW_L0" in mt.df else 0,
            "die_rows": int(len(dt.df)),
            "die_dies": [list(map(str, k)) for k in dt.df[KEYS].drop_duplicates().itertuples(index=False)],
            "enters": dict(mt.report.get("enters", {})),
        })
    out["peak_mb"] = peak_mb()
    print("E26_RESULT " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
