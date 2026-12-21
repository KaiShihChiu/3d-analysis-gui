"""W15-ui-structure-group: the owner's csv, built on the `fsw` sample (30 rows x 20 columns per site, images 1381 x 831).

His fact (brief W15 A, `tests/data/test_site_group.py` fixture R): a site average ("FOV average") is written at the site's
centre, between two rows and two columns, and its column (`SITE_AVG_CD`) is filled on EVERY row of the site, the centre row's
other features -999. That column puts the centre row into the structure group: its grid has a 31st row and a 21st column of
one point each; the features' own grids stay 30 x 20.

`owner_fsw(dest)` copies sample_data/fsw to `dest` with every csv rewritten that way. Nothing here touches the sample tree.
"""
import os
import shutil

from tests.ui.fixtures import ROOT

FSW = os.path.join(ROOT, "sample_data", "fsw")
AVERAGE = "SITE_AVG_CD"
FEATURES = ("GLR_FSW_L0", "GLR_BSW_L0", "GLR_TCD_L0", "GLR_HGT_L0")


def owner_fsw(dest: str, drop_rows: int = 0) -> str:
    """The `fsw` sample at `dest`, its csv in the owner's shape; returns `dest`. `drop_rows`: that many rows of the csv left
    out at each end of every site (RELATIVEID runs along a row of 20): the images still hold 30 lines, so the ROI holds
    `2 * drop_rows` lines more than the csv has rows."""
    import pandas as pd
    shutil.copytree(FSW, dest)
    folder = os.path.join(dest, "csv")
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        df = pd.read_csv(path)
        if drop_rows:
            row = (df["RELATIVEID"] - 1) // 20
            df = df[(row >= drop_rows) & (row < 30 - drop_rows)].reset_index(drop=True)
        rows = []
        for _site, g in df.groupby("SITE"):
            row = g.iloc[0].copy()
            row["WAFERXREL"] = (g["WAFERXREL"].min() + g["WAFERXREL"].max()) / 2.0
            row["WAFERYREL"] = (g["WAFERYREL"].min() + g["WAFERYREL"].max()) / 2.0
            row["WAFERRADIUS"] = float((row["WAFERXREL"] ** 2 + row["WAFERYREL"] ** 2) ** 0.5)
            row["RELATIVEID"] = int(g["RELATIVEID"].max()) + 100
            for f in FEATURES:
                row[f] = -999.0
            rows.append(row)
        out = pd.concat([df, pd.DataFrame(rows)], ignore_index=True)
        out[AVERAGE] = 25.0
        out.to_csv(path, index=False)
    return dest
