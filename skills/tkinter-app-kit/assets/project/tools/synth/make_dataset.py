"""A window tried on a few typed rows is fast, tidy and wrong about itself. This command writes
simulated data at a chosen scale with its truth beside it, the same bytes for the same seed, so
the application is built and tested on files like the real ones from the first tab on.

    python tools/synth/make_dataset.py --out sample_data --preset real --seed 1
    python tools/synth/verify.py sample_data
    python tools/synth/make_dataset.py --out sample_data --extend      # after the tool grew

Presets: `small` (3 groups of 200 rows, 8 features: under a second, for tests), `real` (12 groups
of 5,000 rows, 24 features: the scale to build on), `large` (6 groups of 100,000 rows, 16
features: the scale that shows stalls). Every preset also writes `awkward/`, the files that break
loaders, and `truth.json`. What the files hold is described in `generate.py`.

`--extend` is for a folder that tests may be reading right now: it adds what is missing and
leaves every file that is already right untouched (see `generate.extend_dataset`). Writing a
folder afresh under running tests gives them half-written files and failures nobody can repeat.
"""
import argparse
import os
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.synth.generate import PRESETS, extend_dataset, make_dataset  # noqa: E402
from tools.synth.verify import verify  # noqa: E402
from tools.synth import seeds  # noqa: E402


def _extend(a):
    t0 = time.perf_counter()
    try:
        got = extend_dataset(a.out, preset=a.preset, seed=a.seed, replace_changed=a.replace_changed)
    except ValueError as e:
        print("extend: %s" % e)
        return 2
    print("extend %s: preset %s, seed %d, in %.1f s: %d file(s) already right and not touched, "
          "%d added, %d changed, %d not from the generator" % (
              os.path.abspath(a.out), got["preset"], got["seed"], time.perf_counter() - t0,
              len(got["same"]), len(got["added"]), len(got["changed"]), len(got["extra"])))
    for rel in got["added"]:
        print("  added    " + rel)
    for rel in got["changed"]:
        print("  changed  " + rel)
    for rel in got["extra"]:
        print("  extra    " + rel)
    if not got["written"]:
        print("extend: NOTHING WRITTEN. The generator no longer writes the %d changed file(s) as they "
              "are in the folder. Write a new folder under a new name, or, when no test is running, "
              "pass --replace-changed." % len(got["changed"]))
        return 1
    return 0


def main(argv=None):
    """The command line; returns the exit code (1 when the folder written does not verify, or an
    extension found changed files; 2 when there is nothing to extend)."""
    p = argparse.ArgumentParser(prog="python tools/synth/make_dataset.py",
                                description="Write a simulated dataset and its truth.json.")
    p.add_argument("--out", required=True, help="the folder to write (created)")
    p.add_argument("--preset", default=None, choices=sorted(PRESETS),
                   help="default: small (with --extend: the folder's own)")
    p.add_argument("--seed", type=int, default=None, help="default: the environment variable of tools/synth/seeds.py (APP_SEED), else 1 (with --extend: the folder's own)")
    p.add_argument("--extend", action="store_true",
                   help="add what is missing to an existing folder; touch no file that is right")
    p.add_argument("--replace-changed", action="store_true",
                   help="with --extend: also swap in files whose bytes changed")
    p.add_argument("--no-verify", action="store_true", help="do not read the folder back")
    a = p.parse_args(argv)
    if a.extend:
        code = _extend(a)
        if code or a.no_verify:
            return code
    else:
        preset, seed = a.preset or "small", seeds.env_seed(1) if a.seed is None else a.seed
        t0 = time.perf_counter()
        truth = make_dataset(a.out, preset=preset, seed=seed)
        dt = time.perf_counter() - t0
        size = sum(f["bytes"] for f in truth["files"].values())
        print("wrote %s: preset %s, seed %d, in %.1f s: %d group file(s) with %d rows (%d with a target), "
              "%d feature(s) of which %d informative, %d awkward file(s), %.1f MB" % (
                  os.path.abspath(a.out), preset, seed, dt, truth["totals"]["groups"],
                  truth["totals"]["rows"], truth["totals"]["labelled"], len(truth["columns"]["features"]),
                  len(truth["relation"]["informative"]), len(truth["awkward"]), size / 1e6))
        if a.no_verify:
            return 0
    problems = verify(a.out)
    for line in problems:
        print("  - " + line)
    print("verify: %s" % ("FAIL, %d problem(s)" % len(problems) if problems else "OK"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
