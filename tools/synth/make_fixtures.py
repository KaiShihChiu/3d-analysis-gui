"""Command line of the fixture generator.

    python -m tools.synth.make_fixtures --out <folder> --preset small|medium|real|large|per_wafer|per_wafer_edge|by_dataset|placed|sample [--seed 7]
    (sample_data: --preset sample, which is `real` plus `placed/`, the images that match their csv)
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
                                                         "per_wafer_edge", "by_dataset", "placed", "sample"])
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args(argv)
    t0 = time.perf_counter()
    truth = make_fixtures(a.out, preset=a.preset, seed=a.seed)
    dt = time.perf_counter() - t0
    placed = truth.get("placed")
    if placed:
        print("placed/: %d csv, %d images that match them (truth.json key 'placed')"
              % (len(placed["csv"]), placed["n_images"]))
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
