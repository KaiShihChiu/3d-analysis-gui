"""Write the kept 16-bit sample: `sample_data/fsw_recipe_16bit` (plan item W12-qa-sample-16bit, inbox E-629).

    .venv\\Scripts\\python.exe tools\\make_sample_16bit.py [--out <folder>] [--seed 7]

It is the `fsw_recipe_16bit` preset (tools/synth/fsw_recipe.py, `bits` 16) written with a fixed seed (7: what
`tests.data.synth.fixture_tree` uses): the same 8 csv, sites, TEM and truth points as `sample_data/fsw_recipe`, the images
16-bit tiff (mode I;16, 1381 x 831). The folder holds `truth.json` and `fsw_recipe/` exactly as `make_fixtures(root,
preset="fsw_recipe_16bit", seed=7)` writes them, so it equals `fixture_tree("fsw_recipe_16bit")` file for file.
Imports nothing of semlab. The default folder is `sample_data/fsw_recipe_16bit`: files already there are overwritten, none
is deleted; point --out at a scratch folder to compare first.
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

PRESET = "fsw_recipe_16bit"
SEED = 7


def make(out=None, seed=SEED):
    """Write the sample to `out` (default sample_data/fsw_recipe_16bit); return the folder."""
    from tools.synth.generate import make_fixtures
    out = out or os.path.join(ROOT, "sample_data", PRESET)
    make_fixtures(out, preset=PRESET, seed=seed)
    return out


def size_on_disk(folder):
    """(files, bytes) of every file under `folder`."""
    n = total = 0
    for dp, _, fs in os.walk(folder):
        for f in fs:
            n += 1
            total += os.path.getsize(os.path.join(dp, f))
    return n, total


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", default=None)
    p.add_argument("--seed", type=int, default=SEED)
    a = p.parse_args(argv)
    t0 = time.perf_counter()
    out = make(a.out, a.seed)
    n, total = size_on_disk(out)
    print("wrote %s: %d files, %.1f MB, %.1f s (preset %s, seed %d)" % (out, n, total / 1e6, time.perf_counter() - t0, PRESET, a.seed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
