"""An image given as a function (plan item W12-ml-depth, inbox E-609).

At the owner's scale an image is 2000 x 2000 float32 (16 MB) and a csv has 90 sites: a job that holds every site's image
holds 1.5 GB. A site's image (`CsvSite.image`, `GateSite.image` ... ) may therefore be a plain function that takes no
argument and returns the 2-D array (it reads the file); each step reads it where it needs it, as a local, and the array
goes with the step's loop over the sites. An array is taken as it is.
"""
from typing import Any

import numpy as np


def image_of(v: Any):
    """The 2-D array of `v`: `v` itself, or what `v()` returns when `v` is a function; None stays None."""
    if v is None or isinstance(v, np.ndarray):
        return v
    if callable(v):
        return v()
    return v
