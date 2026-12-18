"""A site's image as a function (plan items W12-ui-lazy-images, inbox E-615, and W12-ui-sumex-lazy, inbox E-622).

At the owner's scale an image is 2000 x 2000 (16 MB as float32) and a csv has 90 sites: a job that holds every site's array
holds 1.5 GB. The jobs of `semlab.ml` take `image` / `images[...]` as a function with no argument (`semlab.ml.lazyimg`): each
step reads it where it needs it and lets it go. `semlab.data.ImageFile` is that function (a path, a crop and a name: it pickles into the process pool and is read in the worker
that runs the step, never on the Tk thread and not in the thread job that builds the request, which only looks the path up).

`SiteImages(ws, did, crop)` gives `ws.image_file(...)` for every channel, sumExternal included. `image_file` never computes: the
SumEx tiff of a site is written by the scan of the source (the Registry scans with `sum_external=True`) or by
`build_sum_external`; one that is missing or stale is builder-data's plain DataError, raised at `get` inside the thread job and
shown as it is (`must_say` tells a loop that skips a channel the site lacks not to swallow it).
"""
from typing import Any, Optional, Tuple


class SiteImages:
    """The images of csv `did`'s sites, as functions where one file holds them. Built in a thread job (one query)."""

    def __init__(self, ws: Any, did: int, crop: int = 0) -> None:
        self.ws = ws
        self.did = int(did)
        self.crop = int(crop or 0)

    def get(self, site: int, channel: str) -> Any:
        """The `ImageFile` of the site's channel, nothing read; its DataError when the site lacks the channel, has two files
        of it, lacks a Topography image (sumExternal) or its SumEx file is not kept."""
        return self.ws.image_file(int(site), channel, dataset_id=self.did, crop_bottom=self.crop)


def must_say(exc: BaseException) -> bool:
    """True for the refusal of a derived file that is not kept (take it with the scan or `build_sum_external`): a job that skips
    a channel the site lacks must show this one, not skip the site."""
    return "build_sum_external" in str(exc)


def size_of(img: Any, crop: int = 0) -> Optional[Tuple[int, int]]:
    """(width, height before the crop) of an image given as an array or an `ImageFile`."""
    if img is None:
        return None
    from semlab.data import ImageFile
    if isinstance(img, ImageFile):
        return img.size()
    return int(img.shape[1]), int(img.shape[0]) + int(crop or 0)
