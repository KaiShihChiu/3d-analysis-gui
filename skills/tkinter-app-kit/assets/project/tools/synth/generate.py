"""An application built and tested on its own output can be wrong and agree with itself, and one
built on three hand-typed rows hides every problem of scale and of dirty files. The generator
writes data at the real scale together with `truth.json`, what only the generator knows: the true
relation, the true groups, and what each awkward file is. Tests assert against the truth.

The simulated world, free of any domain: **entities** (rows, keyed by `entity_id`) belong to
**groups** (one csv per group) and to a `category`; each has measured **features** (`f01`, `f02`,
...) and, for a share of them, a **target**. A value that was not measured is the sentinel -999.

    target = intercept + sum(weight[f] * f) + group_offset + category_effect + noise

Only some features are informative (the truth names them and their weights); one feature is a
noisy copy of another (redundant); one feature per group is sparse (mostly missing).

The files do not agree on their form, as real files do not. By group, in turn: canonical headers;
headers in mixed case with blanks plus extra columns; `;` as the delimiter with the columns in
another order; long descriptive headers plus extra columns. Under `awkward/` are the files that
break loaders: zero bytes, a header and no row, one row, text in a numeric column, duplicate keys,
a feature missing in every row (written three ways), ragged rows, a BOM with CRLF line ends, an
unrelated csv, a file three folders down, and a huge file.

    from tools.synth.generate import make_dataset
    truth = make_dataset("sample_data", preset="small", seed=1)

The same preset and seed give the same bytes on every machine: Python's own `random` and `csv`,
fixed number formats, `\\n` line ends. Standard library only (no numpy), so the tool runs wherever
the application does. `small` is written in well under a second; `large` takes about 20 s.
"""
import csv
import hashlib
import json
import os
import random

FORMAT = 1
MISSING = -999
MISSING_TEXT = "-999"
KEY, GROUP, CATEGORY, TARGET = "entity_id", "group", "category", "target"
CATEGORIES = ("A", "B", "C")
NUMBER = "%.6g"
EXTRA_COLUMNS = ("operator", "batch_code", "note")
OPERATORS = ("Avery", "Blake", "Casey", "Devon", "Emery")
NOTES = ("", "", "", "ok", "re-measured", 'said "check again"', "late, see log", "ok; second pass")

PRESETS = {
    # groups, rows per group, features, informative features, rows of awkward/huge.csv
    "small": {"groups": 3, "rows": 200, "features": 8, "informative": 3, "huge_rows": 5000},
    "real": {"groups": 12, "rows": 5000, "features": 24, "informative": 6, "huge_rows": 200000},
    "large": {"groups": 6, "rows": 100000, "features": 16, "informative": 6, "huge_rows": 500000},
}


def feature_names(n):
    """['f01', 'f02', ...]."""
    return ["f%02d" % (i + 1) for i in range(n)]


def _rng(seed, *what):
    return random.Random("%d:%s" % (int(seed), ":".join(str(w) for w in what)))


def _relation(seed, features, n_informative):
    """The true relation of the dataset, drawn once from the seed."""
    rng = _rng(seed, "relation")
    informative = sorted(rng.sample(features[:-1], n_informative))
    weights = dict((f, round(rng.choice((-1, 1)) * rng.uniform(0.5, 2.5), 3)) for f in informative)
    dist = dict((f, (round(rng.uniform(-5, 20), 3), round(rng.uniform(0.5, 4.0), 3))) for f in features)
    source = informative[0]
    return {
        "formula": "target = intercept + sum(weight[f] * f) + group_offset[group] + "
                   "category_effect[category] + noise",
        "intercept": round(rng.uniform(5, 50), 3),
        "weights": weights,
        "informative": informative,
        "noise_sd": 0.5,
        "category_effect": {"A": 0.0, "B": round(rng.uniform(1, 3), 3), "C": round(-rng.uniform(1, 3), 3)},
        "feature_mean_sd": dict((f, list(dist[f])) for f in features),
        # the last feature is a noisy copy of an informative one: a model must not need both
        "redundant": {features[-1]: {"copy_of": source, "noise_sd": round(0.05 * dist[source][1], 4)}},
    }


def _variant(index, features):
    """How the group's file is written: delimiter, header per canonical name, column order, extra
    columns. Four variants in turn."""
    names = [KEY, GROUP, CATEGORY] + list(features) + [TARGET]
    kind = index % 4
    if kind == 0:
        return {"variant": "canonical", "delimiter": ",", "header": dict((n, n) for n in names),
                "order": names, "extra": []}
    if kind == 1:
        header = {KEY: " Entity_ID", GROUP: "GROUP ", CATEGORY: "Category", TARGET: "Target "}
        for i, f in enumerate(features):
            header[f] = (f.upper() + " ") if i % 2 else f.capitalize()
        return {"variant": "mixed case with blanks, extra columns", "delimiter": ",", "header": header,
                "order": [KEY, GROUP, "operator", CATEGORY] + list(features) + ["batch_code", TARGET, "note"],
                "extra": list(EXTRA_COLUMNS)}
    if kind == 2:
        return {"variant": "semicolon delimiter, columns in another order", "delimiter": ";",
                "header": dict((n, n) for n in names),
                "order": [TARGET, CATEGORY] + list(reversed(features)) + [GROUP, KEY], "extra": []}
    header = {KEY: "Entity", GROUP: "Group name", CATEGORY: "Kind", TARGET: "Measured target"}
    for f in features:
        header[f] = "Feature %s (unit)" % f[1:]
    return {"variant": "long descriptive headers, extra columns", "delimiter": ",", "header": header,
            "order": [KEY, "note", GROUP, CATEGORY] + list(features) + [TARGET, "operator"],
            "extra": ["note", "operator"]}


def _rows(rng, name, n, first_id, features, relation, offset, labelled=0.6, row_missing=0.25,
          sparse=None, sparse_rate=0.7):
    """Yield (cells by canonical name, stats updated in place) for one group. Cells are texts."""
    dist = [tuple(relation["feature_mean_sd"][f]) for f in features]
    index = dict((f, i) for i, f in enumerate(features))
    inform = [(index[f], relation["weights"][f]) for f in relation["informative"]]
    (red, red_spec), = relation["redundant"].items()
    red_i, src_i, red_sd = index[red], index[red_spec["copy_of"]], red_spec["noise_sd"]
    sparse_i = index[sparse] if sparse else -1
    base = relation["intercept"] + offset
    effect, noise_sd = relation["category_effect"], relation["noise_sd"]
    gauss, rnd, randrange, nf = rng.gauss, rng.random, rng.randrange, len(features)
    for i in range(n):
        vals = [gauss(m, s) for m, s in dist]
        vals[red_i] = vals[src_i] + gauss(0.0, red_sd)
        cat = CATEGORIES[randrange(3)]
        y = base + effect[cat] + gauss(0.0, noise_sd)
        for k, w in inform:
            y += w * vals[k]
        cells = [NUMBER % v for v in vals]
        missing = []
        if rnd() < row_missing:
            missing.append(randrange(nf))
            if rnd() < 0.3:
                missing.append(randrange(nf))
        if sparse_i >= 0 and rnd() < sparse_rate:
            missing.append(sparse_i)
        for k in missing:
            cells[k] = MISSING_TEXT
        has_target = rnd() < labelled
        yield ("E%07d" % (first_id + i), name, cat, cells, (NUMBER % y) if has_target else MISSING_TEXT,
               set(missing))


def _extra_cell(rng, column):
    if column == "operator":
        return rng.choice(OPERATORS)
    if column == "batch_code":
        return str(rng.randrange(1000, 9999))       # digits that are a code, not a measurement
    return rng.choice(NOTES)


def _open(path):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    return open(path, "w", newline="", encoding="utf-8")


def _write_group(out, rel, seed, name, n, first_id, features, relation, offset, variant, sparse,
                 keep=0):
    """Write one group's csv; returns (its truth, the first `keep` rows in canonical form)."""
    rng = _rng(seed, "group", name)
    extra_rng = _rng(seed, "extra", name)
    order, header, extra = variant["order"], variant["header"], variant["extra"]
    missing = dict((f, 0) for f in features)
    n_labelled, n_complete, kept = 0, 0, []
    informative = set(features.index(f) for f in relation["informative"])
    with _open(os.path.join(out, rel)) as fh:
        w = csv.writer(fh, delimiter=variant["delimiter"], lineterminator="\n")
        w.writerow([header.get(c, c) for c in order])
        for key, group, cat, cells, target, miss in _rows(rng, name, n, first_id, features, relation,
                                                          offset, sparse=sparse):
            row = {KEY: key, GROUP: group, CATEGORY: cat, TARGET: target}
            row.update(zip(features, cells))
            for c in extra:
                row[c] = _extra_cell(extra_rng, c)
            w.writerow([row[c] for c in order])
            for k in miss:
                missing[features[k]] += 1
            if target != MISSING_TEXT:
                n_labelled += 1
                if not (miss & informative):
                    n_complete += 1
            if len(kept) < keep:
                kept.append([key, group, cat] + cells + [target])
    return ({"file": rel, "variant": variant["variant"], "delimiter": variant["delimiter"],
             "header": dict((c, header[c]) for c in [KEY, GROUP, CATEGORY] + list(features) + [TARGET]),
             "extra_columns": list(extra), "n_rows": n, "n_labelled": n_labelled,
             "n_complete_labelled": n_complete, "offset": offset, "sparse_feature": sparse,
             "missing": missing, "first_id": "E%07d" % first_id, "last_id": "E%07d" % (first_id + n - 1)},
            kept)


def _write_awkward(out, seed, features, relation, sample, huge_rows):
    """Write the files that break loaders, from the first group's first rows (`sample`, canonical).
    Returns {name: what the file is and what a loader should find}."""
    names = [KEY, GROUP, CATEGORY] + list(features) + [TARGET]
    truth = {}

    def write(rel, rows, header=names, delimiter=",", terminator="\n", bom=False):
        path = os.path.join(out, rel)
        with _open(path) as fh:
            if bom:
                fh.write("﻿")
            w = csv.writer(fh, delimiter=delimiter, lineterminator=terminator)
            if header is not None:
                w.writerow(header)
            for r in rows:
                w.writerow(r)

    with _open(os.path.join(out, "awkward/empty.csv")):
        pass
    truth["empty"] = {"file": "awkward/empty.csv", "n_rows": 0, "valid": False,
                      "what": "zero bytes: no header, no row"}
    write("awkward/header_only.csv", [])
    truth["header_only"] = {"file": "awkward/header_only.csv", "n_rows": 0, "valid": False,
                            "what": "the canonical header and no row"}
    write("awkward/one_row.csv", sample[:1])
    truth["one_row"] = {"file": "awkward/one_row.csv", "n_rows": 1, "valid": True,
                        "what": "one row: statistics that need two must say so, not divide by zero"}

    text_rows = [3, 7, 11, 19]
    col = names.index(features[1])
    rows = [list(r) for r in sample[:24]]
    for i, r in enumerate(text_rows):
        rows[r][col] = ("ERR", "n/a", "#DIV/0!", "1,5")[i]
    write("awkward/text_in_feature.csv", rows)
    truth["text_in_feature"] = {"file": "awkward/text_in_feature.csv", "n_rows": len(rows), "valid": True,
                                "feature": features[1], "text_rows": text_rows,
                                "texts": ["ERR", "n/a", "#DIV/0!", "1,5"],
                                "what": "text in a numeric column on the rows listed (0-based): those "
                                        "cells are not numbers; the other rows are good"}

    rows = [list(r) for r in sample[:20]] + [list(sample[2]), list(sample[5]), list(sample[5])]
    rows[21][names.index(features[0])] = "123.456"        # same key, another value
    write("awkward/duplicate_keys.csv", rows)
    truth["duplicate_keys"] = {"file": "awkward/duplicate_keys.csv", "n_rows": len(rows), "valid": True,
                               "n_unique_keys": 20, "duplicated": {sample[2][0]: 2, sample[5][0]: 3},
                               "what": "two keys occur more than once; one repeat carries another value"}

    dead = features[2]
    col = names.index(dead)
    rows = [list(r) for r in sample[:30]]
    for i, r in enumerate(rows):
        r[col] = (MISSING_TEXT, "-999.0", "-999.00")[i % 3]
    write("awkward/all_missing_feature.csv", rows)
    truth["all_missing_feature"] = {"file": "awkward/all_missing_feature.csv", "n_rows": len(rows),
                                    "valid": True, "feature": dead,
                                    "what": "one feature is the sentinel in every row, written -999, "
                                            "-999.0 and -999.00: it has no value at all"}

    rows = [list(r) for r in sample[:12]]
    rows[4] = rows[4][:5]                                 # too few fields
    rows[8] = rows[8] + ["surplus", "fields"]             # too many
    write("awkward/ragged_rows.csv", rows)
    truth["ragged_rows"] = {"file": "awkward/ragged_rows.csv", "n_rows": len(rows), "valid": True,
                            "short_rows": [4], "long_rows": [8], "n_fields": len(names),
                            "what": "row 4 has too few fields and row 8 too many (0-based)"}

    write("awkward/bom_crlf.csv", sample[:10], terminator="\r\n", bom=True)
    truth["bom_crlf"] = {"file": "awkward/bom_crlf.csv", "n_rows": 10, "valid": True,
                         "what": "a UTF-8 byte order mark and CRLF line ends: the first header is "
                                 "still entity_id"}

    write("awkward/not_a_dataset.csv", [["bolt", "120", "2.50"], ["nut", "400", "0.35"],
                                        ["washer", "250", "-3.0"], ["bracket", "16", "1e3"]],
          header=["name", "qty", "price"])
    truth["not_a_dataset"] = {"file": "awkward/not_a_dataset.csv", "n_rows": 4, "valid": False,
                              "what": "a csv of something else: no key column, no feature"}

    write("awkward/nested/a/b/deep.csv", sample[:6])
    truth["nested"] = {"file": "awkward/nested/a/b/deep.csv", "n_rows": 6, "valid": True,
                       "what": "a good file three folders down: a folder scan must find it"}

    # huge: the key, group, category, the informative features and the target; the relation holds
    informative = list(relation["informative"])
    rng = _rng(seed, "huge")
    dist = [tuple(relation["feature_mean_sd"][f]) for f in informative]
    weights = [relation["weights"][f] for f in informative]
    base, effect, noise_sd = relation["intercept"], relation["category_effect"], relation["noise_sd"]
    gauss, randrange = rng.gauss, rng.randrange
    with _open(os.path.join(out, "awkward/huge.csv")) as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow([KEY, GROUP, CATEGORY] + informative + [TARGET])
        for i in range(huge_rows):
            vals = [gauss(m, s) for m, s in dist]
            cat = CATEGORIES[randrange(3)]
            y = base + effect[cat] + gauss(0.0, noise_sd)
            for wk, v in zip(weights, vals):
                y += wk * v
            w.writerow(["H%07d" % i, "huge", cat] + [NUMBER % v for v in vals] + [NUMBER % y])
    truth["huge"] = {"file": "awkward/huge.csv", "n_rows": huge_rows, "valid": True, "offset": 0.0,
                     "features": informative,
                     "what": "nothing wrong but its size: loading it must not hold the window"}
    return truth


def sha256(path):
    """The SHA-256 of a file's bytes, in hex."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def list_files(out):
    """Every file under the folder except truth.json, as sorted relative paths with '/'."""
    found = []
    for where, dirs, files in os.walk(out):
        dirs.sort()
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(where, f), out).replace("\\", "/")
            if rel != "truth.json":
                found.append(rel)
    return sorted(found)


def make_dataset(out, preset="small", seed=1):
    """Write the dataset of `preset` for `seed` under `out` (created; files of the same names are
    overwritten) and return the truth, which is also written to `<out>/truth.json`: the relation,
    every group (file, form, counts, offset), every awkward file (what it is), and every file's
    size and SHA-256."""
    if preset not in PRESETS:
        raise ValueError("unknown preset %r: one of %s" % (preset, ", ".join(sorted(PRESETS))))
    cfg = PRESETS[preset]
    features = feature_names(cfg["features"])
    relation = _relation(seed, features, cfg["informative"])
    offsets_rng = _rng(seed, "offsets")
    groups, sample, first_id = {}, [], 1
    for g in range(cfg["groups"]):
        name = "group_%02d" % (g + 1)
        offset = 0.0 if g == 0 else round(offsets_rng.uniform(-4, 4), 3)
        sparse = features[(g * 3 + 1) % (len(features) - 1)]
        if sparse in relation["informative"]:
            sparse = None                       # every group keeps enough complete rows to fit
        info, kept = _write_group(out, "groups/%s.csv" % name, seed, name, cfg["rows"], first_id, features,
                                  relation, offset, _variant(g, features), sparse, keep=40 if g == 0 else 0)
        groups[name] = info
        sample = sample or kept
        first_id += cfg["rows"]
    relation["group_offset"] = dict((n, g["offset"]) for n, g in groups.items())
    awkward = _write_awkward(out, seed, features, relation, sample, cfg["huge_rows"])
    files = {}
    # only what this run wrote: a file left by an earlier run is not vouched for (verify names it)
    for rel in sorted([g["file"] for g in groups.values()] + [a["file"] for a in awkward.values()]):
        path = os.path.join(out, rel)
        files[rel] = {"bytes": os.path.getsize(path), "sha256": sha256(path)}
    truth = {
        "format": FORMAT, "tool": "tools/synth/make_dataset.py", "preset": preset, "seed": int(seed),
        "missing": MISSING,
        "columns": {"key": KEY, "group": GROUP, "category": CATEGORY, "features": features,
                    "target": TARGET, "categories": list(CATEGORIES)},
        "relation": relation, "groups": groups, "awkward": awkward, "files": files,
        "totals": {"groups": len(groups), "rows": sum(g["n_rows"] for g in groups.values()),
                   "labelled": sum(g["n_labelled"] for g in groups.values()), "files": len(files)},
    }
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True)
    return truth


def extend_dataset(out, preset=None, seed=None, replace_changed=False):
    """Bring a dataset folder that tests may be reading right now up to what this version of the
    generator writes, without moving it and without rewriting a file that is already right.

    The dataset is generated again in a scratch folder beside `out` (`preset` and `seed` default
    to those in `<out>/truth.json`) and compared file by file, by SHA-256:
        same     already in `out` with the same bytes: not touched, not even its date
        added    not in `out` yet: copied beside its place and renamed into it (never half a file)
        changed  in `out` with other bytes: the generator no longer reproduces it
        extra    in `out` but not written by the generator: left alone
    With a changed file nothing at all is written (a folder half old and half new has no truth),
    unless `replace_changed`: then each changed file is swapped in by one rename. `truth.json` is
    replaced last, by one rename, so a reader finds the old truth with the old files or the new
    truth with the new ones. Returns {"same", "added", "changed", "extra" (lists of relative
    paths), "written" (bool), "preset", "seed"}. For a change of existing files while tests run,
    make a new folder under a new name instead."""
    import shutil
    import tempfile
    out = os.path.abspath(out)
    try:
        with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        raise ValueError("%s has no readable truth.json: there is nothing to extend (use make_dataset)" % out)
    preset = preset or old.get("preset")
    seed = old.get("seed", 1) if seed is None else seed
    scratch = tempfile.mkdtemp(prefix=".extend-", dir=os.path.dirname(out))   # the same drive: a rename
    try:
        truth = make_dataset(scratch, preset=preset, seed=seed)
        same, added, changed = [], [], []
        for rel in sorted(truth["files"]):
            path = os.path.join(out, rel)
            if not os.path.isfile(path):
                added.append(rel)
            elif sha256(path) == truth["files"][rel]["sha256"]:
                same.append(rel)
            else:
                changed.append(rel)
        extra = [rel for rel in list_files(out) if rel not in truth["files"]]
        result = {"same": same, "added": added, "changed": changed, "extra": extra, "written": False,
                  "preset": preset, "seed": int(seed)}
        if changed and not replace_changed:
            return result
        for rel in added + changed:
            path = os.path.join(out, rel)
            if not os.path.isdir(os.path.dirname(path)):
                os.makedirs(os.path.dirname(path))
            part = "%s.part-%d" % (path, os.getpid())
            shutil.copyfile(os.path.join(scratch, rel), part)
            os.replace(part, path)
        part = os.path.join(out, "truth.json.part-%d" % os.getpid())
        shutil.copyfile(os.path.join(scratch, "truth.json"), part)
        os.replace(part, os.path.join(out, "truth.json"))
        result["written"] = True
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
