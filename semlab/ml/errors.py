"""Errors of semlab.ml (contracts 2.1)."""


class MlError(Exception):
    """A modelling problem whose text is fit to show the user (too few groups, no usable feature...)."""


class Cancelled(Exception):
    """Raised by a long function of semlab.ml when its `cancel` callable returns true."""
