"""Command line of the fixture generator.

    python -m tools.synth.make_fixtures --out <folder> --preset small|medium|real|large|per_wafer|per_wafer_edge|by_dataset|placed|placed_approx|fsw|fsw_recipe|sample [--seed 7]
    (sample_data: --preset sample, which is `real` plus `placed/`, the images that match their csv,
    `placed_approx/`, images whose csv is only approximate, and `fsw/`, lines between bars)
    python tools/synth/make_fixtures.py --out <folder> ...      (also works)
"""
import argparse
import os
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.synth.generate import make_fixtures  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.synth.make_fixtures",
                                description="Write the synthetic SEM/TEM fixtures and their truth.json.")
    p.add_argument("--out", required=True, help="folder to write (created; existing files are overwritten)")
    p.add_argument("--preset", default="small", choices=["small", "medium", "real", "large", "per_wafer",
                                                         "per_wafer_edge", "by_dataset", "placed", "placed_approx",
                                                         "fsw", "fsw_recipe", "fsw_16bit", "fsw_recipe_16bit",
                                                         "sample"])
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args(argv)
    t0 = time.perf_counter()
    truth = make_fixtures(a.out, preset=a.preset, seed=a.seed)
    dt = time.perf_counter() - t0
    placed = truth.get("placed")
    approx = truth.get("placed_approx")
    if placed:
        print("placed/: %d csv, %d images that match them (truth.json key 'placed')"
              % (len(placed["csv"]), placed["n_images"]))
    if approx:
        print("placed_approx/: %d csv, %d images whose csv is approximate (truth.json key 'placed_approx')"
              % (len(approx["csv"]), approx["n_images"]))
    fsw = truth.get("fsw")
    if fsw:
        print("fsw/: %d csv, %d images of lines between bars (truth.json key 'fsw')" % (len(fsw["csv"]), fsw["n_images"]))
    recipe = truth.get("fsw_recipe")
    if recipe:
        print("fsw_recipe/: %d csv, %d images, TEM for %d wafers, %d held out (truth.json key 'fsw_recipe')"
              % (len(recipe["csv"]), recipe["n_images"], len(recipe["tem"]["in_file"]), len(recipe["tem"]["held_out"])))
    if placed or approx or fsw or recipe:
        if "sem_files" not in truth:
            print("wrote %s preset=%s seed=%d in %.1f s" % (os.path.abspath(a.out), a.preset, a.seed, dt))
            return 0
    sem_rows = [f["n_rows"] for f in truth["sem_files"].values()]
    print("wrote %s preset=%s seed=%d in %.1f s: %d SEM csv (%d rows, largest %d), %d TEM csv, %d images"
          % (os.path.abspath(a.out), a.preset, a.seed, dt, len(sem_rows), sum(sem_rows), max(sem_rows),
             len(truth["tem_files"]), truth["images"]["n_images"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
