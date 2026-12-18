"""The optional accelerators, asked for in one place: a chart must import and draw without numpy
and without Pillow, and a test must be able to take them away.

`numpy_or_none()` and `pillow_or_none()` import lazily, inside the call that needs them, and give
None when the package is missing or when `FORCE_PURE` is set (tests set it to prove the fallback).
"""
from typing import Any, Optional, Tuple

FORCE_PURE = False
"""Tests set this True: both functions then answer None, as on a machine without the packages."""

_CACHE = {}


def numpy_or_none() -> Optional[Any]:
    """The numpy module, or None when it is not installed (or `FORCE_PURE`)."""
    if FORCE_PURE:
        return None
    if "np" not in _CACHE:
        try:
            import numpy
            _CACHE["np"] = numpy
        except Exception:                # noqa: BLE001  a broken install counts as none
            _CACHE["np"] = None
    return _CACHE["np"]


def pillow_or_none() -> Optional[Tuple[Any, Any, Any]]:
    """(PIL.Image, PIL.ImageDraw, PIL.ImageTk), or None when Pillow is not installed (or
    `FORCE_PURE`)."""
    if FORCE_PURE:
        return None
    if "pil" not in _CACHE:
        try:
            from PIL import Image, ImageDraw, ImageTk
            _CACHE["pil"] = (Image, ImageDraw, ImageTk)
        except Exception:                # noqa: BLE001
            _CACHE["pil"] = None
    return _CACHE["pil"]


def floats(values) -> list:
    """A flat list of floats from any sequence (a numpy array, a list, a generator); a value that is
    not a number becomes NaN. Guarantees every element is a float."""
    np = numpy_or_none()
    if np is not None and hasattr(values, "dtype"):
        try:
            return np.asarray(values, dtype=float).ravel().tolist()
        except (TypeError, ValueError):
            pass
    out = []
    for v in values:
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            out.append(float("nan"))
    return out


def natural_key(s) -> list:
    """A sort key that puts "run 2" before "run 10"."""
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]
