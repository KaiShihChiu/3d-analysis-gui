"""SEM image files: names, wafer guess, loading 8-bit and 16-bit tiff, display scaling, thumbnails (contracts 1.7)."""
import hashlib
import os
import re
import threading
from dataclasses import dataclass, field
from typing import Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from PIL import Image

from .errors import DataError

_LUMA = np.array([0.299, 0.587, 0.114], dtype=np.float32)

IMAGE_EXTENSIONS = (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp")


@dataclass(frozen=True)
class ImageName:
    channel: str        # any name the patterns give ('internal', 'topo<N>' for the defaults)
    site: int
    lot: str = ""       # from {lot} / {wafer} of a pattern, else ""
    wafer: str = ""
    # 'BSE', 'SE' or '' (a channel the project named itself); not part of equality, so ImageName(channel,
    # site) compares as it always did
    detector: str = field(default="", compare=False)


@dataclass(frozen=True)
class ImagePattern:
    """One way the project names its image files (contracts 1.7, decision D-15).

    template: 'S{site}_TOPO{k}', '{channel}_Site_{site}_', '{lot}/{wafer}/img_{site}', or a regular expression
    (is_regex) with the named group site and optionally channel, k, lot, wafer. channel: the channel's
    name, may hold '{k}'; '' when the template has {channel}."""
    template: str
    channel: str = ""
    is_regex: bool = False
    detector: str = ""   # 'BSE', 'SE' or '': lets the UI group channels by detector (D-16)

    def to_dict(self) -> dict:
        return {"template": self.template, "channel": self.channel, "is_regex": bool(self.is_regex),
                "detector": self.detector}

    @staticmethod
    def from_dict(d: dict) -> "ImagePattern":
        return ImagePattern(str(d.get("template", "")), str(d.get("channel", "") or ""),
                            bool(d.get("is_regex", False)), str(d.get("detector", "") or ""))


# D-16: the built-in rules search for the tokens the owner vouches for, anywhere in the name, in either
# order, case ignored: SE = 'topography<N>' and 'site<digits>', BSE = 'internal' and 'site<digits>'. The site
# is the digits right after 'site' (separators _ - . and blanks allowed); other digits are ignored. SE is
# tried first, so a name with both words is SE (the scan warns).
_SEP = r"[\s_.\-]*"
DEFAULT_IMAGE_PATTERNS = (
    ImagePattern(r"(?=.*?topography" + _SEP + r"(?P<k>\d+))(?=.*?site" + _SEP + r"(?P<site>\d+)).*",
                 "topo{k}", True, "SE"),
    ImagePattern(r"(?=.*?internal)(?=.*?site" + _SEP + r"(?P<site>\d+)).*", "internal", True, "BSE"),
)


# D-37: a channel name is one name whatever its case. A name equal, case ignored, to a built-in name
# ('internal', 'topo<N>') is spelled as the built-in; any other name keeps the first spelling met.
_BUILTIN_CHANNEL = re.compile(r"(?:internal|topo(?:0|[1-9]\d*))\Z", re.IGNORECASE)


def _builtin_channel(name: str) -> Optional[Tuple[str, str]]:
    """(built-in spelling, its detector) when `name` is a built-in channel name case ignored, else None."""
    text = str(name)
    if _BUILTIN_CHANNEL.match(text) is None:
        return None
    low = text.lower()
    return low, ("BSE" if low == "internal" else "SE")


class _ChannelSpelling:
    """Folds channel names to one spelling each (D-37): the built-in's, else the first spelling registered."""

    def __init__(self, first: Sequence[str] = ()):
        self._seen = {}
        for name in first:
            self(name)

    def __call__(self, name: str) -> str:
        text = str(name)
        hit = _builtin_channel(text)
        if hit is not None:
            return hit[0]
        return self._seen.setdefault(text.lower(), text)


def fold_channel(name: str, first: Sequence[str] = ()) -> str:
    """The one spelling of a channel name (decision D-37): the built-in's when the name equals 'internal' or
    'topo<N>' case ignored, else the first of `first` equal to it case ignored, else the name as given."""
    return _ChannelSpelling(first)(name)


def _fixed_channels(patterns: Sequence[ImagePattern]) -> list:
    """The channel names patterns give as they are written (not '{channel}' captures, not names with {k})."""
    return [str(p.channel) for p in patterns
            if isinstance(p, ImagePattern) and str(p.channel).strip() and "{k}" not in str(p.channel)]


def both_detector_words(filename: str) -> bool:
    """True when a name holds both 'internal' and 'topography<N>' (read as SE; the scan warns)."""
    low = os.path.basename(str(filename)).lower()
    return "internal" in low and re.search(r"topography" + _SEP + r"\d", low) is not None

_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
_GROUP_RX = {"site": r"\d+", "k": r"\d+", "channel": r"[A-Za-z0-9.\-]+", "lot": r"[A-Za-z0-9.\-]+",
             "wafer": r"[A-Za-z0-9.\-]+"}
_KNOWN_GROUPS = set(_GROUP_RX)
_compiled_cache = {}
_cache_lock = threading.Lock()


def _template_regex(template: str) -> str:
    """The regular expression of a template; DataError saying why it cannot be used."""
    out, pos, seen = [], 0, set()
    text = str(template)
    for m in _PLACEHOLDER.finditer(text):
        out.append(_literal(text[pos:m.start()]))
        name = m.group(1).strip().lower()
        if name not in _KNOWN_GROUPS:
            raise DataError("Unknown placeholder {%s}: use {site}, {k}, {channel}, {lot}, {wafer} or *." % m.group(1))
        if name in seen:
            raise DataError("The placeholder {%s} stands twice." % name)
        seen.add(name)
        out.append("(?P<%s>%s)" % (name, _GROUP_RX[name]))
        pos = m.end()
    out.append(_literal(text[pos:]))
    if "site" not in seen:
        raise DataError("The template has no {site}: the site number is what ties an image to the csv.")
    return "".join(out)


def _literal(text: str) -> str:
    parts = []
    for ch in text:
        if ch == "*":
            parts.append(".*?")
        elif ch in "/\\":
            parts.append(r"[\\/]+")
        elif ch in "{}":
            raise DataError("A brace that is not part of a placeholder: %r." % text)
        else:
            parts.append(re.escape(ch))
    return "".join(parts)


def _compile(p: ImagePattern):
    """(compiled regex, matches against the folder too) of a pattern; DataError when it cannot be used."""
    with _cache_lock:
        hit = _compiled_cache.get(p)
    if hit is not None:
        return hit
    if not isinstance(p, ImagePattern) or not str(p.template).strip():
        raise DataError("An image pattern needs a template.")
    if p.is_regex:
        try:
            rx = re.compile(p.template, re.IGNORECASE)
        except re.error as e:
            raise DataError("The regular expression %r is not valid: %s" % (p.template, e))
        groups = set(rx.groupindex)
        if "site" not in groups:
            raise DataError("The regular expression has no named group site: write (?P<site>\\d+).")
        unknown = groups - _KNOWN_GROUPS
        if unknown:
            raise DataError("Unknown named group%s %s: use site, k, channel, lot or wafer."
                            % ("s" if len(unknown) > 1 else "", ", ".join(sorted(unknown))))
        body = p.template
    else:
        body = _template_regex(p.template)
        groups = set(re.compile(body).groupindex)
    if "channel" not in groups and not str(p.channel).strip():
        raise DataError("The pattern needs a channel name, or {channel} in the template.")
    if "{k}" in str(p.channel) and "k" not in groups:
        raise DataError("The channel %r uses {k}, but the template has no {k}." % p.channel)
    folder = "/" in str(p.template) or (not p.is_regex and "\\" in str(p.template))
    try:
        rx = re.compile((r"(?:^|.*[\\/])" if folder else "") + "(?:" + body + r")\Z", re.IGNORECASE | re.DOTALL)
    except re.error as e:
        raise DataError("The pattern %r cannot be used: %s" % (p.template, e))
    out = (rx, folder)
    with _cache_lock:
        _compiled_cache[p] = out
    return out


def check_image_pattern(pattern: ImagePattern) -> Optional[str]:
    """None when the pattern can be used, else one line saying why not."""
    try:
        _compile(pattern)
    except DataError as e:
        return str(e)
    return None


def _apply(p: ImagePattern, rx, folder_too: bool, stem: str, folder: str,
           spell: Optional[_ChannelSpelling] = None) -> Optional[ImageName]:
    subject = (folder.rstrip("\\/") + "/" + stem) if folder_too else stem
    m = rx.match(subject)
    if m is None:
        return None
    g = m.groupdict()
    try:
        site = int(g["site"])
    except (TypeError, ValueError):
        return None
    if g.get("channel"):
        channel = str(g["channel"])
    else:
        channel = str(p.channel).replace("{k}", str(int(g["k"])) if g.get("k") else "")
    detector = str(p.detector or "")
    builtin = _builtin_channel(channel)
    if builtin is not None:   # D-37: TOPO1 is topo1, with the built-in's detector unless the pattern names one
        channel = builtin[0]
        detector = detector or builtin[1]
    elif spell is not None:
        channel = spell(channel)
    return ImageName(channel, site, str(g.get("lot") or ""), str(g.get("wafer") or ""), detector)


def parse_image_name(filename: str, patterns: Optional[Sequence[ImagePattern]] = None,
                     folder: str = "", channels: Sequence[str] = ()) -> Optional[ImageName]:
    """The channel and site (and lot, wafer) a file name gives; None when no pattern matches.

    The project's patterns come first, then DEFAULT_IMAGE_PATTERNS; the whole name without its extension
    is matched, case ignored; a template with '/' is matched against the end of the folder path too.
    The channel is spelled once whatever its case (D-37): a built-in name ('internal', 'topo<N>') as the
    built-in, else as the first of `channels` (the spellings already registered) and then of the patterns'
    channel names that equals it case ignored, else as the file writes it."""
    text = str(filename).strip()
    name = os.path.basename(text)
    if not folder:
        folder = os.path.dirname(text)
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext not in IMAGE_EXTENSIONS or not stem:
        return None
    project = list(patterns or [])
    spell = _ChannelSpelling(list(channels or ()) + _fixed_channels(project))
    for p in project + list(DEFAULT_IMAGE_PATTERNS):
        try:
            rx, folder_too = _compile(p)
        except DataError:
            continue  # check_image_pattern says why; an unusable pattern matches nothing
        hit = _apply(p, rx, folder_too, stem, folder, spell)
        if hit is not None:
            return hit
    return None


def suggest_image_pattern(filename: str, site_text: str, channel_text: str = "") -> ImagePattern:
    """A template from one example: the marked parts become {site} and {channel}, the text between
    them stays, other words holding digits become '*'. A starting point the user can edit."""
    stem = os.path.splitext(os.path.basename(str(filename).strip()))[0]
    site_text, channel_text = str(site_text).strip(), str(channel_text).strip()
    if not site_text:
        raise DataError("Mark the site number in the example name.")
    low = stem.lower()
    s0 = low.rfind(site_text.lower())
    if s0 < 0:
        raise DataError("%r is not in the name %r." % (site_text, stem))
    spans = [(s0, s0 + len(site_text), "{site}")]
    if channel_text:
        c0 = -1
        start = 0
        while True:  # an occurrence that does not overlap the site
            c0 = low.find(channel_text.lower(), start)
            if c0 < 0 or c0 + len(channel_text) <= s0 or c0 >= s0 + len(site_text):
                break
            start = c0 + 1
        if c0 < 0:
            raise DataError("%r is not in the name %r (apart from the site)." % (channel_text, stem))
        spans.append((c0, c0 + len(channel_text), "{channel}"))
    spans.sort()
    out, pos = [], 0
    for a, b, ph in spans:
        out.append(_generalise(stem[pos:a]))
        out.append(ph)
        pos = b
    out.append(_generalise(stem[pos:]))
    template = re.sub(r"\*+", "*", "".join(out))
    return ImagePattern(template, "" if channel_text else "internal", False)


def _generalise(text: str) -> str:
    """Words (letters and digits) holding a digit become '*'; the rest stays as it is."""
    return re.sub(r"[A-Za-z0-9]*\d[A-Za-z0-9]*", "*", text)


def preview_image_patterns(paths: Sequence[str], patterns: Sequence[ImagePattern],
                           channels: Sequence[str] = ()) -> pd.DataFrame:
    """path, channel, site, lot, wafer, pattern (index in `patterns` of the one that matched, -1 for none).
    Only the given patterns are tried: pass list(project) + list(DEFAULT_IMAGE_PATTERNS) for the defaults.
    Channels are spelled once whatever their case (D-37): the built-in's spelling, else the first met in
    `channels` (the workspace's), then in the patterns' channel names, then in path order."""
    spell = _ChannelSpelling(list(channels or ()) + _fixed_channels(list(patterns)))
    compiled = []
    for i, p in enumerate(patterns):
        try:
            compiled.append((i, p) + _compile(p))
        except DataError:
            continue
    rows = []
    for path in paths:
        text = str(path)
        stem, ext = os.path.splitext(os.path.basename(text))
        hit, idx = None, -1
        if ext.lower() in IMAGE_EXTENSIONS and stem:
            for i, p, rx, folder_too in compiled:
                hit = _apply(p, rx, folder_too, stem, os.path.dirname(text), spell)
                if hit is not None:
                    idx = i
                    break
        rows.append((text, hit.channel if hit else "", hit.site if hit else -1, hit.lot if hit else "",
                     hit.wafer if hit else "", idx))
    cols = ["path", "channel", "site", "lot", "wafer", "pattern"]
    if not rows:
        return pd.DataFrame({c: pd.Series([], dtype=np.int64 if c in ("site", "pattern") else object) for c in cols})
    out = pd.DataFrame.from_records(rows, columns=cols)
    out["site"] = out["site"].astype(np.int64)
    out["pattern"] = out["pattern"].astype(np.int64)
    return out


def path_parts(folder: str):
    return {p.strip().lower() for p in re.split(r"[\\/]+", str(folder)) if p.strip()}


def guess_wafer_from_path(folder: str, known: Sequence[Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    parts = path_parts(folder)
    pairs = []
    for lot, wafer in known:
        pair = (str(lot), str(wafer))
        if pair not in pairs:
            pairs.append(pair)
    both = [p for p in pairs if p[0] and p[1] and p[0].lower() in parts and p[1].lower() in parts]
    if len(both) == 1:
        return both[0]
    if len(both) > 1:
        return None
    by_wafer = [p for p in pairs if p[1] and p[1].lower() in parts]
    wafer_ids = {p[1].lower() for p in by_wafer}
    if len(wafer_ids) == 1:
        lots = {p[0] for p in pairs if p[1].lower() in wafer_ids}
        if len(lots) == 1:
            return by_wafer[0]
    return None


def _to_array(img: "Image.Image") -> np.ndarray:
    mode = img.mode
    if mode in ("RGB", "RGBA", "RGBX", "CMYK", "YCbCr", "P", "PA", "LAB", "HSV"):
        rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
        return rgb @ _LUMA
    if mode in ("LA", "La"):
        return np.asarray(img, dtype=np.float32)[..., 0]
    try:
        arr = np.asarray(img)
        if arr.dtype == object or arr.ndim == 0:
            raise ValueError("unsupported")
    except (ValueError, TypeError, SystemError):
        arr = np.asarray(img.convert("F"))
    arr = arr.astype(np.float32)
    if arr.ndim == 3:
        arr = arr[..., :3] @ _LUMA if arr.shape[2] >= 3 else arr[..., 0]
    return arr


def load_image_array(path: str, crop_bottom: int = 0) -> np.ndarray:
    try:
        with Image.open(path) as img:
            try:
                img.seek(0)
            except EOFError:
                pass
            img.load()
            arr = _to_array(img)
    except DataError:
        raise
    except Exception as e:  # Pillow raises many types for a file it cannot read
        raise DataError("%s cannot be read as an image: %s" % (os.path.basename(path), e))
    if arr.ndim != 2:
        raise DataError("%s is not a 2-D image." % os.path.basename(path))
    crop = int(crop_bottom or 0)
    if crop > 0:
        if crop >= arr.shape[0]:
            raise DataError("Cropping %d rows leaves nothing of %s (%d rows)." % (crop, os.path.basename(path), arr.shape[0]))
        arr = arr[:-crop]
    return np.ascontiguousarray(arr, dtype=np.float32)


def to_display_image(arr: np.ndarray, p_low: float = 1.0, p_high: float = 99.0):
    a = np.asarray(arr, dtype=np.float32)
    if a.ndim != 2:
        raise DataError("A display image needs a 2-D array.")
    fin = np.isfinite(a)
    out = np.zeros(a.shape, dtype=np.uint8)
    if fin.any():
        lo, hi = np.percentile(a[fin], [float(p_low), float(p_high)])
        if hi > lo:
            scaled = (np.where(fin, a, lo) - lo) / (hi - lo)
            out = (np.clip(scaled, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
        else:
            out[fin] = 128
    return Image.fromarray(out)


def thumbnail_key(path: str, size: int) -> str:
    ap = os.path.abspath(path)
    st = os.stat(ap)
    text = "%s|%d|%d|%d" % (ap, st.st_size, st.st_mtime_ns, int(size))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def make_thumbnail(path: str, size: int, cache_dir: str) -> str:
    try:
        key = thumbnail_key(path, size)
    except OSError as e:
        raise DataError("%s cannot be read: %s" % (os.path.basename(path), e))
    out = os.path.join(cache_dir, key + ".png")
    if os.path.isfile(out):
        return out
    os.makedirs(cache_dir, exist_ok=True)
    img = to_display_image(load_image_array(path))
    resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    img.thumbnail((int(size), int(size)), resample)
    tmp = "%s.%d.%d.tmp" % (out, os.getpid(), threading.get_ident())
    try:
        img.save(tmp, format="PNG")
        try:
            os.replace(tmp, out)
        except PermissionError:
            if not os.path.isfile(out):
                raise
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return out
