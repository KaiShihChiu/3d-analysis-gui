"""A site's image as a function (plan item W12-ui-lazy-images, inbox E-615).

At the owner's scale an image is 2000 x 2000 (16 MB as float32) and a csv has 90 sites: a job that holds every site's array
holds 1.5 GB. The jobs of `semlab.ml` take `image` / `images[...]` as a function with no argument (`semlab.ml.lazyimg`): each
step reads it where it needs it and lets it go. `FileImage` is that function. It is a plain module-level class so it
pickles into the process pool: the file is read in the worker that runs the step, never on the Tk thread and not in the
thread job that builds the request (which only looks the path up).

`SiteImages(ws, did, crop)` finds the file of (site, channel) in one query; a channel with no single file of its own
(a missing channel, two files, sumExternal) is read at once through `ws.read_channel`, so its refusal words and its
cache are the ones of before (an array: that image stays in memory).
"""
from typing import Any, Dict, List, Optional, Tuple


class FileImage:
    """The 2-D float32 array of one image file, `crop_bottom` rows cut off, read when called."""
    __slots__ = ("path", "crop")

    def __init__(self, path: str, crop: int = 0) -> None:
        self.path = str(path)
        self.crop = int(crop or 0)

    def __call__(self) -> Any:
        from semlab.data import load_image_array
        return load_image_array(self.path, crop_bottom=self.crop)

    def __getstate__(self) -> Tuple[str, int]:
        return (self.path, self.crop)

    def __setstate__(self, st: Tuple[str, int]) -> None:
        self.path, self.crop = st

    def __repr__(self) -> str:
        return "FileImage(%r, crop=%d)" % (self.path, self.crop)

    def size(self) -> Tuple[int, int]:
        """(width, height) of the file before any crop, from its header (nothing decoded)."""
        from PIL import Image
        with Image.open(self.path) as img:
            return int(img.size[0]), int(img.size[1])


class SiteImages:
    """The images of csv `did`'s sites, as functions where one file holds them. Built in a thread job (one query)."""

    def __init__(self, ws: Any, did: int, crop: int = 0) -> None:
        self.ws = ws
        self.did = int(did)
        self.crop = int(crop or 0)
        self.files: Dict[Tuple[int, str], List[str]] = {}
        idx = ws.images(dataset_id=self.did)
        if len(idx):
            for s, ch, p in zip(idx["site"].tolist(), idx["channel"].tolist(), idx["path"].tolist()):
                self.files.setdefault((int(s), str(ch).lower()), []).append(str(p))

    def get(self, site: int, channel: str) -> Any:
        """What a job takes as the image: a `FileImage` when exactly one file of the site has the channel, else the array
        `ws.read_channel` returns (sumExternal), or its DataError (no file, two files)."""
        got = self.files.get((int(site), str(channel).lower()), [])
        if len(got) == 1:
            return FileImage(got[0], self.crop)
        return self.ws.read_channel(int(site), channel, dataset_id=self.did, crop_bottom=self.crop)


def size_of(img: Any, crop: int = 0) -> Optional[Tuple[int, int]]:
    """(width, height before the crop) of an image given as an array or a `FileImage`."""
    if img is None:
        return None
    if isinstance(img, FileImage):
        return img.size()
    return int(img.shape[1]), int(img.shape[0]) + int(crop or 0)
