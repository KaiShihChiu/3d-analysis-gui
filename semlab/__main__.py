"""`python -m semlab` starts the application."""
import sys


def main():
    from semlab.ui.app import main as run_app
    return run_app(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
