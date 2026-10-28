"""Make clean renders look scanned or photocopied, at three difficulty levels.

The order follows how a real scan picks up damage: paper first, then lighting,
then the page sitting crooked on the glass, then the optics and sensor, then
the JPEG step every phone or scanner applies.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

from generator.spec import Difficulty


@dataclass(frozen=True)
class Level:
    skew_deg: tuple[float, float]  # rotation magnitude band; sign is random
    lighting: float          # depth of the brightness gradient
    blur: float              # Gaussian radius in px
    noise: float             # sensor noise sigma (0-255 scale)
    rescale: float           # down/up-scale factor (1 = none)
    jpeg_quality: int
    photocopy_chance: float  # grey, high-contrast photocopy look
    fold_chance: float


LEVELS: dict[Difficulty, Level] = {
    # Even "easy" is never perfectly flat: some skew, noise and blur always apply.
    "easy":   Level((0.3, 0.8), 0.06, 0.35, 4.0, 1.00, 85, 0.0, 0.0),
    "medium": Level((0.8, 1.8), 0.12, 0.7, 6.0, 0.80, 65, 0.25, 0.15),
    "hard":   Level((1.8, 3.0), 0.22, 1.1, 10.0, 0.62, 40, 0.5, 0.4),
}


def _paper(a: np.ndarray, rng: np.random.Generator, grid_from: tuple[int, int] | None = None) -> np.ndarray:
    h, w, _ = a.shape
    gw, gh = grid_from or (w, h)  # texture grid size; fixed by the base render so draws match across resolutions
    tint = np.array([rng.uniform(0.95, 0.99), rng.uniform(0.94, 0.98), rng.uniform(0.88, 0.95)])
    small = rng.normal(0, 1, size=(max(gh // 24, 2), max(gw // 24, 2)))
    texture = np.asarray(Image.fromarray(((small - small.min()) / np.ptp(small) * 255).astype(np.uint8))
                         .resize((w, h), Image.BICUBIC), dtype=np.float32) / 255
    return a * tint * (0.97 + 0.03 * texture[..., None])


def _lighting(a: np.ndarray, depth: float, rng: np.random.Generator) -> np.ndarray:
    h, w, _ = a.shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    theta = rng.uniform(0, 2 * np.pi)
    ramp = (np.cos(theta) * x / w + np.sin(theta) * y / h)
    ramp = (ramp - ramp.min()) / max(np.ptp(ramp), 1e-6)
    cx, cy = rng.uniform(0.3, 0.7) * w, rng.uniform(0.3, 0.7) * h
    radial = np.sqrt(((x - cx) / w) ** 2 + ((y - cy) / h) ** 2)
    shade = 1 - depth * (0.6 * ramp + 0.6 * radial)
    return a * shade[..., None]


def _photocopy(a: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    grey = a.mean(axis=2, keepdims=True)
    grey = np.clip((grey - 0.5) * rng.uniform(1.15, 1.4) + 0.5 - rng.uniform(0.02, 0.08), 0, 1)
    return np.repeat(grey, 3, axis=2)


def _fold(a: np.ndarray, rng: np.random.Generator, res: float = 1.0) -> np.ndarray:
    h, w, _ = a.shape
    vertical = rng.random() < 0.5
    n = w if vertical else h
    pos = rng.uniform(0.35, 0.65) * n
    idx = np.arange(n, dtype=np.float32)
    band = 1 - 0.18 * np.exp(-((idx - pos) / (rng.uniform(4, 10) * res)) ** 2)
    return a * (band[None, :, None] if vertical else band[:, None, None])


def skew_angle(level: Difficulty, rng: np.random.Generator) -> float:
    lo, hi = LEVELS[level].skew_deg
    return float(rng.uniform(lo, hi)) * (1 if rng.random() < 0.5 else -1)


def degrade(img: Image.Image, level: Difficulty, rng: np.random.Generator,
            max_long_edge: int = 1568, base_size: tuple[int, int] | None = None) -> Image.Image:
    """`base_size`: the size of the same page rendered at the default resolution.
    Given it, a higher-resolution render gets the same random draws as that page
    (paper, lighting, photocopy, fold, bed, skew) and pixel distances (scanner-bed
    pad, fold width, blur radius) scale with the resolution: the same physical scan,
    captured larger. Noise sigma and JPEG quality are per pixel and are not scaled,
    so the larger capture is also effectively less degraded, as a better phone
    photo would be. Without it, the output is exactly as before."""
    lv = LEVELS[level]
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    res = max(img.size) / max(base_size) if base_size else 1.0

    a = _paper(a, rng, base_size)
    a = _lighting(a, lv.lighting, rng)
    if rng.random() < lv.photocopy_chance:
        a = _photocopy(a, rng)
    if rng.random() < lv.fold_chance:
        a = _fold(a, rng, res)
    out = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))

    # Crooked on the scanner glass, with a grey bed showing at the edges.
    bed = tuple(int(rng.uniform(55, 95)) for _ in range(3))
    pad = int(rng.uniform(4, 18) * res)
    framed = Image.new("RGB", (out.width + 2 * pad, out.height + 2 * pad), bed)
    framed.paste(out, (pad, pad))
    angle = skew_angle(level, rng)
    out = framed.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=bed)

    out = out.filter(ImageFilter.GaussianBlur(lv.blur * res))
    a = np.asarray(out, dtype=np.float32)
    a += rng.normal(0, lv.noise, size=a.shape[:2])[..., None]  # luminance noise
    a += rng.normal(0, lv.noise / 3, size=a.shape)             # a little colour noise
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

    if lv.rescale < 1:
        small = (int(out.width * lv.rescale), int(out.height * lv.rescale))
        out = out.resize(small, Image.BILINEAR).resize((out.width, out.height), Image.BILINEAR)

    scale = max_long_edge / max(out.size)
    if scale < 1:
        out = out.resize((int(out.width * scale), int(out.height * scale)), Image.LANCZOS)

    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=lv.jpeg_quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")
