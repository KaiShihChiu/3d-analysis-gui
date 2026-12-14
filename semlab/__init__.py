"""SEM/TEM Lab: register SEM feature csvs, TEM references and SEM images, explore and align them,
fit RidgeCV models under leave-one-group-out validation, and keep every run as a record.

Layers (see docs/spec/architecture.md):
    semlab.data     registry, loaders, alignment     no tkinter
    semlab.ml       validation, selection, images    no tkinter
    semlab.plot     charts on a tk Canvas            knows nothing of data or ml
    semlab.runtime  background jobs                  no tkinter
    semlab.ui       the application                  the only layer that ties the others together
"""

__version__ = "0.1.0"
