#!/usr/bin/env python3
"""How many of n units may pass a chance guard by luck (L-32).

A guard built at level alpha (chance_r2 uses CHANCE_ALPHA = 0.05 per die) lets about alpha * n of n unrelated
units through. This prints the smallest k with P(X > k) < tail for X ~ Binomial(n, alpha): assert
`n_passing <= k` in a test on random data, never `n_passing == 0`.

  python chance_bound.py 24            -> bound for 24 dies at alpha 0.05, tail 0.001
  python chance_bound.py 50 --alpha 0.05 --tail 0.0001
"""
import argparse
import math
import sys


def bound(n: int, alpha: float, tail: float) -> int:
    cdf = 0.0
    for k in range(n + 1):
        cdf += math.comb(n, k) * alpha ** k * (1 - alpha) ** (n - k)
        if 1.0 - cdf < tail:
            return k
    return n


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, help="units the guard is applied to (dies)")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--tail", type=float, default=0.001, help="accepted chance that the test fails on honest code")
    a = ap.parse_args(argv)
    k = bound(a.n, a.alpha, a.tail)
    print("n=%d alpha=%g: expect %.1f by luck; assert at most %d (P(more) < %g)" % (a.n, a.alpha, a.n * a.alpha, k, a.tail))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
