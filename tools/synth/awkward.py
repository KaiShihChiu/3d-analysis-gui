"""The awkward cases of data-formats.md section 4, written under `<out>/awkward/` by every preset.

Each is cut from the first wafer's SEM rows (canonical headers, -999 already in place)."""
import os

import numpy as np
import pandas as pd
from PIL import Image

FLOAT_FORMAT = "%.6g"

MIXED_CASE_HEADERS = {
    "LOTID": "LotId", "WAFERID": "waferID", "SITE": "Site", "XINDEX": " xindex ", "YINDEX": "YIndex ",
    "RELATIVEID": "RelativeId", "CAREAREA": "CareArea", "WAFERXREL": "WaferXRel",
    "WAFERYREL": "waferyrel", "WAFERRADIUS": "WaferRadius",
}
ROLE_OF_KEY = {
    "WAFERXREL": "x", "WAFERYREL": "y", "XINDEX": "xindex", "YINDEX": "yindex", "LOTID": "lot",
    "WAFERID": "wafer", "SITE": "site", "WAFERRADIUS": "radius", "RELATIVEID": "relativeid",
    "CAREAREA": "carearea",
}


def _first_dies(df, n):
    dies = df[["XINDEX", "YINDEX"]].drop_duplicates().head(n)
    keep = df.set_index(["XINDEX", "YINDEX"]).index.isin(list(map(tuple, dies.values)))
    return df[keep].reset_index(drop=True)


def _counts(df, features):
    return {f: int((pd.to_numeric(df[f], errors="coerce") != -999).sum()) for f in features}


def write_awkward(out, wafer_df, features, record):
    """Write every awkward case. `record(relpath, kind)` notes each file for truth.json's file list."""
    folder = os.path.join(out, "awkward")
    for sub in ("", os.path.join("nested", "a", "b", "c")):
        p = os.path.join(folder, sub)
        if not os.path.isdir(p):
            os.makedirs(p)
    sub8 = _first_dies(wafer_df, 8)
    truth = {}

    # headers in mixed case with blanks, ';' as delimiter
    mixed = sub8.rename(columns=MIXED_CASE_HEADERS)
    mixed.to_csv(os.path.join(folder, "mixed_case.csv"), sep=";", index=False, float_format=FLOAT_FORMAT)
    record("awkward/mixed_case.csv", "sem_csv")
    truth["mixed_case"] = {
        "path": "awkward/mixed_case.csv", "delimiter": ";", "n_rows": len(mixed),
        "roles": {ROLE_OF_KEY[k]: v for k, v in MIXED_CASE_HEADERS.items()},
        "features": list(features), "wafers": [[str(sub8["LOTID"].iloc[0]), str(sub8["WAFERID"].iloc[0])]],
    }

    # only the four required columns and three features
    a = sub8[(sub8["CAREAREA"] == "LE500") & (sub8["GLR_FSW_L0"] != -999)]
    cols = ["WAFERXREL", "WAFERYREL", "XINDEX", "YINDEX", "GLR_FSW_L0", "GLR_BSW_L0", "GLR_TCD_L0"]
    a[cols].to_csv(os.path.join(folder, "no_optional.csv"), index=False, float_format=FLOAT_FORMAT)
    record("awkward/no_optional.csv", "sem_csv")
    truth["no_optional"] = {"path": "awkward/no_optional.csv", "n_rows": len(a), "features": cols[4:],
                            "wafers": [["", ""]]}

    # one feature that is -999 in every row, written three ways
    dead = sub8.copy()
    dead["GLR_DEAD_L0"] = np.array(["-999", "-999.0", "-999.00"] * len(dead), dtype=object)[:len(dead)]
    dead.to_csv(os.path.join(folder, "all_missing_feature.csv"), index=False, float_format=FLOAT_FORMAT)
    record("awkward/all_missing_feature.csv", "sem_csv")
    truth["all_missing_feature"] = {"path": "awkward/all_missing_feature.csv", "n_rows": len(dead),
                                    "dead_feature": "GLR_DEAD_L0",
                                    "valid_counts": dict(_counts(dead, features), GLR_DEAD_L0=0)}

    # empty XINDEX in some rows, text in a feature column in others (all after the first 50 lines,
    # so a 50-line sniff still sees the column as numeric)
    bad = sub8.copy()
    bad["XINDEX"] = bad["XINDEX"].astype(object)
    bad["GLR_FSW_L0"] = bad["GLR_FSW_L0"].map(lambda v: FLOAT_FORMAT % v).astype(object)
    empty_rows = [60, 75, 90, 105, 120]
    text_rows = [66, 81, 96, 111]
    bad.loc[empty_rows, "XINDEX"] = ""
    bad.loc[text_rows, "GLR_FSW_L0"] = "ERR"
    bad.to_csv(os.path.join(folder, "bad_rows.csv"), index=False, float_format=FLOAT_FORMAT)
    record("awkward/bad_rows.csv", "sem_csv")
    truth["bad_rows"] = {"path": "awkward/bad_rows.csv", "n_rows": len(bad), "empty_xindex_rows": empty_rows,
                         "text_rows": text_rows, "text_feature": "GLR_FSW_L0", "text_value": "ERR",
                         "n_dropped": len(empty_rows), "n_rows_kept": len(bad) - len(empty_rows)}

    # positions already inside the die: no die pitch in WAFERXREL / WAFERYREL
    rel = sub8.copy()
    rel["WAFERXREL"] = rel["WAFERXREL"] - 10.0 * rel["XINDEX"]
    rel["WAFERYREL"] = rel["WAFERYREL"] - 12.0 * rel["YINDEX"]
    rel["WAFERRADIUS"] = np.hypot(rel["WAFERXREL"], rel["WAFERYREL"])
    rel.to_csv(os.path.join(folder, "die_relative.csv"), index=False, float_format=FLOAT_FORMAT)
    record("awkward/die_relative.csv", "sem_csv")
    truth["die_relative"] = {"path": "awkward/die_relative.csv", "n_rows": len(rel),
                             "grid": {"A": [2, 6], "B": [4, 1]}}

    # unrelated csv, header-only csv, a text file with a tiff name, an image whose name does not parse
    with open(os.path.join(folder, "not_sem.csv"), "w", newline="", encoding="utf-8") as fh:
        # decimal prices on purpose: "2.50" holds two integers, and must not be guessed as a die label
        fh.write("name,qty,price\nbolt,120,2.50\nnut,400,0.35\nwasher,250,-3.0\nbracket,16,1e3\n")
    record("awkward/not_sem.csv", "other_csv")
    with open(os.path.join(folder, "empty.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(",".join(wafer_df.columns) + "\n")
    record("awkward/empty.csv", "sem_csv")
    with open(os.path.join(folder, "broken.tiff"), "w", encoding="utf-8") as fh:
        fh.write("This is a text file with a tiff name, not an image.\n")
    record("awkward/broken.tiff", "unparsed_image")
    Image.fromarray(np.full((16, 16), 128, dtype=np.uint8)).save(
        os.path.join(folder, "Internal_Site_x_.tiff"), format="TIFF")
    record("awkward/Internal_Site_x_.tiff", "unparsed_image")
    truth["not_sem"] = {"path": "awkward/not_sem.csv", "kind": "other_csv"}
    truth["empty"] = {"path": "awkward/empty.csv", "kind": "sem_csv", "n_rows": 0,
                      "note": "SEM header and no row: a SEM csv by its header; loading it raises SemCsvError"}
    truth["broken_tiff"] = {"path": "awkward/broken.tiff",
                            "note": "name does not parse as an image name; unreadable by Pillow"}
    truth["unparsable_image"] = {"path": "awkward/Internal_Site_x_.tiff",
                                 "note": "a readable image whose name does not parse"}

    # a SEM csv three folders down
    nested = _first_dies(wafer_df, 4)
    nested.to_csv(os.path.join(folder, "nested", "a", "b", "c", "nested_sem.csv"), index=False,
                  float_format=FLOAT_FORMAT)
    record("awkward/nested/a/b/c/nested_sem.csv", "sem_csv")
    truth["nested"] = {"path": "awkward/nested/a/b/c/nested_sem.csv", "n_rows": len(nested)}
    return truth
