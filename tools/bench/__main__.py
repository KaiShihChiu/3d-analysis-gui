"""`python -m tools.bench [--preset real] [--only G5,G7] [--png-dir DIR]`: the latency bench (acceptance.md G)."""
import argparse
import shutil
import sys
import traceback

from tools.bench import IDLE_P95_LOADED_MS
from tools.bench.scenarios import SCENARIOS, Context, Line, idle_baseline, judge


def _fmt(b):
    if b is None:
        return "no baseline (semlab.runtime missing)"
    return "idle Tk p95 %.1f ms, max %.1f ms over %d ticks" % (b["p95_ms"], b["max_ms"], int(b["n"]))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.bench")
    p.add_argument("--preset", default="real", choices=["small", "medium", "real", "large"],
                   help="the budgets of ui.md 9 hold on real; a number on a smaller table does not count")
    p.add_argument("--only", default="", help="comma separated scenario ids, e.g. G5,G7")
    p.add_argument("--png-dir", default=None, help="where G7 saves its PNGs (default: a new temp folder)")
    a = p.parse_args(argv)
    only = {s.strip().upper() for s in a.only.split(",") if s.strip()}
    ctx = Context(a.preset, png_dir=a.png_dir)
    lines, loaded = [], []
    print("bench on preset %s%s" % (a.preset, "" if a.preset == "real" else
                                    " (budgets are set for real: these numbers do not count)"))
    try:
        for sid, fn in SCENARIOS:
            if only and sid not in only:
                continue
            before = idle_baseline()
            try:
                out = fn(ctx)
            except Exception as e:
                out = [Line(sid, "fail", "raised %s: %s" % (type(e).__name__, e))]
                traceback.print_exc()
            after = idle_baseline() if any(l.status == "fail" for l in out) else None
            out = judge(out, [before, after])
            base = Line(sid, "info", "baseline before: %s%s" % (_fmt(before), "" if after is None else
                                                                 "; after: %s" % _fmt(after)))
            for line in [base] + out:
                print(line)
                sys.stdout.flush()
            lines.extend(out)
            loaded.extend(b for b in (before, after) if b is not None and b["p95_ms"] > IDLE_P95_LOADED_MS)
    finally:
        shutil.rmtree(ctx._tmp, ignore_errors=True)
    n = {k: sum(1 for l in lines if l.status == k) for k in ("ok", "fail", "skip", "invalid")}
    print("bench: %d ok, %d over budget, %d not measured yet, %d not valid" % (n["ok"], n["fail"], n["skip"],
                                                                              n["invalid"]))
    if n["invalid"]:
        print("bench: %d line(s) over budget while the machine was loaded (worst idle p95 %.1f ms, quiet is under "
              "%.0f ms): those lines prove nothing either way; run again on a quiet machine"
              % (n["invalid"], max(b["p95_ms"] for b in loaded), IDLE_P95_LOADED_MS))
    return 1 if n["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
