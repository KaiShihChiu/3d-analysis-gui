"""A fixture folder that was edited by hand, half regenerated or mixed from two seeds still looks
like data, and every test that reads it then asserts against a truth that is no longer true.
`verify` checks a generated folder against its own truth.json, independently of the generator's
code path: it reads the files back and recomputes.

    python tools/synth/verify.py sample_data            # exit 0 and "OK ...", or 1 and each problem

    from tools.synth.verify import verify, read_table, load_truth, map_keys
    problems = verify("sample_data")                    # [] when the folder is what its truth says
    names = map_keys(load_truth("sample_data")["columns"]["features"], table.columns)
                                                        # {truth key: the product's key}, or one error

What is checked: every file of the truth is there with its size and SHA-256, and no other file
is; each group file, read with the delimiter and headers the truth gives, has the rows, the unique
keys, the missing counts and the labelled count the truth states; the relation holds on the rows
that have a target and every informative feature (the residual's spread is the noise the truth
states); each awkward file is what the truth says it is.

Standard library only.
"""
import csv
import json
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.synth.generate import list_files, sha256  # noqa: E402


def load_truth(folder):
    """The truth of a generated folder (its truth.json as a dict)."""
    with open(os.path.join(folder, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)


def plain_key(text):
    """A name with its spelling taken away: lower case, letters and digits only (" Entity_ID" and
    "entity id" are both "entityid")."""
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


class KeyMapError(KeyError):
    """The truth's keys do not map to the product's; its text is the whole list (a plain KeyError
    would show it quoted and escaped)."""

    def __str__(self):
        return str(self.args[0]) if self.args else ""


def map_keys(truth_keys, product_keys, normalise=plain_key, aliases=None):
    """{truth key: product key}: the one place where the truth's names meet the product's. A test
    that spells the truth's keys by hand passes until the product renames a column, and then
    fails in forty places that all say KeyError. Each truth key is matched to the product key
    with the same `normalise`d form; `aliases` ({truth key: product key}) names the pairs that
    differ by more than spelling. Raises KeyMapError (a KeyError) with one message that lists every
    truth key without a match, every one with several, and the product's keys: read once, fixed
    once."""
    product = list(product_keys)
    by_plain = {}
    for key in product:
        by_plain.setdefault(normalise(key), []).append(key)
    mapping, none, many = {}, [], []
    for key in truth_keys:
        if aliases and key in aliases:
            if aliases[key] not in product:
                none.append("%s (alias %r is not a key of the product)" % (key, aliases[key]))
            else:
                mapping[key] = aliases[key]
            continue
        found = by_plain.get(normalise(key), [])
        if len(found) == 1:
            mapping[key] = found[0]
        elif not found:
            none.append(str(key))
        else:
            many.append("%s (%s)" % (key, ", ".join(repr(f) for f in found)))
    if none or many:
        raise KeyMapError("the truth's keys do not map to the product's: no match for %s; several for "
                          "%s; the product has %s" % (", ".join(none) or "none", ", ".join(many) or "none",
                                                      ", ".join(repr(k) for k in product)))
    return mapping


def read_table(path, delimiter=",", header=None):
    """A csv file as (column names, rows as lists of texts). With `header` ({canonical: as written},
    from the truth) the names are given back canonical; other columns keep their own name. Blank
    space around a header is kept out of the comparison only through that mapping."""
    with open(path, "r", newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh, delimiter=delimiter))
    if not rows:
        return [], []
    names = rows[0]
    if header:
        back = dict((written, canonical) for canonical, written in header.items())
        names = [back.get(n, n) for n in names]
    return names, rows[1:]


def is_missing(text, missing=-999):
    """Whether a cell is the missing sentinel, however it is written (-999, -999.0, -999.00)."""
    try:
        return float(text) == float(missing)
    except ValueError:
        return False


def _number(text):
    try:
        return float(text)
    except ValueError:
        return None


def _check_relation(names, rows, truth, offset, features, problems, where, step=1):
    """The relation on the rows that have a target and every informative feature."""
    rel = truth["relation"]
    col = dict((n, i) for i, n in enumerate(names))
    cat_i, tgt_i = col[truth["columns"]["category"]], col[truth["columns"]["target"]]
    inform = [(col[f], rel["weights"][f]) for f in rel["informative"]]
    residuals = []
    for r in rows[::step]:
        y = _number(r[tgt_i])
        vals = [_number(r[i]) for i, _ in inform]
        if y is None or y == truth["missing"] or any(v is None or v == truth["missing"] for v in vals):
            continue
        expect = rel["intercept"] + offset + rel["category_effect"][r[cat_i]]
        for (i, w), v in zip(inform, vals):
            expect += w * v
        residuals.append(y - expect)
    n = len(residuals)
    if n < 30:
        problems.append("%s: only %d complete labelled row(s): the relation cannot be checked" % (where, n))
        return n
    mean = sum(residuals) / n
    sd = (sum((x - mean) ** 2 for x in residuals) / (n - 1)) ** 0.5
    noise = rel["noise_sd"]
    if abs(mean) > 5 * noise / n ** 0.5 + 1e-3:
        problems.append("%s: the relation is off by %.4g on average (noise %.3g, %d rows)" % (where, mean, noise, n))
    if not (0.75 * noise <= sd <= 1.25 * noise):
        problems.append("%s: the residual's spread is %.4g, the truth says noise %.3g" % (where, sd, noise))
    worst = max(abs(x) for x in residuals)
    if worst > 7 * noise:
        problems.append("%s: a row is %.4g from the relation (over 7 times the noise)" % (where, worst))
    return n


def _check_group(folder, name, info, truth, problems):
    features = truth["columns"]["features"]
    key, missing = truth["columns"]["key"], truth["missing"]
    path = os.path.join(folder, info["file"])
    if not os.path.isfile(path):
        return
    names, rows = read_table(path, info["delimiter"], info["header"])
    where = info["file"]
    want = set([key, truth["columns"]["group"], truth["columns"]["category"], truth["columns"]["target"]]
               + features + info["extra_columns"])
    if set(names) != want:
        problems.append("%s: its columns are not the truth's (missing or unexpected: %s)"
                        % (where, ", ".join(sorted(set(names) ^ want))))
        return
    if len(rows) != info["n_rows"]:
        problems.append("%s: %d rows, the truth says %d" % (where, len(rows), info["n_rows"]))
    col = dict((n, i) for i, n in enumerate(names))
    keys = [r[col[key]] for r in rows]
    if len(set(keys)) != len(keys):
        problems.append("%s: %d duplicate key(s)" % (where, len(keys) - len(set(keys))))
    if keys and (keys[0] != info["first_id"] or keys[-1] != info["last_id"]):
        problems.append("%s: keys run %s..%s, the truth says %s..%s" % (
            where, keys[0], keys[-1], info["first_id"], info["last_id"]))
    if any(r[col[truth["columns"]["group"]]] != name for r in rows):
        problems.append("%s: a row names another group than %s" % (where, name))
    for f in features:
        got = sum(1 for r in rows if is_missing(r[col[f]], missing))
        if got != info["missing"][f]:
            problems.append("%s: %s is missing in %d rows, the truth says %d" % (where, f, got, info["missing"][f]))
    labelled = sum(1 for r in rows if not is_missing(r[col[truth["columns"]["target"]]], missing))
    if labelled != info["n_labelled"]:
        problems.append("%s: %d rows have a target, the truth says %d" % (where, labelled, info["n_labelled"]))
    n = _check_relation(names, rows, truth, info["offset"], features, problems, where)
    if n != info["n_complete_labelled"] and n >= 30:
        problems.append("%s: %d complete labelled rows, the truth says %d" % (where, n, info["n_complete_labelled"]))


def _check_awkward(folder, truth, problems):
    aw = truth["awkward"]
    key = truth["columns"]["key"]

    def table(name):
        return read_table(os.path.join(folder, aw[name]["file"]))

    def rows_of(name):
        names, rows = table(name)
        if len(rows) != aw[name]["n_rows"]:
            problems.append("%s: %d rows, the truth says %d" % (aw[name]["file"], len(rows), aw[name]["n_rows"]))
        return names, rows

    for name in aw:
        if not os.path.isfile(os.path.join(folder, aw[name]["file"])):
            return                          # already reported with the files
    if os.path.getsize(os.path.join(folder, aw["empty"]["file"])) != 0:
        problems.append("%s is not empty" % aw["empty"]["file"])
    for name in ("header_only", "one_row", "bom_crlf", "nested", "not_a_dataset"):
        names, _ = rows_of(name)
        if name != "not_a_dataset" and (not names or names[0] != key):
            problems.append("%s: the first column is %r, not %s" % (aw[name]["file"], names[:1], key))
    names, rows = rows_of("text_in_feature")
    info = aw["text_in_feature"]
    col = names.index(info["feature"])
    got = [i for i, r in enumerate(rows) if _number(r[col]) is None]
    if got != info["text_rows"]:
        problems.append("%s: text on rows %s, the truth says %s" % (info["file"], got, info["text_rows"]))
    names, rows = rows_of("duplicate_keys")
    info = aw["duplicate_keys"]
    counts = {}
    for r in rows:
        counts[r[0]] = counts.get(r[0], 0) + 1
    if dict((k, v) for k, v in counts.items() if v > 1) != info["duplicated"] or len(counts) != info["n_unique_keys"]:
        problems.append("%s: the duplicated keys are not those of the truth" % info["file"])
    names, rows = rows_of("all_missing_feature")
    info = aw["all_missing_feature"]
    col = names.index(info["feature"])
    if not all(is_missing(r[col], truth["missing"]) for r in rows):
        problems.append("%s: %s has a value" % (info["file"], info["feature"]))
    names, rows = rows_of("ragged_rows")
    info = aw["ragged_rows"]
    short = [i for i, r in enumerate(rows) if len(r) < info["n_fields"]]
    long_ = [i for i, r in enumerate(rows) if len(r) > info["n_fields"]]
    if short != info["short_rows"] or long_ != info["long_rows"]:
        problems.append("%s: short rows %s and long rows %s, the truth says %s and %s" % (
            info["file"], short, long_, info["short_rows"], info["long_rows"]))
    names, rows = rows_of("huge")
    _check_relation(names, rows, truth, aw["huge"]["offset"], aw["huge"]["features"], problems,
                    aw["huge"]["file"], step=max(1, len(rows) // 5000))


def verify(folder, hashes=True):
    """The problems of a generated folder against its truth.json, as texts ([] when there is
    none). With `hashes` every file's size and SHA-256 must be the truth's, so any edit shows."""
    problems = []
    try:
        truth = load_truth(folder)
    except (OSError, ValueError) as e:
        return ["truth.json cannot be read: %s" % e]
    for part in ("format", "preset", "seed", "missing", "columns", "relation", "groups", "awkward", "files"):
        if part not in truth:
            problems.append("truth.json has no %r" % part)
    if problems:
        return problems
    on_disk = set(list_files(folder))
    for rel, info in sorted(truth["files"].items()):
        path = os.path.join(folder, rel)
        if rel not in on_disk:
            problems.append("%s: in the truth, not in the folder" % rel)
            continue
        if hashes:
            size = os.path.getsize(path)
            if size != info["bytes"]:
                problems.append("%s: %d bytes, the truth says %d (the file was changed)" % (rel, size, info["bytes"]))
            elif sha256(path) != info["sha256"]:
                problems.append("%s: its content is not the truth's (the file was changed)" % rel)
    for rel in sorted(on_disk - set(truth["files"])):
        problems.append("%s: in the folder, not in the truth (left by another run?)" % rel)
    for name, info in sorted(truth["groups"].items()):
        _check_group(folder, name, info, truth, problems)
    _check_awkward(folder, truth, problems)
    return problems


def main(argv=None):
    """The command line: `verify.py <folder> [--no-hash]`; returns the exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    hashes = "--no-hash" not in args
    args = [a for a in args if a != "--no-hash"]
    if len(args) != 1:
        print("usage: python tools/synth/verify.py <folder> [--no-hash]")
        return 2
    problems = verify(args[0], hashes)
    if problems:
        print("FAIL: %s is not what its truth.json says (%d problem(s)):" % (args[0], len(problems)))
        for p in problems:
            print("  - " + p)
        return 1
    truth = load_truth(args[0])
    print("OK: %s is preset %s, seed %d: %d group(s), %d rows, %d with a target, %d awkward file(s), "
          "%d file(s) with the truth's hashes" % (
              args[0], truth["preset"], truth["seed"], truth["totals"]["groups"], truth["totals"]["rows"],
              truth["totals"]["labelled"], len(truth["awkward"]), len(truth["files"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
