"""Synthetic SEM/TEM fixtures (docs/spec/data-formats.md section 4).

    from tools.synth import make_fixtures
    truth = make_fixtures(out_folder, preset="small", seed=7)

The returned dict is also written to `<out>/truth.json`: it is the project's ground truth. This package
imports nothing of `semlab`, so it stays right independently of the code it tests.

Command line: `python -m tools.synth.make_fixtures --out <folder> --preset small|medium|large [--seed 7]`.
"""

PRESETS = ("small", "medium", "large")


def make_fixtures(out, preset="small", seed=7):
    # type: (str, str, int) -> dict
    """Write the fixture tree for `preset` into `out` and return the truth (also in truth.json)."""
    from tools.synth.generate import make_fixtures as _make
    return _make(out, preset=preset, seed=seed)
