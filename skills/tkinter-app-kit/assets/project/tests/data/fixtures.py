"""The data every test reads: generated, verified, and gone when the test process ends.

    from tests.data import fixtures
    folder = fixtures.dataset("small")        # made once per process, verified against its truth
    truth = fixtures.truth("small")

A dataset is written by tools/synth/ into a folder under the system's temporary folder, never into
the repository and never into sample_data/. It is made on first use, checked with
`tools.synth.verify.verify` before any test reads it (a test that reads a broken fixture proves
nothing), and removed at exit. `names(truth, product_keys)` maps the truth's column names to the
product's, so that no test spells them by hand.
"""
import atexit
import os
import shutil
import tempfile
import time

from tools.synth import generate, verify

SEED = 1
_made = {}
_root = [None]


def _remove(path):
    shutil.rmtree(path, ignore_errors=True)


def root():
    """The temporary folder that holds this process's datasets (made on first use)."""
    if _root[0] is None:
        _root[0] = tempfile.mkdtemp(prefix="example-fixtures-")
        atexit.register(_remove, _root[0])
    return _root[0]


def dataset(preset="small", seed=SEED):
    """The folder of a generated dataset: groups/, awkward/ and truth.json."""
    key = (preset, seed)
    if key not in _made:
        out = os.path.join(root(), "%s-%d" % key)
        generate.make_dataset(out, preset=preset, seed=seed)
        problems = verify.verify(out)
        if problems:
            raise AssertionError("the generated %s dataset does not agree with its own truth:\n%s"
                                 % (preset, "\n".join(problems[:20])))
        _made[key] = out
    return _made[key]


def truth(preset="small", seed=SEED):
    """The truth of that dataset."""
    return verify.load_truth(dataset(preset, seed))


def path(preset, rel, seed=SEED):
    """A file of the dataset, by its path in the truth ("groups/group_01.csv")."""
    return os.path.join(dataset(preset, seed), *rel.split("/"))


def names(truth_keys, product_keys, aliases=None):
    """{truth name: product name}, through `tools.synth.verify.map_keys`."""
    return verify.map_keys(list(truth_keys), list(product_keys), aliases=aliases)


def scratch(name):
    """A new empty folder under the fixtures' root, for a test that writes files of its own."""
    out = os.path.join(root(), "scratch-%s-%d" % (name, len(os.listdir(root()))))
    os.makedirs(out)
    return out


def write(folder, rel, text, encoding="utf-8"):
    """Write a small file of a test's own; returns its path."""
    target = os.path.join(folder, *rel.split("/"))
    if not os.path.isdir(os.path.dirname(target)):
        os.makedirs(os.path.dirname(target))
    with open(target, "w", encoding=encoding, newline="") as fh:
        fh.write(text)
    return target


def run_jobs(jobs, done, timeout=60.0):
    """Poll a JobManager that has no window until `done()` is true; returns whether it became so."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        jobs.poll(50)
        if done():
            return True
        time.sleep(0.005)
    return False
