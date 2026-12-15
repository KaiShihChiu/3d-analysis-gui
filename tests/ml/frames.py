"""Model tables built in memory for the tests of semlab.ml (no fixture files, no semlab.data).

`group_a_frame` follows the relation of docs/spec/data-formats.md section 4: per die a latent profile
along six structures, GLR_FSW_L0 and GLR_BSW_L0 measure it, TEM is 20 + 3 (FSW - 40) - 2 (BSW - 38)
plus noise, and ten distractor features are noise, two of them 0.99 correlated with each other.
"""
import numpy as np
import pandas as pd

PROFILE = np.array([0.0, 1.6, 0.4, -1.2, 0.9, -0.5])
TRUE_FEATURES = ["GLR_FSW_L0", "GLR_BSW_L0"]
DISTRACTORS = ["GLR_TCD_L0", "GLR_BCD_L0", "GLR_HGT_L0", "GLR_SWA_L0", "EDGE_RGH_L1", "EDGE_LWR_L1",
               "EDGE_LER_L1", "EDGE_CDU_L1", "OVL_X", "OVL_Y"]
FEATURES = TRUE_FEATURES + DISTRACTORS


def group_a_frame(seed=7, n_lots=2, wafers_per_lot=3, dies_per_wafer=12, nan_share=0.02):
    """One row per (die, structure): LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, SITE, TEM, features."""
    rng = np.random.RandomState(seed)
    rows = []
    for lot in range(n_lots):
        for w in range(wafers_per_lot):
            lot_id, wafer_id = "L%03d" % (lot + 1), "W%02d" % (w + 1)
            for d in range(dies_per_wafer):
                xi, yi = d % 4 - 2, d // 4 - 1
                amp = rng.uniform(0.7, 1.3)
                offset = rng.normal(0.0, 0.3)
                latent = amp * PROFILE + offset
                site = 1 + 4 * d          # row 0 of group A is one field of view per die
                for j in range(6):
                    fsw = 40.0 + latent[j] + rng.normal(0, 0.15)
                    bsw = 38.0 + 0.6 * latent[j] + rng.normal(0, 0.15)
                    tem = 20.0 + 3.0 * (fsw - 40.0) - 2.0 * (bsw - 38.0) + rng.normal(0, 0.30)
                    rows.append((lot_id, wafer_id, xi, yi, "T%d" % (j + 1), j, site, tem, fsw, bsw))
    df = pd.DataFrame(rows, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "SITE",
                                     "TEM"] + TRUE_FEATURES)
    n = len(df)
    noise = rng.normal(size=(n, len(DISTRACTORS))) * rng.uniform(0.5, 5.0, size=len(DISTRACTORS))
    noise[:, 1] = 0.99 * noise[:, 0] / np.std(noise[:, 0]) + np.sqrt(1 - 0.99 ** 2) * rng.normal(size=n)
    for k, name in enumerate(DISTRACTORS):
        df[name] = 10.0 + noise[:, k]
    if nan_share:
        for name in DISTRACTORS[2:6]:
            mask = rng.uniform(size=n) < nan_share
            df.loc[mask, name] = np.nan
    for c in ("XINDEX", "YINDEX", "ORD", "SITE"):
        df[c] = df[c].astype(np.int64)
    return df


def scale_frame(n_features=12, seed=7, n_wafers=2, dies_per_wafer=25, structures=600,
                die_effect=0.0, nan_share=0.01):
    """The owner's scale (contracts 2.2 Scale): 50 dies over 2 wafers, 600 structures per die, one
    SITE per die (D-7), 30,000 rows. TEM follows the group A relation along a fixed 600-long profile.

    12 features: the two true ones and ten distractors (two 0.99 correlated). Up to 40: the extra ones
    are constant within a die, as image features joined by site are: DIE_IMG_00..03 follow the die's mean
    latent value (real die-level signal, as the fixtures' image pitch does), the rest are noise per die.
    `die_effect` adds to TEM a per-die offset that no feature explains (the case where die-constant
    noise features could be credited with skill they do not have).
    """
    rng = np.random.RandomState(seed)
    prof_rng = np.random.RandomState(12345)
    t = np.linspace(0, 1, structures)
    profile = 1.2 * np.sin(2 * np.pi * 3.3 * t) + 0.6 * prof_rng.normal(size=structures)
    n_dies = n_wafers * dies_per_wafer
    n = n_dies * structures
    die = np.repeat(np.arange(n_dies), structures)
    amp = rng.uniform(0.7, 1.3, size=n_dies)
    offset = rng.normal(0.0, 0.3, size=n_dies)
    latent = amp[die] * np.tile(profile, n_dies) + offset[die]
    fsw = 40.0 + latent + rng.normal(0, 0.15, size=n)
    bsw = 38.0 + 0.6 * latent + rng.normal(0, 0.15, size=n)
    tem = 20.0 + 3.0 * (fsw - 40.0) - 2.0 * (bsw - 38.0) + rng.normal(0, 0.30, size=n)
    if die_effect:
        tem = tem + rng.normal(0, die_effect, size=n_dies)[die]
    wafer = die // dies_per_wafer
    d_in_w = die % dies_per_wafer
    df = pd.DataFrame({
        "LOTID": "L001",
        "WAFERID": np.array(["W%02d" % (w + 1) for w in range(n_wafers)], dtype=object)[wafer],
        "XINDEX": (d_in_w % 5 - 2).astype(np.int64),
        "YINDEX": (d_in_w // 5 - 2).astype(np.int64),
        "STRUCTURE": np.array(["T%d" % (j + 1) for j in range(structures)], dtype=object)[np.tile(
            np.arange(structures), n_dies)],
        "ORD": np.tile(np.arange(structures), n_dies).astype(np.int64),
        "SITE": (1 + d_in_w).astype(np.int64),
        "TEM": tem, "GLR_FSW_L0": fsw, "GLR_BSW_L0": bsw,
    })
    noise = rng.normal(size=(n, len(DISTRACTORS))) * rng.uniform(0.5, 5.0, size=len(DISTRACTORS))
    noise[:, 1] = 0.99 * noise[:, 0] / np.std(noise[:, 0]) + np.sqrt(1 - 0.99 ** 2) * rng.normal(size=n)
    for k, name in enumerate(DISTRACTORS):
        df[name] = 10.0 + noise[:, k]
    if nan_share:
        for name in DISTRACTORS[2:6]:
            df.loc[rng.uniform(size=n) < nan_share, name] = np.nan
    extra = max(0, int(n_features) - 12)
    die_mean = offset + amp * profile.mean()
    for k in range(extra):
        if k < 4:
            per_die = 100.0 + 5.0 * die_mean + rng.normal(0, 0.5 + 0.5 * k, size=n_dies)
        else:
            per_die = rng.normal(0, 1.0, size=n_dies) * (1.0 + k)
        df["DIE_IMG_%02d" % k] = per_die[die]
    return df


def scale_features(df):
    return [c for c in df.columns if c in FEATURES or c.startswith("DIE_IMG_")]


LEVEL_FEATURES = ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_HGT_L0", "GLR_TCD_L0", "GLR_BCD_L0", "GLR_SWA_L0",
                  "EDGE_RGH_L1", "EDGE_LWR_L1"]


def die_frame_of(str_df, features):
    """The DIE frame of an STR frame: one row per die, the mean of each feature and of TEM, N_TEM.
    Same key columns as semlab.data.build_die_table (STRUCTURE '', ORD -1, the die's SITE)."""
    keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
    g = str_df.groupby(keys, sort=False)
    out = g[["TEM"] + list(features)].mean().reset_index()
    out["N_TEM"] = g["TEM"].count().to_numpy()
    out["SITE"] = g["SITE"].first().to_numpy().astype(np.int64)
    out["STRUCTURE"] = ""
    out["ORD"] = -1
    return out[keys + ["STRUCTURE", "ORD", "SITE", "TEM", "N_TEM"] + list(features)]


def levels_frames(n_dies=24, structures=20, n_wafers=2, seed=7, offset_sd=0.8, hgt_noise=1.0):
    """(STR frame, DIE frame) with a known four-way answer (data-formats.md, "What the two levels need
    from the generator"). Per die: a latent profile along the structures (a fixed shape times an
    amplitude, plus an offset) that GLR_FSW_L0 and GLR_BSW_L0 follow structure by structure, and a TEM
    offset d ~ N(0, 0.6) carried by the die-wide shift of GLR_HGT_L0 (+0.5 d at every structure, so
    TEM += 1.5 * 0.5 d). GLR_HGT_L0 is otherwise noise per structure (sd `hgt_noise`): a die mean sees
    its shift clearly, a structure does not. The other features are noise."""
    rng = np.random.RandomState(seed)
    shape_rng = np.random.RandomState(99)
    t = np.linspace(0, 1, structures)
    shape = np.sin(2 * np.pi * 1.7 * t + 0.4) + 0.5 * shape_rng.normal(size=structures)
    shape = (shape - shape.mean()) / shape.std()
    per_wafer = int(np.ceil(n_dies / float(n_wafers)))
    rows = []
    for d in range(n_dies):
        w = d // per_wafer
        k = d % per_wafer
        amp = rng.uniform(0.7, 1.3)
        off = rng.normal(0.0, offset_sd)
        dd = rng.normal(0.0, 0.6)
        latent = amp * shape + off
        for j in range(structures):
            fsw = 40.0 + latent[j] + rng.normal(0, 0.15)
            bsw = 38.0 + 0.6 * latent[j] + rng.normal(0, 0.15)
            hgt = 10.0 + rng.normal(0, hgt_noise) + 0.5 * dd
            tem = 20.0 + 3.0 * (fsw - 40.0) - 2.0 * (bsw - 38.0) + 0.75 * dd + rng.normal(0, 0.30)
            rows.append(("L001", "W%02d" % (w + 1), k % 5 - 2, k // 5 - 2, "T%d" % (j + 1), j, 1 + k,
                         tem, fsw, bsw, hgt))
    df = pd.DataFrame(rows, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "SITE", "TEM",
                                     "GLR_FSW_L0", "GLR_BSW_L0", "GLR_HGT_L0"])
    n = len(df)
    for k, name in enumerate(LEVEL_FEATURES[3:]):
        df[name] = 10.0 + rng.normal(size=n) * (1.0 + k)
    for c in ("XINDEX", "YINDEX", "ORD", "SITE"):
        df[c] = df[c].astype(np.int64)
    return df, die_frame_of(df, LEVEL_FEATURES)


def wafers_frame(dies_per_wafer=(8, 1, 3, 2), structures=20, seed=5, wafer_effect=0.0, die_effect=0.0,
                 n_wafer_noise=0, n_die_noise=0, lot_per_wafer=False):
    """Several wafers (one csv each, decision D-25) holding different numbers of dies with TEM.

    Per die the group A relation along a fixed profile (GLR_FSW_L0, GLR_BSW_L0 true; six noise
    features per structure). `wafer_effect` adds a TEM offset per wafer that no feature explains,
    `die_effect` one per die. `n_wafer_noise` features WAF_NOISE_k are constant within a wafer and
    noise (a wafer-level reading that knows nothing of TEM); `n_die_noise` features DIE_NOISE_k are
    constant within a die and noise. `lot_per_wafer` gives every wafer its own LOTID."""
    rng = np.random.RandomState(seed)
    shape_rng = np.random.RandomState(321)
    t = np.linspace(0, 1, structures)
    shape = np.sin(2 * np.pi * 1.3 * t) + 0.5 * shape_rng.normal(size=structures)
    rows = []
    w_off = rng.normal(0.0, wafer_effect, size=len(dies_per_wafer)) if wafer_effect else \
        np.zeros(len(dies_per_wafer))
    w_noise = rng.normal(size=(len(dies_per_wafer), n_wafer_noise))
    die_count = int(sum(dies_per_wafer))
    d_noise = rng.normal(size=(die_count, n_die_noise))
    d_glob = 0
    for w, nd in enumerate(dies_per_wafer):
        lot = "L%03d" % (w + 1) if lot_per_wafer else "L001"
        for k in range(int(nd)):
            amp = rng.uniform(0.7, 1.3)
            off = rng.normal(0.0, 0.4)
            dd = rng.normal(0.0, die_effect) if die_effect else 0.0
            latent = amp * shape + off
            for j in range(structures):
                fsw = 40.0 + latent[j] + rng.normal(0, 0.15)
                bsw = 38.0 + 0.6 * latent[j] + rng.normal(0, 0.15)
                tem = 20.0 + 3.0 * (fsw - 40.0) - 2.0 * (bsw - 38.0) + w_off[w] + dd + rng.normal(0, 0.30)
                rows.append([lot, "W%02d" % (w + 1), k % 5 - 2, k // 5 - 2, "T%d" % (j + 1), j, 1 + k, tem, fsw,
                             bsw] + list(w_noise[w]) + list(d_noise[d_glob]))
            d_glob += 1
    cols = (["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "SITE", "TEM", "GLR_FSW_L0",
             "GLR_BSW_L0"] + ["WAF_NOISE_%d" % i for i in range(n_wafer_noise)]
            + ["DIE_NOISE_%d" % i for i in range(n_die_noise)])
    df = pd.DataFrame(rows, columns=cols)
    n = len(df)
    for k, name in enumerate(LEVEL_FEATURES[2:]):
        df[name] = 10.0 + rng.normal(size=n) * (1.0 + k)
    for c in ("XINDEX", "YINDEX", "ORD", "SITE"):
        df[c] = df[c].astype(np.int64)
    return df


def wafers_features(df):
    return [c for c in df.columns if c in LEVEL_FEATURES or c.startswith(("WAF_NOISE_", "DIE_NOISE_"))
            or c in ("GLR_FSW_L0", "GLR_BSW_L0")]


def image_noise_frame(n_wafers=2, dies_per_wafer=12, structures=16, n_img=31, seed=0, die_effect=0.5,
                      img_real=0.0, noise=0.3):
    """The shape of builder-ui's Images walk (decision D-36): 24 dies with TEM on 2 wafers, 16 STR rows
    each; GLR_FSW_L0 and GLR_BSW_L0 are the two true row-level features (group A's relation), and
    `n_img` columns IMG_internal_k are image features of the die's site: one value per die, noise.
    `die_effect` is a TEM offset per die that no STR feature explains. `img_real` > 0 adds the column
    IMG_internal_real = die offset + N(0, img_real): a real die-level reading (like SITE_AVG_CD)."""
    rng = np.random.RandomState(seed)
    shape_rng = np.random.RandomState(321)
    t = np.linspace(0, 1, structures)
    shape = np.sin(2 * np.pi * 1.3 * t) + 0.5 * shape_rng.normal(size=structures)
    rows = []
    for w in range(n_wafers):
        for k in range(dies_per_wafer):
            amp = rng.uniform(0.7, 1.3)
            off = rng.normal(0.0, 0.4)
            dd = rng.normal(0.0, die_effect) if die_effect else 0.0
            img = list(rng.normal(size=n_img))
            if img_real:
                img.append(dd + rng.normal(0.0, img_real))
            latent = amp * shape + off
            fsw = 40.0 + latent + rng.normal(0, 0.15, size=structures)
            bsw = 38.0 + 0.6 * latent + rng.normal(0, 0.15, size=structures)
            tem = 20.0 + 3.0 * (fsw - 40.0) - 2.0 * (bsw - 38.0) + dd + rng.normal(0, noise, size=structures)
            for j in range(structures):
                rows.append(["LOT01", "W%02d" % (w + 1), k % 5 - 2, k // 5 - 2, "T%d" % (j + 1), j, 1 + k,
                             tem[j], fsw[j], bsw[j]] + img)
    img_cols = ["IMG_internal_%d" % i for i in range(n_img)] + (["IMG_internal_real"] if img_real else [])
    df = pd.DataFrame(rows, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "SITE", "TEM",
                                     "GLR_FSW_L0", "GLR_BSW_L0"] + img_cols)
    for c in ("XINDEX", "YINDEX", "ORD", "SITE"):
        df[c] = df[c].astype(np.int64)
    return df, ["GLR_FSW_L0", "GLR_BSW_L0"] + img_cols


def wide_frame(n_rows=400, n_features=30, n_groups_die=80, seed=3):
    """n_rows by n_features with a sparse linear target, keys for all three schemes."""
    rng = np.random.RandomState(seed)
    X = rng.normal(size=(n_rows, n_features))
    beta = np.zeros(n_features)
    beta[:4] = [2.0, -1.5, 1.0, 0.5]
    y = 5.0 + X @ beta + rng.normal(0, 0.5, size=n_rows)
    die = np.arange(n_rows) % n_groups_die
    df = pd.DataFrame(X, columns=["F%02d" % i for i in range(n_features)])
    df.insert(0, "LOTID", "L1")
    df.insert(1, "WAFERID", ["W%d" % (d % 4) for d in die])
    df.insert(2, "XINDEX", (die // 4).astype(np.int64))
    df.insert(3, "YINDEX", np.zeros(n_rows, dtype=np.int64))
    df.insert(4, "SITE", (2 * die + (np.arange(n_rows) // n_groups_die) % 2).astype(np.int64))
    df["TEM"] = y
    return df
