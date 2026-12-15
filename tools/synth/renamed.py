"""`renamed/`: a SEM csv whose key columns and features carry other names (decision D-15; acceptance
B9 and B10), the same rows under the standard names, a second copy of the renamed file in another folder,
and the name map that turns one into the other. Imports nothing of semlab."""
import os

KEY_HEADERS = {        # canonical column -> the header this file uses; role as NameMap names it
    "WAFERXREL": ("X_REL", "x"), "WAFERYREL": ("Y_REL", "y"), "XINDEX": ("DIE_X", "xindex"),
    "YINDEX": ("DIE_Y", "yindex"), "LOTID": ("LOT", "lot"), "WAFERID": ("WAFER_NO", "wafer"),
    "SITE": ("FOV", "site"), "WAFERRADIUS": ("R_WAFER", "radius"), "RELATIVEID": ("POS_ID", "relativeid"),
    "CAREAREA": ("LANDING", "carearea"),
}
RULES = [["_nm$", ""]]                       # applied with re.sub, in order
ALIASES = {"EdgeRoughness": "EDGE_RGH_L1", "OverlayX": "OVL_X", "OverlayY": "OVL_Y"}
SOURCE = {"EDGE_RGH_L1": "EdgeRoughness", "OVL_X": "OverlayX", "OVL_Y": "OverlayY"}
# a map that makes two columns end on one name (B10: Save is blocked naming both)
COLLIDING_ALIASES = dict(ALIASES, EdgeRoughness="GLR_FSW_L0")
FLOAT_FORMAT = "%.6g"


def source_name(feature):
    return SOURCE.get(feature, feature + "_nm")


def write_renamed(out, wafer_df, features, record):
    """Write renamed/sem_standard.csv (canonical headers), renamed/sem_other_names.csv (the same rows,
    other headers, columns in another order) and renamed/copy/sem_other_names.csv; return the truth."""
    folder = os.path.join(out, "renamed")
    if not os.path.isdir(os.path.join(folder, "copy")):
        os.makedirs(os.path.join(folder, "copy"))
    std = wafer_df.copy()
    std.to_csv(os.path.join(folder, "sem_standard.csv"), index=False, float_format=FLOAT_FORMAT)
    record("renamed/sem_standard.csv", "sem_csv")
    ren = std.rename(columns=dict([(k, v[0]) for k, v in KEY_HEADERS.items()]
                                  + [(f, source_name(f)) for f in features]))
    keys = [v[0] for v in KEY_HEADERS.values()]
    order = [c for c in ren.columns if c not in keys][::-1] + keys      # features first, reversed
    ren = ren[order]
    for rel in ("renamed/sem_other_names.csv", "renamed/copy/sem_other_names.csv"):
        ren.to_csv(os.path.join(out, rel), index=False, float_format=FLOAT_FORMAT)
        record(rel, "other_csv")
    return {
        "standard": "renamed/sem_standard.csv",
        "path": "renamed/sem_other_names.csv",
        "copy": "renamed/copy/sem_other_names.csv",
        "n_rows": int(len(std)),
        "roles": {v[1]: v[0] for v in KEY_HEADERS.values()},
        "name_map": {"key_aliases": {v[1]: [v[0]] for v in KEY_HEADERS.values()},
                     "feature_rules": RULES, "feature_aliases": ALIASES},
        "colliding_aliases": COLLIDING_ALIASES,
        "colliding_sources": ["GLR_FSW_L0_nm", "EdgeRoughness"],
        "features": {source_name(f): f for f in features},
        "kind_without_map": "other_csv",
        "kind_with_map": "sem_csv",
    }
