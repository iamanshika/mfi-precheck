"""Image preprocessing before extraction. Generic: it sees only the image.

deskew_v1 levels a page that sat crooked on the scanner or in the photo. On a
skewed passbook the rows drift up or down across the page, and the model pairs
one row's date with the next row's amounts; levelling the page first removes
that drift. Only in-plane rotation is corrected: perspective and curled pages
are not (see report.md, "Limitations").

Versions:
- deskew_v1: every page, bicubic rotation (agent v2).
- deskew_passbook_v1: the passbook only; other pages are sent as scanned
  (agent v2.1). Re-sampling a page softens thin handwriting-style strokes, and
  row drift is a passbook problem only.
- deskew_gentle_v1: every page, rotated at twice the size and scaled back down
  with LANCZOS, a softer re-sample (tried as an option; not the default).
"""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image

from agent.schemas import DocType

PREPROCESS_VERSION = "deskew_v1"
DESKEW_PASSBOOK = "deskew_passbook_v1"
DESKEW_GENTLE = "deskew_gentle_v1"
PREPROCESSORS = (PREPROCESS_VERSION, DESKEW_PASSBOOK, DESKEW_GENTLE)
DEFAULT_PREPROCESS = DESKEW_PASSBOOK  # agent v2.1
GENTLE_UPSCALE = 2

MAX_SKEW_DEG = 5.0
COARSE_STEP = 0.25
FINE_STEP = 0.05
MIN_DESKEW_DEG = 0.2  # below this the extra resample blur costs more than the rotation fixes
WORK_WIDTH = 800
MARGIN = 0.04  # share of each edge ignored, so the scanner bed and page edge don't dominate


def _ink(img: Image.Image) -> Image.Image:
    """Dark pixels (text, rules) as a 0/255 mask at working size, edges trimmed."""
    g = img.convert("L")
    if g.width > WORK_WIDTH:
        g = g.resize((WORK_WIDTH, round(g.height * WORK_WIDTH / g.width)), Image.BILINEAR)
    mx, my = round(g.width * MARGIN), round(g.height * MARGIN)
    a = np.asarray(g.crop((mx, my, g.width - mx, g.height - my)), dtype=np.uint8)
    return Image.fromarray(np.where(a < _otsu(a), 255, 0).astype(np.uint8))


def _otsu(a: np.ndarray) -> int:
    hist = np.bincount(a.ravel(), minlength=256).astype(np.float64)
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (m0 / w0 - (m0[-1] - m0) / w1) ** 2 * w0 * w1
    return int(np.nanargmax(between))


def _score(ink: Image.Image, angle: float) -> float:
    """Sharpness of the horizontal projection: high when text lines are level."""
    rows = np.asarray(ink.rotate(angle, resample=Image.NEAREST), dtype=np.float64).sum(axis=1)
    return float(np.square(np.diff(rows)).sum())


def estimate_skew(img: Image.Image) -> float:
    """The page's rotation in degrees, counter-clockwise positive (PIL's convention):
    rotating by -estimate_skew(img) levels it."""
    ink = _ink(img)

    def best(candidates: np.ndarray) -> float:
        return float(max(candidates, key=lambda a: _score(ink, -a)))

    coarse = best(np.arange(-MAX_SKEW_DEG, MAX_SKEW_DEG + 1e-9, COARSE_STEP))
    fine = best(np.arange(coarse - COARSE_STEP, coarse + COARSE_STEP + 1e-9, FINE_STEP))
    return round(fine, 2)


def _border_colour(img: Image.Image) -> tuple[int, ...]:
    a = np.asarray(img.convert("RGB"))
    edge = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    return tuple(int(v) for v in np.median(edge, axis=0))


def deskew(img: Image.Image, gentle: bool = False) -> tuple[Image.Image, float]:
    """(levelled image, angle corrected). Same size as the input, so image token
    counts don't change; corners uncovered by the rotation take the border colour.
    gentle: rotate at GENTLE_UPSCALE× the size and scale back with LANCZOS."""
    angle = estimate_skew(img)
    if abs(angle) < MIN_DESKEW_DEG:
        return img, 0.0
    rgb = img.convert("RGB")
    fill = _border_colour(rgb)
    if not gentle:
        return rgb.rotate(-angle, resample=Image.BICUBIC, expand=False, fillcolor=fill), angle
    big = rgb.resize((rgb.width * GENTLE_UPSCALE, rgb.height * GENTLE_UPSCALE), Image.LANCZOS)
    big = big.rotate(-angle, resample=Image.BICUBIC, expand=False, fillcolor=fill)
    return big.resize(rgb.size, Image.LANCZOS), angle


def _media_type(path: Path) -> str:
    return "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"


def prepare(path: Path, preprocess: str | None, doc_type: DocType | None = None) -> tuple[bytes, str, float | None]:
    """(image bytes, media type, deskew angle applied) for one document. The
    angle is None when the page is sent as scanned without being looked at."""
    if preprocess is not None and preprocess not in PREPROCESSORS:
        raise ValueError(f"unknown preprocess {preprocess!r}; known: {PREPROCESSORS}")
    if preprocess is None or (preprocess == DESKEW_PASSBOOK and doc_type is not DocType.PASSBOOK):
        return path.read_bytes(), _media_type(path), None
    with Image.open(path) as img:
        out, angle = deskew(img, gentle=preprocess == DESKEW_GENTLE)
        if angle == 0.0:
            return path.read_bytes(), _media_type(path), 0.0
        buf = io.BytesIO()
        out.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), "image/png", angle
