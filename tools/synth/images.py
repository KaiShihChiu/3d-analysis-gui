"""Synthetic SEM images: a line-and-space pattern whose pitch follows the die's mean latent value and
whose edge roughness follows EDGE_RGH_L1, plus noise. The internal image carries a 6-row data bar at
the bottom (to exercise `crop_bottom`); the four topography channels are the same pattern under a
shading from four directions."""
import os

import numpy as np
from PIL import Image

DATA_BAR_ROWS = 6
CHANNELS = ("internal", "topo1", "topo2", "topo3", "topo4")


def image_name(channel, site):
    if channel == "internal":
        return "Internal_Site_%d_.tiff" % site
    return "Topography%s_Site_%d.tiff" % (channel[-1], site)


def pattern(rng, size, mean_latent, roughness):
    """The 0..1 line-and-space pattern of one site (float64, size x size)."""
    scale = size / 64.0
    pitch = scale * (8.0 + 2.5 * float(np.clip(mean_latent, -1.6, 1.6)))  # 4 .. 12 px at 64
    steps = rng.normal(0.0, 0.35 * roughness * scale, size)
    edge = np.convolve(steps, np.ones(3) / 3.0, mode="same")              # per image row
    x = np.arange(size)[None, :] + edge[:, None]
    img = 0.5 + 0.4 * np.tanh(4.0 * np.sin(2.0 * np.pi * x / pitch))
    return img + rng.normal(0.0, 0.05, (size, size))


def channel_image(base, channel, rng):
    size = base.shape[0]
    img = base.copy()
    if channel != "internal":
        k = int(channel[-1])
        theta = (k - 1) * np.pi / 2.0
        yy, xx = np.mgrid[0:size, 0:size] / float(size) - 0.5
        img = img * (0.8 + 0.4 * (np.cos(theta) * xx + np.sin(theta) * yy)) + rng.normal(0.0, 0.02, img.shape)
    else:
        bar = np.ones((DATA_BAR_ROWS, size))
        bar[1:-1, 2:size // 3] = 0.0           # a dark "text" block
        bar[1:-1, size // 2:size // 2 + 4] = 0.0
        img[-DATA_BAR_ROWS:, :] = bar
    return np.clip(img, 0.0, 1.0)


def save_tiff(path, img, bits):
    if bits == 8:
        arr = np.round(img * 255.0).astype(np.uint8)
    else:
        arr = np.round(img * 65535.0).astype(np.uint16)
    Image.fromarray(arr).save(path, format="TIFF")


def write_site_images(folder, rng, sites, size, bits):
    """Write the five channels of each site. `sites` is a list of (site, mean_latent, roughness).

    Returns a list of (file name, channel, site)."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    written = []
    for site, mean_latent, roughness in sites:
        base = pattern(rng, size, mean_latent, roughness)
        for channel in CHANNELS:
            name = image_name(channel, site)
            save_tiff(os.path.join(folder, name), channel_image(base, channel, rng), bits)
            written.append((name, channel, site))
    return written
