"""The entry point.

    python -m app [--data FOLDER] [--stall-report]

`--data FOLDER` loads a folder of csv tables at once (try the generated `sample_data`).
`--stall-report` measures how late the Tk thread ran during the session and prints it at close.

The main guard matters: the process pool starts this module again in every worker.
"""
import argparse
import multiprocessing
import sys

from app import APP_TITLE


def main(argv=None):
    parser = argparse.ArgumentParser(prog=__package__ or "app", description=APP_TITLE)
    parser.add_argument("--data", metavar="FOLDER", help="a folder of csv tables to load at once")
    parser.add_argument("--stall-report", action="store_true",
                        help="print how late the Tk thread ran, at close")
    args = parser.parse_args(argv)

    from app.ui.app import build_app
    from tkkit.blocks.shell import make_app_root

    root = make_app_root()                  # dpi awareness, the root, the theme: in that order
    shell = build_app(root, data=args.data)
    shell.run()
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
