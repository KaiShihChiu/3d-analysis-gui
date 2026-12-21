"""The gallery as a test starts it (D-18): `python -m tests.plot._gallery_child <gallery arguments>`.

Same as `python -m semlab.plot`, but its Tk root is made by the quiet class of
`tests.plot._background.install_quiet_tk`, so the child never takes the foreground (the gallery's own
`tk.Tk()` is a bare root; semlab/plot never imports semlab.ui)."""
import sys

from tests.plot import _background

if __name__ == "__main__":
    _background.install_quiet_tk()
    from semlab.plot import gallery
    sys.exit(gallery.main(sys.argv[1:]))
