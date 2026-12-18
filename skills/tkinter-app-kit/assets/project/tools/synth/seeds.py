"""A test that passes on the seed its author looked at proves little: the author shaped the code
until that data went through. Tests on random simulated data take their seed from an environment
variable, so that the same tests are rerun on seeds nobody looked at, and a failure names the seed
that reproduces it.

    APP_SEED=12345 python -m unittest tests.data.test_seeded        # one named seed
    python -m tools.synth.seeds 5                                   # five seeds not looked at

In a test:

    from tools.synth import seeds
    SEED = seeds.env_seed(default=1)          # APP_SEED when set, else the author's seed 1
    ...
    self.assertEqual(problems, [], seeds.said(SEED))   # a failure message that says how to rerun

`AUTHOR_SEEDS` are the seeds the author used while building; `unseen(n)` never returns one of them.
Rename the variable for the product (`ENV`) and say so in docs/spec/acceptance.md. Standard library only.
"""
import argparse
import os
import random
import sys

ENV = "APP_SEED"
AUTHOR_SEEDS = (1, 2, 3)          # the seeds looked at while building; add the ones used by hand
LIMIT = 10 ** 9


def env_seed(default=1, name=None):
    """The seed named by the environment variable (`ENV`), else `default`. A value that is not a whole
    number is an error that names the variable: a silent fallback would rerun the author's seed."""
    name = name or ENV
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return int(default)
    try:
        return int(raw.strip())
    except ValueError:
        raise ValueError("%s=%r is not a whole number; give a seed like %s=12345" % (name, raw, name))


def unseen(n=3, avoid=AUTHOR_SEEDS, rng=None):
    """`n` different seeds that are not in `avoid`, drawn from the operating system's randomness (or
    from `rng`, a random.Random, for a repeatable draw)."""
    rng = rng or random.SystemRandom()
    out = []
    while len(out) < n:
        s = rng.randrange(10, LIMIT)
        if s not in avoid and s not in out:
            out.append(s)
    return out


def said(seed, name=None):
    """A sentence for a failure message: the command prefix that reproduces the run."""
    return "seed %d; to reproduce: %s=%d" % (seed, name or ENV, seed)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.synth.seeds", description="Print seeds nobody looked at.")
    p.add_argument("count", nargs="?", type=int, default=3)
    a = p.parse_args(argv)
    for s in unseen(a.count):
        print("%s=%d" % (ENV, s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
