"""Unsupervised image features: statistics, texture, PCA (contracts 2.4).

The images are read here with Pillow (no import of semlab.data). Every feature works on the image
scaled to 0..1 between its 1st and 99th percentile, so 8-bit and 16-bit files give comparable numbers.
"""
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import Cancelled, MlError

STAT_NAMES = (
    "mean", "std", "skew", "kurtosis", "p05", "p50", "p95", "entropy",
    "grad_mean", "grad_std", "lap_var",
    "fft_b0", "fft_b1", "fft_b2", "fft_b3", "fft_b4", "fft_b5", "fft_b6", "fft_b7",
    "glcm_contrast", "glcm_homogeneity", "glcm_energy", "glcm_correlation",
)   # type: Tuple[str, ...]

N_FFT_BANDS = 8
HIST_BINS = 64


@dataclass
class ImageFeatureConfig:
    stats: bool = True
    pca_components: int = 8        # 0 turns PCA off
    thumb_size: int = 64           # side of the square the image is reduced to for PCA
    crop_bottom: int = 0           # rows removed from the bottom (the data bar)
    glcm_levels: int = 16

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "ImageFeatureConfig":
        d = dict(d or {})
        base = ImageFeatureConfig()
        return ImageFeatureConfig(
            stats=bool(d.get("stats", base.stats)),
            pca_components=int(d.get("pca_components", base.pca_components)),
            thumb_size=int(d.get("thumb_size", base.thumb_size)),
            crop_bottom=int(d.get("crop_bottom", base.crop_bottom)),
            glcm_levels=int(d.get("glcm_levels", base.glcm_levels)),
        )


@dataclass
class PcaResult:
    scores: np.ndarray                     # (n_images, n_components)
    explained_variance_ratio: np.ndarray
    components: np.ndarray                 # (n_components, thumb_size ** 2)
    mean: np.ndarray


@dataclass
class ImageFeatureResult:
    features: pd.DataFrame                 # one row per image: path, then the feature columns
    columns: List[str]
    pca: Optional[PcaResult]
    failed: Dict[str, str]                 # path -> why it could not be read


# ---------------------------------------------------------------------------------------- reading

def _read_gray(path: str, crop_bottom: int = 0) -> np.ndarray:
    """2-D float64 array of the first page, colour converted to luminance, bottom rows cropped."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            try:
                im.seek(0)
            except EOFError:
                pass
            mode = im.mode
            if mode in ("1", "P", "PA", "LA", "RGB", "RGBA", "RGBX", "CMYK", "YCbCr", "LAB", "HSV"):
                arr = np.asarray(im.convert("L"), dtype=np.float64)
            elif mode in ("L", "I", "F") or mode.startswith("I;16"):
                arr = np.asarray(im, dtype=np.float64)
            else:
                arr = np.asarray(im.convert("F"), dtype=np.float64)
    except MlError:
        raise
    except Exception as e:   # Pillow raises many kinds (UnidentifiedImageError, OSError, ValueError...)
        raise MlError("Cannot read image %s: %s" % (path, e))
    if arr.ndim == 3:
        arr = arr[..., :3].mean(axis=2) if arr.shape[2] >= 3 else arr[..., 0]
    if arr.ndim != 2:
        raise MlError("Cannot read image %s: unexpected shape %r" % (path, arr.shape))
    crop = max(0, int(crop_bottom))
    if crop:
        if crop >= arr.shape[0]:
            raise MlError("Cannot crop %d rows from image %s of height %d." % (crop, path, arr.shape[0]))
        arr = arr[:arr.shape[0] - crop]
    if arr.size == 0:
        raise MlError("Image %s is empty." % path)
    arr = np.where(np.isfinite(arr), arr, 0.0)
    return arr


def _scale01(arr: np.ndarray) -> np.ndarray:
    """Scale to 0..1 between the 1st and 99th percentile, clipped; a flat image becomes all zeros."""
    lo, hi = np.percentile(arr, [1.0, 99.0])
    if not hi > lo:
        lo, hi = float(arr.min()), float(arr.max())
    if not hi > lo:
        return np.zeros_like(arr, dtype=np.float64)
    return np.clip((arr - lo) / (hi - lo), 0.0, 1.0)


# ------------------------------------------------------------------------------------- statistics

def _moments(v: np.ndarray) -> Tuple[float, float, float, float]:
    m = float(v.mean())
    d = v - m
    m2 = float(np.mean(d * d))
    if m2 <= 1e-20:
        return m, 0.0, 0.0, 0.0
    m3 = float(np.mean(d * d * d))
    m4 = float(np.mean((d * d) ** 2))
    return m, float(np.sqrt(m2)), m3 / m2 ** 1.5, m4 / (m2 * m2) - 3.0


def _entropy(v: np.ndarray) -> float:
    counts, _ = np.histogram(v, bins=HIST_BINS, range=(0.0, 1.0))
    p = counts[counts > 0] / float(v.size)
    return float(-np.sum(p * np.log2(p)))


def _fft_bands(img: np.ndarray) -> List[float]:
    h, w = img.shape
    power = np.abs(np.fft.fft2(img - img.mean())) ** 2
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    r = np.sqrt(fx * fx + fy * fy)
    r_max = float(r.max())
    power[0, 0] = 0.0       # the DC term is left out
    total = float(power.sum())
    if r_max <= 0 or total <= 1e-30:
        return [0.0] * N_FFT_BANDS
    band = np.minimum((r / r_max * N_FFT_BANDS).astype(np.int64), N_FFT_BANDS - 1)
    sums = np.bincount(band.ravel(), weights=power.ravel(), minlength=N_FFT_BANDS)
    return [float(s / total) for s in sums[:N_FFT_BANDS]]


def _glcm(img: np.ndarray, levels: int) -> List[float]:
    levels = max(2, int(levels))
    q = np.minimum((img * levels).astype(np.int64), levels - 1)
    pairs = []
    if q.shape[1] > 1:
        pairs.append((q[:, :-1].ravel(), q[:, 1:].ravel()))      # offset (0, 1)
    if q.shape[0] > 1:
        pairs.append((q[:-1, :].ravel(), q[1:, :].ravel()))      # offset (1, 0)
    if not pairs:
        return [0.0, 1.0, 1.0, 1.0]
    mats = []
    for a, b in pairs:
        m = np.bincount(a * levels + b, minlength=levels * levels).astype(np.float64).reshape(levels, levels)
        m = m + m.T          # symmetric
        mats.append(m / m.sum())
    p = np.mean(mats, axis=0)
    i = np.arange(levels, dtype=np.float64)[:, None]
    j = np.arange(levels, dtype=np.float64)[None, :]
    diff2 = (i - j) ** 2
    contrast = float(np.sum(p * diff2))
    homogeneity = float(np.sum(p / (1.0 + diff2)))
    energy = float(np.sqrt(np.sum(p * p)))
    mu_i = float(np.sum(i * p))
    mu_j = float(np.sum(j * p))
    sd_i = float(np.sqrt(np.sum(p * (i - mu_i) ** 2)))
    sd_j = float(np.sqrt(np.sum(p * (j - mu_j) ** 2)))
    if sd_i * sd_j <= 1e-12:
        correlation = 1.0    # a single grey level: perfectly predictable, as skimage reports it
    else:
        correlation = float(np.sum(p * (i - mu_i) * (j - mu_j)) / (sd_i * sd_j))
    return [contrast, homogeneity, energy, correlation]


def _stats_of(img: np.ndarray, config: ImageFeatureConfig) -> Dict[str, float]:
    from scipy import ndimage
    v = img.ravel()
    mean, std, skew, kurt = _moments(v)
    p05, p50, p95 = (float(x) for x in np.percentile(v, [5.0, 50.0, 95.0]))
    gx = ndimage.sobel(img, axis=1, mode="reflect")
    gy = ndimage.sobel(img, axis=0, mode="reflect")
    grad = np.hypot(gx, gy)
    lap = ndimage.laplace(img, mode="reflect")
    values = [mean, std, skew, kurt, p05, p50, p95, _entropy(v),
              float(grad.mean()), float(grad.std()), float(lap.var())]
    values += _fft_bands(img)
    values += _glcm(img, config.glcm_levels)
    out = {}
    for name, val in zip(STAT_NAMES, values):
        val = float(val)
        out[name] = val if np.isfinite(val) else 0.0
    return out


def image_stats(path: str, config: ImageFeatureConfig) -> Dict[str, float]:
    """[process] The STAT_NAMES of one image, all finite floats. MlError for an unreadable file."""
    img = _scale01(_read_gray(path, config.crop_bottom))
    return _stats_of(img, config)


def image_vector(path: str, config: ImageFeatureConfig) -> np.ndarray:
    """[process] The scaled image reduced to thumb_size square (bilinear), flattened, float32."""
    return _vector_of(_scale01(_read_gray(path, config.crop_bottom)), config)


def _vector_of(img: np.ndarray, config: ImageFeatureConfig) -> np.ndarray:
    from PIL import Image
    side = max(1, int(config.thumb_size))
    resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    small = Image.fromarray(np.ascontiguousarray(img, dtype=np.float32)).resize((side, side), resample)
    return np.asarray(small, dtype=np.float32).ravel().copy()


# --------------------------------------------------------------------------------------------- PCA

def fit_pca(vectors: np.ndarray, n_components: int) -> PcaResult:
    """[thread] PCA of the image vectors (rows); min(n_components, n_images - 1, d) components."""
    V = np.asarray(vectors, dtype=np.float64)
    if V.ndim != 2:
        V = V.reshape(len(V), -1) if V.size else np.zeros((0, 0))
    n, d = V.shape
    k = min(int(n_components), n - 1, d)
    mean = V.mean(axis=0) if n else np.zeros(d)
    if k < 1:
        return PcaResult(scores=np.zeros((n, 0)), explained_variance_ratio=np.zeros(0),
                         components=np.zeros((0, d)), mean=mean)
    from sklearn.decomposition import PCA
    pca = PCA(n_components=k, svd_solver="randomized", random_state=0)
    scores = pca.fit_transform(V)
    evr = np.asarray(pca.explained_variance_ratio_, dtype=np.float64)
    evr = np.where(np.isfinite(evr), evr, 0.0)
    return PcaResult(scores=np.asarray(scores, dtype=np.float64), explained_variance_ratio=evr,
                     components=np.asarray(pca.components_, dtype=np.float64),
                     mean=np.asarray(pca.mean_, dtype=np.float64))


# ------------------------------------------------------------------------------------ assembling

def _assemble(paths: Sequence[str], stats: Sequence[Optional[Dict[str, float]]],
              vectors: Sequence[Optional[np.ndarray]], config: ImageFeatureConfig,
              reasons: Dict[str, str]) -> ImageFeatureResult:
    paths = [str(p) for p in paths]
    stats = list(stats) if stats is not None else []
    vectors = list(vectors) if vectors is not None else []
    use_stats = bool(config.stats)
    use_pca = int(config.pca_components) > 0
    failed = {}   # type: Dict[str, str]
    ok = []
    for k, p in enumerate(paths):
        s = stats[k] if k < len(stats) else None
        v = vectors[k] if k < len(vectors) else None
        if (use_stats and s is None) or (use_pca and v is None):
            failed[p] = reasons.get(p, "could not be read")
            continue
        ok.append(k)

    columns = list(STAT_NAMES) if use_stats else []
    data = {"path": [paths[k] for k in ok]}   # type: Dict[str, Any]
    if use_stats:
        for name in STAT_NAMES:
            data[name] = np.array([float(stats[k].get(name, 0.0)) for k in ok], dtype=np.float64)

    pca = None
    if use_pca:
        if ok:
            vec = [np.asarray(vectors[k], dtype=np.float64).ravel() for k in ok]
            lens = {x.size for x in vec}
            if len(lens) != 1:
                raise MlError("The image vectors differ in length; use one thumb size for all images.")
            V = np.vstack(vec)
        else:
            side = max(1, int(config.thumb_size))
            V = np.zeros((0, side * side))
        pca = fit_pca(V, int(config.pca_components))
        for c in range(pca.scores.shape[1]):
            name = "pc%d" % (c + 1)
            columns.append(name)
            data[name] = pca.scores[:, c]

    features = pd.DataFrame(data, columns=["path"] + columns)
    return ImageFeatureResult(features=features, columns=columns, pca=pca, failed=failed)


def assemble_image_features(paths: Sequence[str], stats: Sequence[Optional[Dict[str, float]]],
                            vectors: Sequence[Optional[np.ndarray]],
                            config: ImageFeatureConfig) -> ImageFeatureResult:
    """[thread] Build the result from the per-image outputs of a process map (None for a failed image)."""
    return _assemble(paths, stats, vectors, config, {})


def extract_image_features(paths: Sequence[str], config: ImageFeatureConfig,
                           cancel: Optional[Callable[[], bool]] = None,
                           progress: Optional[Callable[[float, str], None]] = None) -> ImageFeatureResult:
    """[thread] [process] The reference path: every image in this thread, then the PCA."""
    import time
    paths = [str(p) for p in paths]
    stats = []   # type: List[Optional[Dict[str, float]]]
    vectors = []   # type: List[Optional[np.ndarray]]
    reasons = {}   # type: Dict[str, str]
    last = 0.0
    n = len(paths)
    for k, p in enumerate(paths):
        if cancel is not None and cancel():
            raise Cancelled()
        s, v = None, None
        try:
            img = _scale01(_read_gray(p, config.crop_bottom))
            if config.stats:
                s = _stats_of(img, config)
            if int(config.pca_components) > 0:
                v = _vector_of(img, config)
        except MlError as e:
            reasons[p] = str(e)
            s, v = None, None
        except Exception as e:   # one bad file must not stop the others
            reasons[p] = "%s: %s" % (type(e).__name__, e)
            s, v = None, None
        stats.append(s)
        vectors.append(v)
        now = time.perf_counter()
        if progress is not None and (now - last >= 0.05 or k + 1 == n):
            last = now
            progress((k + 1) / float(n + 1), "image %d of %d" % (k + 1, n))
    if cancel is not None and cancel():
        raise Cancelled()
    result = _assemble(paths, stats, vectors, config, reasons)
    if progress is not None:
        progress(1.0, "done")
    return result


def site_feature_table(features: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame:
    """[thread] One row per site (LOTID, WAFERID, SITE), one column per channel and feature,
    named IMG_<channel>_<feature>. Several images of one site and channel are averaged."""
    keys = ["LOTID", "WAFERID", "SITE"]
    feat_cols = [c for c in features.columns if c != "path"] if features is not None else []
    if features is None or len(features) == 0 or index is None or len(index) == 0 or not feat_cols:
        return pd.DataFrame({"LOTID": pd.Series([], dtype=object), "WAFERID": pd.Series([], dtype=object),
                             "SITE": pd.Series([], dtype=np.int64)}, columns=keys)
    need = ["path"] + keys + ["channel"]
    missing = [c for c in need if c not in index.columns]
    if missing:
        raise MlError("The image index lacks the column(s) %s." % ", ".join(missing))
    idx = index[need].drop_duplicates(subset=["path"], keep="first").copy()
    idx["LOTID"] = idx["LOTID"].astype(str)
    idx["WAFERID"] = idx["WAFERID"].astype(str)
    idx["SITE"] = pd.to_numeric(idx["SITE"], errors="coerce")
    idx["channel"] = idx["channel"].astype(str)
    merged = features[["path"] + feat_cols].merge(idx, on="path", how="inner")
    merged = merged[merged["SITE"].notna()]
    if len(merged) == 0:
        return pd.DataFrame({"LOTID": pd.Series([], dtype=object), "WAFERID": pd.Series([], dtype=object),
                             "SITE": pd.Series([], dtype=np.int64)}, columns=keys)
    merged["SITE"] = merged["SITE"].astype(np.int64)
    for c in feat_cols:
        merged[c] = pd.to_numeric(merged[c], errors="coerce")
    # the keys were made text above; observed=True so a categorical can never add empty sites (pandas 2.0.3)
    agg = merged.groupby(keys + ["channel"], sort=True, observed=True)[feat_cols].mean()
    wide = agg.unstack("channel")      # columns: (feature, channel)
    present = set(wide.columns.get_level_values("channel"))
    # decision D-15: channel names are free (whatever the image names give); none is assumed. The
    # columns follow the order in which the channels first appear in the index.
    order = [c for c in pd.unique(merged["channel"]) if c in present]
    cols, names = [], []
    for ch in order:
        for f in feat_cols:
            if (f, ch) in wide.columns:
                cols.append((f, ch))
                names.append("IMG_%s_%s" % (ch, f))
    out = wide[cols]
    out.columns = names
    out = out.reset_index()
    out["SITE"] = out["SITE"].astype(np.int64)
    return out[keys + names].reset_index(drop=True)
