"""Print the agent-crew commands that set up the building parts of a tkinter-app-kit project.

Problem it prevents: owned paths typed by hand drift from the repository layout, and two roles
end up able to write the same folder.

    python crew_roles.py --package myapp [--model opus] [--no-compute] [--crew "<crew command>"]

It prints commands and runs nothing: review them, then run them after `crew init`, and finish
with `crew generate`, `crew setup`, `crew doctor`. The entry point of each role is the file of
the same name in this skill's `agents/` folder: name it in the role's first brief.
Standard library only; Python 3.8.
"""
import argparse
import sys

ROLES = [
    # name, dept, paths, check seconds, description
    ("data", "build", ["{pkg}/data/", "tests/data/"], 300,
     "Loading, parsing and stores; facts a tab needs; functions that jobs call. No tkinter."),
    ("compute", "build", ["{pkg}/core/", "tests/core/"], 300,
     "The computations that run in jobs, cut into batches; results as data. No tkinter."),
    ("charts", "build", ["tkkit/plot/", "tests/kit/test_plot_", "tests/ui/test_charts.py"], 300,
     "Charts on tk Canvas: legend outside the plot, thinned ticks, sizes from tokens, raster for many points."),
    ("interface", "build", ["{pkg}/ui/", "tkkit/widgets/", "tkkit/blocks/", "tkkit/runtime/", "tests/ui/"], 900,
     "The shell, the tabs built from blocks, jobs wiring, layout and latency tests."),
    ("test", "quality", ["tools/", "tests/e2e/", "checks/", "tkkit/testing/", "sample_data/"], 900,
     "Simulated data with truth, acceptance tests, the walk and its HTML report, the checks."),
]


def commands(package, model, crew, with_compute=True):
    """The command lines, in the order to run them."""
    out = []
    for name, dept, paths, seconds, description in ROLES:
        if name == "compute" and not with_compute:
            continue
        owned = ",".join(p.format(pkg=package) for p in paths)
        if name == "data" and not with_compute:
            owned += ",%s/core/,tests/core/" % package
        exclude = "tests/ui/test_charts.py" if name == "interface" else ""
        out.append('%s role add %s --dept %s --kind secondary --model %s --paths "%s" --description "%s"'
                   % (crew, name, dept, model, owned, description))
        line = '%s role set %s --check checks/%s.py --check-seconds %d' % (crew, name, name, seconds)
        if exclude:
            line += ' --exclude "%s"' % exclude
        out.append(line)
    out.append("%s generate" % crew)
    out.append("%s setup" % crew)
    out.append("%s doctor" % crew)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--package", required=True, help="the product's package name (the folder scaffold.py made)")
    ap.add_argument("--model", default="opus", help="the model of the building roles")
    ap.add_argument("--no-compute", action="store_true",
                    help="no separate compute role: data also owns <package>/core")
    ap.add_argument("--crew", default="crew", help="how the crew CLI is called on this machine")
    args = ap.parse_args(argv)
    for line in commands(args.package, args.model, args.crew, not args.no_compute):
        print(line)
    print("# entry points: agents/data.md, compute.md, charts.md, interface.md, test.md of the skill;")
    print("# the reviewer (agents/reviewer.md) is not a crew role: spawn it fresh each time.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
