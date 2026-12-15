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


# renamed/images (acceptance B11, F4; decision D-37): one standard image folder copied byte for byte
# under names no built-in pattern reads: S012_TOPO2.tif (site 12, channel TOPO2, the built-in topo2 by
# D-37) and S012_INT.tif (channel INT: not the built-in "internal" unless a pattern names it so)
IMAGE_PATTERN = "S{site}_{channel}"
IMAGE_EXAMPLE = {"name": "S012_TOPO2.tif", "site": "012", "channel": "TOPO2"}


def renamed_image_name(channel, site):
    if channel == "internal":
        return "S%03d_INT.tif" % site
    return "S%03d_TOPO%s.tif" % (site, channel[-1])


def write_renamed_images(out, image_truth, record):
    """Copy the first standard image folder (`images/<LOT>/<WAFER>/`) to `renamed/images/<LOT>/<WAFER>/`
    under the S<site>_<CHANNEL> names; return the truth (None when the preset writes no image). The copy
    keeps the pixels, so features extracted from both folders of one site and channel are equal."""
    import shutil
    files = image_truth.get("files") or []
    if not files:
        return None
    first = sorted(image_truth["folders"])[0]
    lot, wafer = image_truth["folders"][first]
    folder = "renamed/images/%s/%s" % (lot, wafer)
    os.makedirs(os.path.join(out, folder), exist_ok=True)
    written = []
    for f in files:
        if not f["path"].startswith(first + "/"):
            continue
        name = renamed_image_name(f["channel"], f["SITE"])
        rel = folder + "/" + name
        shutil.copyfile(os.path.join(out, f["path"]), os.path.join(out, rel))
        record(rel, "image_unmatched")
        stem = os.path.splitext(name)[0]
        written.append({"path": rel, "source": f["path"], "LOTID": lot, "WAFERID": wafer, "SITE": f["SITE"],
                        "site_text": stem.split("_")[0][1:], "channel_text": stem.split("_")[1],
                        "builtin_channel": f["channel"],
                        # D-37: TOPO2 of a project pattern is the built-in topo2; INT stays INT
                        "channel": f["channel"] if f["channel"] != "internal" else "INT"})
    return {"folder": folder, "LOTID": lot, "WAFERID": wafer, "standard_folder": first,
            "n_images": len(written), "files": written,
            "patterns": [{"template": IMAGE_PATTERN}], "example": dict(IMAGE_EXAMPLE),
            "example_matches": "every S<n>_TOPO<k> file",
            "refused_template": "img_{channel}",
            "note": "with the pattern S{site}_{channel}: TOPOk folds into the built-in topok (D-37), INT stays "
                    "its own channel unless a pattern names it internal; every file is a byte copy of "
                    "standard_folder's file of the same site and channel"}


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
