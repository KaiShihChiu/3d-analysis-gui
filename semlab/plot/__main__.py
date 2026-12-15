"""`python -m semlab.plot` opens the gallery of every widget (`--export DIR` writes PNGs instead)."""
import sys

from .gallery import main

if __name__ == "__main__":
    sys.exit(main())
